import argparse
import gzip
import io
import shutil
import struct
import zlib
from pathlib import Path
from nbtlib.tag import Byte, Compound, Double, Float, Int, List, Long, Short, String

import nbtlib
from nbtlib.tag import Byte, Int, Long, String

ENTRY_SIZE = 144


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
    save_path.parent.mkdir(parents=True, exist_ok=True)
    save_path.write_bytes(struct.pack("<II", 0, len(unpacked)) + compressed)


def parse_nbt(data: bytes) -> nbtlib.File:
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    return nbtlib.File.parse(io.BytesIO(data), byteorder="big")


def serialize_nbt(nbt: nbtlib.File) -> bytes:
    buf = io.BytesIO()
    nbt.write(buf, byteorder="big")
    return buf.getvalue()


def main():
    parser = argparse.ArgumentParser(description="Подготовка шаблона Skyblock из saveData.ms")
    parser.add_argument("save_path", help="Путь к достроенному saveData.ms")
    parser.add_argument("--name", default="Skyblock", help="Название мира в меню игры")
    parser.add_argument(
        "--spawn",
        nargs=3,
        type=int,
        metavar=("X", "Y", "Z"),
        help="Точные координаты спавна (если не указать — останутся текущие из level.dat)",
    )
    parser.add_argument(
        "--out",
        default=str(Path(__file__).resolve().parent / "template" / "saveData.ms"),
        help="Куда сохранить готовый шаблон",
    )
    args = parser.parse_args()

    src_path = Path(args.save_path)
    out_path = Path(args.out)
    if not src_path.exists():
        raise SystemExit(f"Файл не найден: {src_path}")

    orig_ver, ver, entries = unpack_save(src_path)
    cleaned = []
    removed_players = 0

    for e in entries:
        name = e["name"]

        # Удаляем профили игроков, но предварительно печатаем последние координаты
        if name.startswith("players/") and name.endswith(".dat"):
            pnbt = parse_nbt(e["data"])
            old_pos = [float(v) for v in pnbt.get("Pos", [1.5, 65.0, 1.5])]
            print(f"Профиль {name}: прежняя позиция {[round(v, 2) for v in old_pos]}")

            if args.spawn:
                sx, sy, sz = args.spawn
            else:
                sx, sy, sz = int(old_pos[0]), int(old_pos[1]), int(old_pos[2])

            pnbt["Pos"] = List[Double]([Double(sx + 0.5), Double(sy + 0.1), Double(sz + 0.5)])
            pnbt["Motion"] = List[Double]([Double(0.0), Double(0.0), Double(0.0)])
            pnbt["Dimension"] = Int(0)
            pnbt["SpawnX"] = Int(sx)
            pnbt["SpawnY"] = Int(sy)
            pnbt["SpawnZ"] = Int(sz)
            pnbt["SpawnForced"] = Byte(1)
            pnbt["Inventory"] = List[Compound]([])
            pnbt["Health"] = Short(20)
            if "HealF" in pnbt:
                pnbt["HealF"] = Float(20.0)
            pnbt["foodLevel"] = Int(20)
            pnbt["XpLevel"] = Int(0)
            pnbt["XpTotal"] = Int(0)
            pnbt["XpP"] = Float(0.0)
            if "playerGameType" in pnbt:
                pnbt["playerGameType"] = Int(0)
            if "abilities" in pnbt:
                ab = pnbt["abilities"]
                ab["flying"] = Byte(0)
                ab["mayfly"] = Byte(0)
                ab["instabuild"] = Byte(0)
                ab["invulnerable"] = Byte(0)

            e["data"] = serialize_nbt(pnbt)
            cleaned.append(e)
            continue

        if name == "level.dat":
            nbt = parse_nbt(e["data"])
            d = nbt.get("Data", nbt)

            d["LevelName"] = String(args.name)
            d["GameType"] = Int(0)  # Выживание
            d["hasBeenInCreative"] = Byte(0)
            d["Time"] = Long(0)
            d["DayTime"] = Long(1000)  # Утро
            d["raining"] = Byte(0)
            d["thundering"] = Byte(0)

            if args.spawn:
                d["SpawnX"] = Int(args.spawn[0])
                d["SpawnY"] = Int(args.spawn[1])
                d["SpawnZ"] = Int(args.spawn[2])

            print(
                f"level.dat обновлён: '{d['LevelName']}', Выживание, "
                f"спавн=({int(d['SpawnX'])}, {int(d['SpawnY'])}, {int(d['SpawnZ'])})"
            )
            e["data"] = serialize_nbt(nbt)

        cleaned.append(e)

    repack_save(out_path, orig_ver, ver, cleaned)

    # Если рядом с saveData.ms есть превью мира — копируем его тоже
    thumb = src_path.with_name("saveThumbnail.png")
    if thumb.exists():
        shutil.copy2(thumb, out_path.with_name("saveThumbnail.png"))

    print(f"Удалено профилей игроков: {removed_players}")
    print(f"Готовый шаблон сохранён: {out_path}")


if __name__ == "__main__":
    main()
