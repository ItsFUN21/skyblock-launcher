import base64
import gzip
import io
import json
import os
import shutil
import struct
import zlib
from collections import Counter
from datetime import datetime
from pathlib import Path

import nbtlib
from nbtlib.tag import Byte, Compound, Int, List, Short, String

ENTRY_SIZE = 144

ITEM_NAMES = {
    1: "Камень",
    2: "Дёрн",
    3: "Земля",
    4: "Булыжник",
    5: "Доски",
    6: "Саженец",
    7: "Бедрок",
    12: "Песок",
    13: "Гравий",
    14: "Золотая руда",
    15: "Железная руда",
    16: "Угольная руда",
    17: "Древесина",
    18: "Листва дуба",
    19: "Губка",
    20: "Стекло",
    23: "Раздатчик",
    29: "Липкий поршень",
    35: "Шерсть",
    45: "Кирпичи",
    47: "Книжная полка",
    48: "Замшелый булыжник",
    49: "Обсидиан",
    50: "Факел",
    54: "Сундук",
    58: "Верстак",
    61: "Печь",
    79: "Лёд",
    80: "Снежный блок",
    81: "Кактус",
    82: "Блок глины",
    86: "Тыква",
    87: "Адский камень",
    88: "Песок душ",
    89: "Светокамень",
    98: "Каменные кирпичи",
    110: "Мицелий",
    112: "Адский кирпич",
    120: "Рамка портала в Край",
    121: "Эндерняк",
    122: "Яйцо дракона",
    130: "Сундук Края",
    131: "Крюк",
    138: "Маяк",
    155: "Кварцевый блок",
    159: "Окрашенная глина",
    170: "Сноп сена",
    172: "Обожжённая глина",
    173: "Угольный блок",
    256: "Железная лопата",
    257: "Железная кирка",
    258: "Железный топор",
    259: "Огниво",
    260: "Яблоко",
    261: "Лук",
    262: "Стрела",
    263: "Уголь",
    264: "Алмаз",
    265: "Железный слиток",
    266: "Золотой слиток",
    267: "Железный меч",
    276: "Алмазный меч",
    277: "Алмазная лопата",
    278: "Алмазная кирка",
    279: "Алмазный топор",
    280: "Палка",
    287: "Нить",
    288: "Перо",
    289: "Порох",
    295: "Семена пшеницы",
    296: "Пшеница",
    297: "Хлеб",
    318: "Кремень",
    320: "Жареная свинина",
    322: "Золотое яблоко",
    325: "Ведро",
    326: "Ведро воды",
    327: "Ведро лавы",
    329: "Седло",
    331: "Красная пыль",
    332: "Снежок",
    334: "Кожа",
    337: "Глина",
    338: "Сахарный тростник",
    340: "Книга",
    341: "Сгусток слизи",
    344: "Яйцо",
    348: "Светопыль",
    351: "Краситель",
    352: "Кость",
    354: "Торт",
    358: "Карта",
    360: "Ломтик арбуза",
    361: "Семена тыквы",
    362: "Семена арбуза",
    364: "Жареная говядина",
    366: "Жареная курица",
    367: "Гнилая плоть",
    368: "Жемчуг Края",
    369: "Огненный стержень",
    370: "Слеза гаста",
    372: "Адский нарост",
    381: "Око Края",
    383: "Яйцо призыва",
    384: "Пузырёк опыта",
    388: "Изумруд",
    391: "Морковь",
    392: "Картофель",
    394: "Ядовитый картофель",
    397: "Голова / Череп",
    399: "Звезда Нижнего мира",
    403: "Зачарованная книга",
    406: "Кварц",
    420: "Поводок",
    421: "Бирка",
    2256: "Пластинка (13)",
    2257: "Пластинка (cat)",
    2258: "Пластинка (blocks)",
    2259: "Пластинка (chirp)",
    2260: "Пластинка (far)",
    2261: "Пластинка (mall)",
    2262: "Пластинка (mellohi)",
    2263: "Пластинка (stal)",
    2264: "Пластинка (strad)",
    2265: "Пластинка (ward)",
    2266: "Пластинка (11)",
    2267: "Пластинка (wait)",
}

ITEM_VARIANT_NAMES = {
    (5, 1): "Еловые доски",
    (5, 2): "Берёзовые доски",
    (5, 3): "Доски из тропического дерева",
    (6, 1): "Саженец ели",
    (6, 2): "Саженец берёзы",
    (6, 3): "Саженец тропического дерева",
    (17, 1): "Древесина ели",
    (17, 2): "Древесина берёзы",
    (17, 3): "Древесина тропического дерева",
    (18, 1): "Хвоя ели",
    (18, 2): "Листва берёзы",
    (18, 3): "Листва тропического дерева",
    (98, 1): "Замшелый каменный кирпич",
    (98, 2): "Потрескавшийся каменный кирпич",
    (98, 3): "Резной каменный кирпич",
    (263, 1): "Древесный уголь",
    (322, 1): "Зачарованное золотое яблоко",
    (351, 3): "Какао-бобы",
    (351, 4): "Лазурит",
    (397, 0): "Череп скелета",
    (397, 1): "Череп визер-скелета",
    (397, 2): "Голова зомби",
    (397, 3): "Голова Стива",
    (397, 4): "Голова крипера",
    (383, 50): "Яйцо призыва: Крипер",
    (383, 51): "Яйцо призыва: Скелет",
    (383, 52): "Яйцо призыва: Паук",
    (383, 54): "Яйцо призыва: Зомби",
    (383, 55): "Яйцо призыва: Слизень",
    (383, 56): "Яйцо призыва: Гаст",
    (383, 57): "Яйцо призыва: Свинозомби",
    (383, 58): "Яйцо призыва: Странник Края",
    (383, 59): "Яйцо призыва: Пещерный паук",
    (383, 60): "Яйцо призыва: Чешуйница",
    (383, 61): "Яйцо призыва: Ифрит",
    (383, 62): "Яйцо призыва: Лавовый куб",
    (383, 65): "Яйцо призыва: Летучая мышь",
    (383, 66): "Яйцо призыва: Ведьма",
    (383, 90): "Яйцо призыва: Свинья",
    (383, 91): "Яйцо призыва: Овца",
    (383, 92): "Яйцо призыва: Корова",
    (383, 93): "Яйцо призыва: Курица",
    (383, 94): "Яйцо призыва: Спрут",
    (383, 95): "Яйцо призыва: Волк",
    (383, 96): "Яйцо призыва: Грибная корова",
    (383, 98): "Яйцо призыва: Оцелот",
    (383, 100): "Яйцо призыва: Лошадь",
    (383, 120): "Яйцо призыва: Житель",
}

ENCHANT_NAMES = {
    0: "Защита",
    1: "Огнеупорность",
    2: "Невесомость",
    3: "Взрывоустойчивость",
    4: "Защита от снарядов",
    5: "Подводное дыхание",
    6: "Подводник",
    7: "Шипы",
    16: "Острота",
    17: "Небесная кара",
    18: "Бич членистоногих",
    19: "Отдача",
    20: "Заговор огня",
    21: "Добыча",
    32: "Эффективность",
    33: "Шёлковое касание",
    34: "Прочность",
    35: "Удача",
    48: "Сила",
    49: "Отбрасывание",
    50: "Воспламенение",
    51: "Бесконечность",
}

ROMAN_LVL = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V"}

STACK_1_IDS = {
    256, 257, 258, 259, 261, 267, 268, 269, 270, 271, 272, 273, 274, 275,
    276, 277, 278, 279, 282, 283, 284, 285, 286, 290, 291, 292, 293, 294,
    298, 299, 300, 301, 302, 303, 304, 305, 306, 307, 308, 309, 310, 311,
    312, 313, 314, 315, 316, 317, 324, 326, 327, 328, 329, 330, 333, 335,
    342, 343, 346, 354, 355, 358, 359, 373, 386, 387, 398, 403, 407, 408,
    417, 418, 419, *range(2256, 2268),
}
STACK_16_IDS = {323, 325, 332, 344, 368}


def item_label(item_id: int, damage: int = 0) -> str:
    iid, dmg = int(item_id), int(damage)
    if (iid, dmg) in ITEM_VARIANT_NAMES:
        return ITEM_VARIANT_NAMES[(iid, dmg)]
    return ITEM_NAMES.get(iid, f"Предмет #{iid}")


def max_stack_for(item_id: int) -> int:
    if item_id in STACK_1_IDS:
        return 1
    if item_id in STACK_16_IDS:
        return 16
    return 64


def tag_to_json(tag) -> str:
    """Сохраняет читаемые поля для UI и полный бинарный NBT Compound в _raw_z64."""
    if not tag or len(tag) == 0:
        return ""
    out = {}

    for key in ("ench", "StoredEnchantments"):
        if key in tag and len(tag[key]) > 0:
            out[key] = [{"id": int(e["id"]), "lvl": int(e["lvl"])} for e in tag[key]]

    if "display" in tag:
        disp = {}
        if "Name" in tag["display"]:
            disp["Name"] = str(tag["display"]["Name"])
        if "Lore" in tag["display"]:
            disp["Lore"] = [str(line) for line in tag["display"]["Lore"]]
        if "color" in tag["display"]:
            disp["color"] = int(tag["display"]["color"])
        if disp:
            out["display"] = disp

    if "RepairCost" in tag:
        out["RepairCost"] = int(tag["RepairCost"])

    buf = io.BytesIO()
    nbtlib.File(dict(tag)).write(buf, byteorder="big")
    out["_raw_z64"] = base64.b64encode(zlib.compress(buf.getvalue(), level=6)).decode("ascii")
    return json.dumps(out, ensure_ascii=False, sort_keys=True)

def _normalize_nbt_for_compare(nbt_json: str | None) -> str:
    if not nbt_json:
        return ""
    try:
        data = json.loads(nbt_json) if isinstance(nbt_json, str) else nbt_json
        if isinstance(data, dict):
            cleaned = {k: v for k, v in data.items() if k != "_raw_z64"}
            if cleaned:
                return json.dumps(cleaned, ensure_ascii=False, sort_keys=True)
    except Exception:
        pass
    return str(nbt_json)

def json_to_tag(nbt_json: str | None) -> Compound | None:
    """Восстанавливает точный NBT Compound (с fallback для старых лотов без _raw_z64)."""
    if not nbt_json:
        return None
    data = json.loads(nbt_json) if isinstance(nbt_json, str) else nbt_json
    if not isinstance(data, dict) or not data:
        return None

    raw_z64 = data.get("_raw_z64")
    if isinstance(raw_z64, str) and raw_z64:
        raw = zlib.decompress(base64.b64decode(raw_z64))
        parsed = nbtlib.File.parse(io.BytesIO(raw), byteorder="big")
        return Compound(parsed.items()) if len(parsed) > 0 else None

    tag = Compound()
    for key in ("ench", "StoredEnchantments"):
        if key in data and isinstance(data[key], list):
            tag[key] = List[Compound](
                [
                    Compound({"id": Short(int(e["id"])), "lvl": Short(int(e["lvl"]))})
                    for e in data[key]
                ]
            )

    if "display" in data and isinstance(data["display"], dict):
        disp = Compound()
        if "Name" in data["display"]:
            disp["Name"] = String(str(data["display"]["Name"]))
        if "Lore" in data["display"]:
            disp["Lore"] = List[String]([String(str(x)) for x in data["display"]["Lore"]])
        if "color" in data["display"]:
            disp["color"] = Int(int(data["display"]["color"]))
        if disp:
            tag["display"] = disp

    if "RepairCost" in data:
        tag["RepairCost"] = Int(int(data["RepairCost"]))

    return tag if len(tag) > 0 else None


def format_nbt_summary(nbt_json: str | None) -> str:
    """Читаемая подпись для интерфейса: «Имя» · Острота V, Прочность III."""
    if not nbt_json:
        return ""
    try:
        data = json.loads(nbt_json) if isinstance(nbt_json, str) else nbt_json
    except Exception:
        return ""
    if not isinstance(data, dict):
        return ""

    parts = []
    custom_name = (data.get("display") or {}).get("Name")
    if custom_name:
        parts.append(f"«{custom_name}»")

    ench_texts = []
    for key in ("ench", "StoredEnchantments"):
        for e in data.get(key) or []:
            ename = ENCHANT_NAMES.get(int(e["id"]), f"Чар #{e['id']}")
            lvl = int(e["lvl"])
            ench_texts.append(f"{ename} {ROMAN_LVL.get(lvl, lvl)}")
    if ench_texts:
        parts.append(", ".join(ench_texts))

    return " · ".join(parts)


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
    tmp = save_path.with_suffix(".ms.tmp")
    tmp.write_bytes(struct.pack("<II", 0, len(unpacked)) + compressed)
    os.replace(tmp, save_path)


def parse_nbt(data: bytes) -> nbtlib.File:
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    return nbtlib.File.parse(io.BytesIO(data), byteorder="big")


def serialize_nbt(nbt: nbtlib.File) -> bytes:
    buf = io.BytesIO()
    nbt.write(buf, byteorder="big")
    return buf.getvalue()


def _detect_local_uid(game_dir: Path) -> str | None:
    for candidate in (game_dir / "Windows64" / "uid.dat", game_dir / "uid.dat"):
        if candidate.exists():
            text = candidate.read_text(encoding="utf-8", errors="ignore").strip()
            if text:
                return text
    return None


def _save_path(game_dir: Path, world_folder: str) -> Path:
    path = game_dir / "Windows64" / "GameHDD" / world_folder / "saveData.ms"
    if not path.exists():
        raise FileNotFoundError(f"Сохранение не найдено: {path}")
    return path


def _backup_save(save_path: Path, backups_dir: Path, world_folder: str, max_backups: int = 5):
    if not save_path.exists():
        return
    backups_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    dst = backups_dir / f"{world_folder}_{stamp}.ms"
    tmp = dst.with_suffix(".ms.tmp")
    shutil.copy2(save_path, tmp)
    os.replace(tmp, dst)

    old_files = sorted(
        backups_dir.glob(f"{world_folder}_*.ms"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for old in old_files[max_backups:]:
        try:
            old.unlink()
        except OSError:
            pass


def _find_player_entry(entries: list[dict], player_uid: str) -> dict:
    target = f"players/{player_uid}.dat"
    for e in entries:
        if e["name"] == target:
            return e
    raise FileNotFoundError(f"Профиль игрока {player_uid} не найден в сохранении")


def _format_inventory(pnbt: nbtlib.File) -> list[dict]:
    items = []
    for item in pnbt.get("Inventory", []):
        item_id = int(item["id"])
        damage = int(item.get("Damage", 0))
        nbt_str = tag_to_json(item.get("tag"))
        items.append(
            {
                "slot": int(item["Slot"]),
                "id": item_id,
                "damage": damage,
                "count": int(item["Count"]),
                "name": item_label(item_id, damage),
                "nbt_json": nbt_str,
                "nbt_summary": format_nbt_summary(nbt_str),
            }
        )
    items.sort(key=lambda x: x["slot"])
    return items


def list_worlds(game_dir: Path) -> list[dict]:
    hdd_dir = game_dir / "Windows64" / "GameHDD"
    if not hdd_dir.exists():
        return []

    local_uid = _detect_local_uid(game_dir)
    worlds = []

    for sub in sorted(hdd_dir.iterdir()):
        save_path = sub / "saveData.ms"
        if not sub.is_dir() or not save_path.exists():
            continue
        try:
            _, _, entries = unpack_save(save_path)
            world_name = sub.name
            players = []
            for e in entries:
                if e["name"] == "level.dat":
                    lnbt = parse_nbt(e["data"])
                    d = lnbt.get("Data", lnbt)
                    if "LevelName" in d:
                        world_name = str(d["LevelName"])
                elif e["name"].startswith("players/") and e["name"].endswith(".dat"):
                    uid = e["name"][len("players/") : -len(".dat")]
                    players.append(uid)

            default_player = local_uid if local_uid in players else (players[0] if players else None)
            worlds.append(
                {
                    "folder": sub.name,
                    "name": world_name,
                    "players": players,
                    "default_player": default_player,
                }
            )
        except Exception:
            continue

    return worlds


def get_inventory(game_dir: Path, world_folder: str, player_uid: str) -> list[dict]:
    save_path = _save_path(game_dir, world_folder)
    _, _, entries = unpack_save(save_path)
    p_entry = _find_player_entry(entries, player_uid)
    pnbt = parse_nbt(p_entry["data"])
    return _format_inventory(pnbt)


def add_item(
    game_dir: Path,
    backups_dir: Path,
    world_folder: str,
    player_uid: str,
    item_id: int,
    count: int,
    damage: int = 0,
    nbt_json: str = "",
) -> list[dict]:
    if count <= 0:
        raise ValueError("Количество должно быть больше 0")

    save_path = _save_path(game_dir, world_folder)
    orig_ver, ver, entries = unpack_save(save_path)
    p_entry = _find_player_entry(entries, player_uid)
    pnbt = parse_nbt(p_entry["data"])

    if "Inventory" not in pnbt:
        pnbt["Inventory"] = List[Compound]([])
    inventory = pnbt["Inventory"]

    max_stack = max_stack_for(item_id)
    target_nbt = nbt_json or ""
    nbt_tag = json_to_tag(target_nbt)
    remaining = int(count)

    # 1. Докладываем в существующие стаки с точно таким же ID, Damage и NBT
    if max_stack > 1:
        for item in inventory:
            if remaining <= 0:
                break
            slot = int(item["Slot"])
            if slot < 0 or slot > 35:
                continue
            if (
                int(item["id"]) == item_id
                and int(item.get("Damage", 0)) == damage
                and _normalize_nbt_for_compare(tag_to_json(item.get("tag"))) == _normalize_nbt_for_compare(target_nbt)
            ):
                cur = int(item["Count"])
                can_add = max_stack - cur
                if can_add > 0:
                    add_now = min(can_add, remaining)
                    item["Count"] = Byte(cur + add_now)
                    remaining -= add_now

    # 2. Занимаем свободные слоты (0..35)
    occupied = {int(item["Slot"]) for item in inventory}
    free_slots = [s for s in range(36) if s not in occupied]

    while remaining > 0:
        if not free_slots:
            raise ValueError("Недостаточно свободного места в инвентаре")
        slot = free_slots.pop(0)
        to_put = min(max_stack, remaining)
        new_item = Compound(
            {
                "id": Short(item_id),
                "Damage": Short(damage),
                "Count": Byte(to_put),
                "Slot": Byte(slot),
            }
        )
        if nbt_tag is not None:
            new_item["tag"] = json_to_tag(target_nbt)
        inventory.append(new_item)
        remaining -= to_put

    _backup_save(save_path, backups_dir, world_folder)
    p_entry["data"] = serialize_nbt(pnbt)
    repack_save(save_path, orig_ver, ver, entries)
    return _format_inventory(pnbt)


def remove_item(
    game_dir: Path,
    backups_dir: Path,
    world_folder: str,
    player_uid: str,
    item_id: int,
    count: int,
    damage: int = 0,
    nbt_json: str = "",
) -> list[dict]:
    if count <= 0:
        raise ValueError("Количество должно быть больше 0")

    save_path = _save_path(game_dir, world_folder)
    orig_ver, ver, entries = unpack_save(save_path)
    p_entry = _find_player_entry(entries, player_uid)
    pnbt = parse_nbt(p_entry["data"])

    inventory = pnbt.get("Inventory", List[Compound]([]))
    target_nbt = nbt_json or ""

    matching_indices = [
        idx
        for idx, item in enumerate(inventory)
        if int(item["id"]) == item_id
        and int(item.get("Damage", 0)) == damage
        and _normalize_nbt_for_compare(tag_to_json(item.get("tag"))) == _normalize_nbt_for_compare(target_nbt)
    ]

    total_have = sum(int(inventory[idx]["Count"]) for idx in matching_indices)
    if total_have < count:
        raise ValueError(f"В инвентаре недостаточно предметов (есть {total_have}, нужно {count})")

    remaining = int(count)
    to_delete = []
    for idx in matching_indices:
        if remaining <= 0:
            break
        cur = int(inventory[idx]["Count"])
        if cur <= remaining:
            remaining -= cur
            to_delete.append(idx)
        else:
            inventory[idx]["Count"] = Byte(cur - remaining)
            remaining = 0

    for idx in reversed(to_delete):
        del inventory[idx]

    _backup_save(save_path, backups_dir, world_folder)
    p_entry["data"] = serialize_nbt(pnbt)
    repack_save(save_path, orig_ver, ver, entries)
    return _format_inventory(pnbt)


_TEMPLATE_STATS_CACHE: dict[tuple[str, int, int], int] = {}
_REGION_BLOCKS_CACHE: dict[tuple[str, str], tuple[int, dict[int, tuple[int, Counter]]]] = {}
_DEFAULT_TEMPLATE_BLOCKS = 329


def _rle_decompress(data: bytes) -> bytes:
    """Распаковка 4J RLE из чанков регионов TU19."""
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        b = data[i]
        i += 1
        if b == 0xFF:
            if i >= n:
                break
            cnt = data[i]
            i += 1
            if cnt < 3:
                out.extend(b"\xFF" * (cnt + 1))
            else:
                if i >= n:
                    break
                out.extend(bytes([data[i]]) * (cnt + 1))
                i += 1
        else:
            out.append(b)
    return bytes(out)


def _decode_tile_section(raw: bytes, off: int) -> tuple[int, Counter]:
    """Декодирует одну секцию CompressedTileStorage (y=0..127 или 128..255)."""
    if off + 4 > len(raw):
        return 0, Counter()
    bsize = struct.unpack_from(">I", raw, off)[0]
    counts: Counter = Counter()
    if bsize < 1024 or off + 4 + bsize > len(raw):
        return bsize, counts

    table = struct.unpack_from("<512H", raw, off + 4)
    extra = raw[off + 1028 : off + 4 + bsize]
    for v in table:
        t = v & 3
        if t == 3:
            if v & 4:
                tid = (v >> 8) & 0xFF
                if tid:
                    counts[tid] += 64
            else:
                p = (v & 0xFFF8) >> 1
                for b in extra[p : p + 64]:
                    if b:
                        counts[b] += 1
        else:
            bits = 1 << t
            pal_len = 1 << bits
            p = (v & 0xFFFC) >> 1
            pal = extra[p : p + pal_len]
            data_b = extra[p + pal_len : p + pal_len + 8 * bits]
            mask = pal_len - 1
            for q in range(64):
                bp = q * bits
                bi = bp >> 3
                if bi < len(data_b):
                    pi = (data_b[bi] >> (bp & 7)) & mask
                    if pi < len(pal):
                        tid = pal[pi]
                        if tid:
                            counts[tid] += 1
    return bsize, counts


def _count_world_blocks(entries: list[dict], cache_key: str = "") -> tuple[Counter, Counter]:
    """Возвращает счётчики непустых блоков для Overworld и Nether (с CRC32-кэшем регионов/чанков)."""
    ow: Counter = Counter()
    nether: Counter = Counter()

    for e in entries:
        name = e["name"]
        if not name.endswith(".mcr") or name.startswith("DIM1"):
            continue
        target = nether if name.startswith("DIM-1") else ow
        mcr = e["data"]
        reg_crc = zlib.crc32(mcr)
        ckey = (cache_key, name) if cache_key else None
        cached = _REGION_BLOCKS_CACHE.get(ckey) if ckey else None

        if cached and cached[0] == reg_crc:
            for _, cnt in cached[1].values():
                if cnt:
                    target.update(cnt)
            continue

        prev_chunks = cached[1] if cached else {}
        new_chunks: dict[int, tuple[int, Counter]] = {}
        for idx in range(1024):
            val = struct.unpack_from("<I", mcr, idx * 4)[0]
            if not val:
                continue
            pos = (val >> 8) * 4096
            if pos + 8 > len(mcr):
                continue
            raw_len, _ = struct.unpack_from("<II", mcr, pos)
            is_rle = bool(raw_len & 0x80000000)
            zlen = raw_len & 0x7FFFFFFF
            if pos + 8 + zlen > len(mcr):
                continue
            comp = mcr[pos + 8 : pos + 8 + zlen]
            ch_crc = zlib.crc32(comp)
            prev = prev_chunks.get(idx)
            if prev and prev[0] == ch_crc:
                new_chunks[idx] = prev
                if prev[1]:
                    target.update(prev[1])
                continue
            try:
                dec = zlib.decompress(comp)
                raw = _rle_decompress(dec) if is_rle else dec
            except Exception:
                continue
            if len(raw) < 30:
                continue
            bs1, c1 = _decode_tile_section(raw, 26)
            _, c2 = _decode_tile_section(raw, 30 + bs1)
            combined = c1 + c2
            new_chunks[idx] = (ch_crc, combined)
            if combined:
                target.update(combined)

        if ckey:
            _REGION_BLOCKS_CACHE[ckey] = (reg_crc, new_chunks)

    return ow, nether


def _get_template_baseline_blocks() -> int:
    """Считает число блоков в чистом template/saveData.ms (с кэшем)."""
    tpl_path = Path(__file__).resolve().parent / "template" / "saveData.ms"
    if not tpl_path.exists():
        return _DEFAULT_TEMPLATE_BLOCKS
    try:
        st = tpl_path.stat()
        key = (str(tpl_path), st.st_mtime_ns, st.st_size)
        if key not in _TEMPLATE_STATS_CACHE:
            _, _, tentries = unpack_save(tpl_path)
            ow, nether = _count_world_blocks(tentries, cache_key=str(tpl_path))
            _TEMPLATE_STATS_CACHE[key] = sum(ow.values()) + sum(nether.values())
        return _TEMPLATE_STATS_CACHE[key]
    except Exception:
        return _DEFAULT_TEMPLATE_BLOCKS


def _detect_achievements(
    days: int,
    xp: int,
    xp_level: int,
    blocks_placed: int,
    ow: Counter,
    nether: Counter,
    inv_items: list,
    granted_counts: dict[int, int] | None = None,
) -> list[str]:
    """Определяет выполненные достижения по миру, инвентарю и EnderItems."""
    all_blocks = ow + nether
    item_counts: Counter = Counter()
    has_enchanted_weapon = False

    for item in inv_items:
        iid = int(item.get("id", 0))
        item_counts[iid] += max(1, int(item.get("Count", 1)))
        if iid in (267, 268, 272, 276, 283):
            tag = item.get("tag")
            if tag and "ench" in tag and len(tag["ench"]) > 0:
                has_enchanted_weapon = True

    granted = granted_counts or {}

    def has_item(*ids: int) -> bool:
        return any(item_counts.get(i, 0) > 0 for i in ids)

    achieved: list[str] = []

    if days > 0 or xp > 0 or blocks_placed > 0 or bool(item_counts):
        achieved.append("openInventory")
    if has_item(17, 5, 280) or ow.get(5, 0) > 0 or ow.get(58, 0) > 0:
        achieved.append("mineWood")
    if has_item(58) or all_blocks.get(58, 0) > 0:
        achieved.append("buildWorkBench")
    if has_item(270, 274, 257, 285, 278):
        achieved.append("buildPickaxe")
    if has_item(61) or all_blocks.get(61, 0) > 0 or all_blocks.get(62, 0) > 0:
        achieved.append("buildFurnace")
    # Вёдра (325–327) исключены, чтобы стартовые вёдра не засчитывали ачивку сразу
    if has_item(265, 42, 256, 257, 258, 259, 267, 292, 306, 307, 308, 309, 328, 359) or all_blocks.get(42, 0) > 0:
        achieved.append("acquireIron")
    if has_item(290, 291, 292, 293, 294):
        achieved.append("buildHoe")
    if has_item(297):
        achieved.append("makeBread")
    if has_item(354) or all_blocks.get(92, 0) > 0:
        achieved.append("bakeCake")
    if has_item(274, 257, 285, 278):
        achieved.append("buildBetterPickaxe")
    if has_item(350):
        achieved.append("cookFish")
    if (all_blocks.get(66, 0) + all_blocks.get(27, 0) + all_blocks.get(28, 0) + all_blocks.get(157, 0)) >= 10 or has_item(328):
        achieved.append("onARail")
    if has_item(268, 272, 267, 283, 276):
        achieved.append("buildSword")
    if has_item(334, 363, 364):
        achieved.append("killCow")
    if has_item(261) and has_item(262):
        achieved.append("snipeSkeleton")
    if ow.get(90, 0) > 0:
        achieved.append("portal")
    if has_item(373, 379) or all_blocks.get(117, 0) > 0:
        achieved.append("potion")
    if has_item(121, 122) or ow.get(121, 0) > 0 or ow.get(122, 0) > 0:
        achieved.append("theEnd")
    if has_item(122) or ow.get(122, 0) > 0:
        achieved.append("theEnd2")
    if has_item(116) or all_blocks.get(116, 0) > 0:
        achieved.append("enchantments")
    if has_enchanted_weapon or xp_level >= 20:
        achieved.append("overkill")
    if has_item(47) or all_blocks.get(47, 0) > 0:
        achieved.append("bookcase")
    if has_item(367, 352, 262, 289, 287, 375, 368, 369):
        achieved.append("killEnemy")
    if has_item(329):
        achieved.append("flyPig")
    if has_item(264, 57, 276, 277, 278, 279, 293, 310, 311, 312, 313, 84, 116) or all_blocks.get(57,0) > 0 or all_blocks.get(116, 0) > 0:
        achieved.append("diamonds")
    if has_item(370):
        achieved.append("ghast")
    if has_item(369, 377):
        achieved.append("blazeRod")

    return achieved


def read_world_stats(
    game_dir: Path,
    world_folder: str,
    player_uid: str | None = None,
    granted_counts: dict[int, int] | None = None,
) -> dict:
    """Читает сутки, опыт, поставленные блоки (относительно шаблона) и достижения."""
    save_path = _save_path(game_dir, world_folder)
    _, _, entries = unpack_save(save_path)

    days = 0
    xp = 0
    xp_level = 0
    score = 0
    inv_items = []

    for e in entries:
        if e["name"] == "level.dat":
            lnbt = parse_nbt(e["data"])
            d = lnbt.get("Data", lnbt)
            ticks = int(d.get("Time", 0))
            days = max(0, ticks // 24000)

        if player_uid and e["name"] == f"players/{player_uid}.dat":
            pnbt = parse_nbt(e["data"])
            xp = max(0, int(pnbt.get("XpTotal", 0)))
            xp_level = max(0, int(pnbt.get("XpLevel", 0)))
            score = max(0, int(pnbt.get("Score", 0)))
            inv_items.extend(pnbt.get("Inventory", []))
            inv_items.extend(pnbt.get("EnderItems", []))

    ow, nether = _count_world_blocks(entries, cache_key=str(save_path))
    total_blocks = sum(ow.values()) + sum(nether.values())
    baseline_blocks = _get_template_baseline_blocks()
    blocks_placed = max(0, total_blocks - baseline_blocks)

    achievements = _detect_achievements(
        days,
        xp,
        xp_level,
        blocks_placed,
        ow,
        nether,
        inv_items,
        granted_counts=granted_counts,
    )

    return {
        "days": days,
        "xp": xp,
        "score": score,
        "blocks": blocks_placed,
        "achievements": achievements,
    }
