import gzip
import io
import re
import shutil
import struct
import sys
import zlib
from collections import defaultdict
from pathlib import Path

import nbtlib
from nbtlib.tag import Double, Int, List

ENTRY_SIZE = 144

EMPTY_NBT = bytes.fromhex(
    "0a0000"
    "09000c54696c65456e7469746965730100000000"
    "09000954696c655469636b730100000000"
    "00"
)

OVERWORLD_MCR_RE = re.compile(r"^r\.-?\d+\.-?\d+\.mcr$")
NETHER_MCR_RE = re.compile(r"^DIM-1/?r\.-?\d+\.-?\d+\.mcr$")


def decode_4j_rle(src: bytes) -> bytes:
    out = bytearray()
    i, n = 0, len(src)
    while i < n:
        b = src[i]
        i += 1
        if b != 0xFF:
            out.append(b)
        else:
            cnt = src[i]
            i += 1
            if cnt < 3:
                out.extend(b"\xff" * (cnt + 1))
            else:
                val = src[i]
                i += 1
                out.extend(bytes([val]) * (cnt + 1))
    return bytes(out)


def encode_4j_rle(src: bytes) -> bytes:
    out = bytearray()
    i, n = 0, len(src)
    while i < n:
        b = src[i]
        run = 1
        while i + run < n and src[i + run] == b and run < 256:
            run += 1
        if b == 0xFF:
            if run <= 3:
                out.append(0xFF)
                out.append(run - 1)
            else:
                out.append(0xFF)
                out.append(run - 1)
                out.append(0xFF)
        else:
            if run >= 4:
                out.append(0xFF)
                out.append(run - 1)
                out.append(b)
            else:
                out.extend(bytes([b]) * run)
        i += run
    return bytes(out)


def build_void_chunk(
    cx: int,
    cz: int,
    *,
    biome_id: int,
    full_skylight: bool,
    platform_block_id: int | None = None,
) -> bytes:
    header = struct.pack(">Hiiqq", 9, cx, cz, 0, 0)

    lower_blocks = bytearray(b"\x07\x00" * 512)
    height_map = bytearray(256)

    if platform_block_id is not None:
        # Индекс 15 = колонка x=0..3, z=0..3, высота y=60..63
        lower_blocks[15 * 2 : 15 * 2 + 2] = bytes([0x07, platform_block_id])
        for z in range(4):
            for x in range(4):
                height_map[z * 16 + x] = 64

    upper_blocks = b"\x07\x00" * 512

    empty_zero = b"\x00\x00\x00\x00" + b"\x80" * 128
    empty_sky = b"\x00\x00\x00\x00" + (b"\x81" if full_skylight else b"\x80") * 128

    chunk = b"".join(
        [
            header,
            struct.pack(">I", len(lower_blocks)),
            bytes(lower_blocks),
            struct.pack(">I", len(upper_blocks)),
            upper_blocks,
            empty_zero,  # lowerData
            empty_zero,  # upperData
            empty_sky,   # lowerSkyLight
            empty_sky,   # upperSkyLight
            empty_zero,  # lowerBlockLight
            empty_zero,  # upperBlockLight
            bytes(height_map),
            b"\x07\xfe",  # terrainPopulated (не перегенерировать рельеф)
            bytes([biome_id]) * 256,
            EMPTY_NBT,
        ]
    )
    return chunk


def build_region_files(
    half_size: int,
    *,
    prefix: str,
    biome_id: int,
    full_skylight: bool,
    platform_block_id: int,
) -> dict[str, bytes]:
    regions: dict[tuple[int, int], list[tuple[int, int, bytes]]] = defaultdict(list)

    for cz in range(-half_size, half_size):
        for cx in range(-half_size, half_size):
            block_id = platform_block_id if (cx == 0 and cz == 0) else None
            raw_chunk = build_void_chunk(
                cx,
                cz,
                biome_id=biome_id,
                full_skylight=full_skylight,
                platform_block_id=block_id,
            )
            rle = encode_4j_rle(raw_chunk)
            if cx == 0 and cz == 0:
                assert decode_4j_rle(rle) == raw_chunk, "Ошибка RLE самопроверки"
            comp = zlib.compress(rle)
            payload = struct.pack("<II", len(comp) | 0x80000000, len(raw_chunk)) + comp
            regions[(cx >> 5, cz >> 5)].append((cx & 31, cz & 31, payload))

    out_files: dict[str, bytes] = {}
    for (rx, rz), chunks in sorted(regions.items()):
        sector_table = bytearray(4096)
        timestamps = bytearray(4096)
        body = bytearray()
        cur_sector = 2

        for lx, lz, payload in chunks:
            sectors_needed = (len(payload) + 4095) // 4096
            padded = payload.ljust(sectors_needed * 4096, b"\x00")
            body.extend(padded)

            idx = lx + lz * 32
            entry_val = (cur_sector << 8) | sectors_needed
            struct.pack_into("<I", sector_table, idx * 4, entry_val)
            cur_sector += sectors_needed

        filename = f"{prefix}r.{rx}.{rz}.mcr"
        out_files[filename] = bytes(sector_table + timestamps + body)

    return out_files


def unpack_save(save_path: Path):
    raw = save_path.read_bytes()
    unpacked = zlib.decompress(raw[8:])
    table_offset, file_count, orig_ver, ver = struct.unpack_from("<IIHH", unpacked, 0)
    entries = []
    for i in range(file_count):
        pos = table_offset + i * ENTRY_SIZE
        raw_name = unpacked[pos : pos + 128]
        length, start, last_mod = struct.unpack_from("<IIQ", unpacked, pos + 128)
        name = raw_name.decode("utf-16-le").split("\x00", 1)[0]
        entries.append(
            {
                "raw_name": raw_name,
                "name": name,
                "last_mod": last_mod,
                "data": unpacked[start : start + length],
            }
        )
    return orig_ver, ver, entries


def repack_save(save_path: Path, orig_ver: int, ver: int, entries: list[dict]):
    payloads = bytearray()
    table = bytearray()
    offset = 12

    for e in entries:
        data = e["data"]
        payloads.extend(data)
        table.extend(e["raw_name"])
        table.extend(struct.pack("<IIQ", len(data), offset, e["last_mod"]))
        offset += len(data)

    header = struct.pack("<IIHH", offset, len(entries), orig_ver, ver)
    unpacked = header + payloads + table
    compressed = zlib.compress(unpacked)
    save_path.write_bytes(struct.pack("<II", 0, len(unpacked)) + compressed)


def parse_nbt(data: bytes) -> nbtlib.File:
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    return nbtlib.File.parse(io.BytesIO(data), byteorder="big")


def serialize_nbt(nbt: nbtlib.File) -> bytes:
    buf = io.BytesIO()
    nbt.write(buf, byteorder="big")
    return buf.getvalue()


def make_entry(name: str, data: bytes, last_mod: int = 0) -> dict:
    raw_name = name.encode("utf-16-le").ljust(128, b"\x00")
    return {"raw_name": raw_name, "name": name, "last_mod": last_mod, "data": data}


def main():
    if len(sys.argv) < 2:
        print("Использование: python make_skyblock_void.py <путь_к_saveData.ms>")
        sys.exit(1)

    save_path = Path(sys.argv[1])
    if not save_path.exists():
        print(f"Файл не найден: {save_path}")
        sys.exit(1)

    backup_path = save_path.with_name("saveData_before_void.ms")
    shutil.copy2(save_path, backup_path)
    print(f"Бэкап сохранён: {backup_path}")

    orig_ver, ver, entries = unpack_save(save_path)
    print(f"Найдено файлов в контейнере: {len(entries)}")

    xz_size = 54
    hell_scale = 3
    ref_last_mod = 0
    nether_prefix = "DIM-1"

    for e in entries:
        if e["name"].startswith("DIM-1/"):
            nether_prefix = "DIM-1/"

    # Обновляем level.dat и переносим игроков на стартовую площадку
    kept_entries = []
    for e in entries:
        name = e["name"]

        if name == "level.dat":
            ref_last_mod = e["last_mod"]
            nbt = parse_nbt(e["data"])
            d = nbt.get("Data", nbt)
            xz_size = int(d.get("XZSize", 54))
            hell_scale = int(d.get("HellScale", 3))
            d["SpawnX"] = Int(1)
            d["SpawnY"] = Int(65)
            d["SpawnZ"] = Int(1)
            d["GameType"] = Int(1)  # Креатив для постройки островов
            e["data"] = serialize_nbt(nbt)
            kept_entries.append(e)
            continue

        if name.startswith("players/") and name.endswith(".dat"):
            nbt = parse_nbt(e["data"])
            nbt["Pos"] = List[Double]([Double(1.5), Double(66.0), Double(1.5)])
            nbt["Dimension"] = Int(0)
            e["data"] = serialize_nbt(nbt)
            kept_entries.append(e)
            continue

        # Старые регионы Обычного мира и Ада заменяем; Край (DIM1) не трогаем
        if OVERWORLD_MCR_RE.match(name) or NETHER_MCR_RE.match(name):
            continue

        kept_entries.append(e)

    overworld_half = xz_size // 2
    nether_half = max(1, (xz_size // hell_scale) // 2)
    print(
        f"Параметры мира: XZSize={xz_size} (чанки -{overworld_half}..{overworld_half - 1}), "
        f"Ад: -{nether_half}..{nether_half - 1}, префикс Ада='{nether_prefix}'"
    )

    ow_regions = build_region_files(
        overworld_half,
        prefix="",
        biome_id=1,          # Plains
        full_skylight=True,
        platform_block_id=3, # Dirt (4x4x4)
    )
    nether_regions = build_region_files(
        nether_half,
        prefix=nether_prefix,
        biome_id=8,           # Hell
        full_skylight=False,
        platform_block_id=87, # Netherrack (4x4x4)
    )

    for fname, blob in {**ow_regions, **nether_regions}.items():
        kept_entries.append(make_entry(fname, blob, ref_last_mod))
        print(f"  + {fname} ({len(blob)} байт)")

    repack_save(save_path, orig_ver, ver, kept_entries)
    print("Готово! Запускай игру и открывай мир.")


if __name__ == "__main__":
    main()
