import base64
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import webview
from PIL import Image

import updater
import world_editor


BASE_DIR = Path(__file__).resolve().parent
UI_DIR = BASE_DIR / "ui"
DATA_DIR = updater.get_data_dir()
CONFIG_PATH = DATA_DIR / "launcher_config.json"
GRANTED_LEDGER_PATH = DATA_DIR / "launcher_granted_items.json"
PENDING_OPS_PATH = DATA_DIR / "pending_ops.json"
SKINS_DIR = DATA_DIR / "skins"
BACKUPS_DIR = DATA_DIR / "backups"
TEMPLATE_DIR = BASE_DIR / "template"
SKYBLOCK_WORLD_FOLDER = "SkyblockIsland"
BRIDGE_DLL_SRC = BASE_DIR / "bridge" / "XINPUT9_1_0.dll"

RADMIN_NETWORK = {
    "name": "skyblock_legacy",
    "password": "sky12345678",
}

HTTP_TIMEOUT = (12, 20)  # (connect_timeout, read_timeout) в секундах

# Патч ServerLevel::mayInteract в Minecraft.Client.exe (TU19):
# снимает запрет на выливание лавы в радиусе 16 блоков от точки спавна
_LAVA_SPAWN_ORIG = bytes.fromhex(
    "83bc24b80000000a"  # cmp dword ptr [rsp+0xb8], 10 (Tile::lava_Id)
    "0f8586010000"      # jne +0x186 (return true)
    "488b8150010000"    # mov rax, [rcx+0x150]
    "396850"            # cmp [rax+0x50], ebp
    "0f8576010000"      # jne +0x176 (return true)
)
_LAVA_SPAWN_PATCHED = bytes.fromhex(
    "83bc24b80000000a"
    "e98701000090"      # jmp +0x187; nop (всегда return true)
    "488b8150010000"
    "396850"
    "0f8576010000"
)


DEFAULT_CONFIG = {
    "game_dir": "",
    "auth_token": "",
    "selected_skin": "steve",
    "market_url": "https://skyblock-market.btr-timka.workers.dev",
    "market_api_key": "",
    "radmin_path": r"C:\Program Files (x86)\Radmin VPN\RvRvpnGui.exe",
    "friends": [],
    "online_mode": False,
}


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                cfg.update(saved)
        except Exception:
            pass
    return cfg


def persist_config(cfg: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(tmp, CONFIG_PATH)


def _create_http_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=3,
        connect=3,
        read=0,
        status=2,
        status_forcelist=(502, 503, 504),
        backoff_factor=0.5,
        allowed_methods=frozenset(["GET"]),  # POST никогда не повторяем вслепую
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=4, pool_maxsize=8)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class LauncherAPI:
    def __init__(self):
        self.config = load_config()
        if not (self.config.get("game_dir") or "").strip():
            bundled = updater.detect_bundled_game_dir()
            if bundled:
                self.config["game_dir"] = str(bundled)
                persist_config(self.config)
        self._window = None
        self._delivery_lock = threading.Lock()
        self._sync_lock = threading.Lock()
        self._ledger_lock = threading.Lock()
        self._http_local = threading.local()
        self._last_synced_save_sig: dict[tuple[str, str], tuple[int, int]] = {}
        self._game_session_mode: str | None = None
        self._game_proc = None  # "host" | "join" | None
        self._radmin_autostart_attempted = False
        self._heartbeat_stop = threading.Event()
        self._hb_thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
        self._hb_thread.start()

    @staticmethod
    def _auth_err() -> dict:
        return {"ok": False, "auth_required": True, "error": "Войди в аккаунт"}

    def _get_http(self) -> requests.Session:
        sess = getattr(self._http_local, "session", None)
        if sess is None:
            sess = _create_http_session()
            self._http_local.session = sess
        return sess

    def _http_get(
        self,
        url: str,
        *,
        params: dict | None = None,
        headers: dict | None = None,
        timeout=HTTP_TIMEOUT,
        attempts: int = 3,
    ) -> requests.Response:
        """Безопасный GET с повторами при случайном разрыве соединения."""
        last_exc: Exception | None = None
        for attempt in range(attempts):
            try:
                return self._get_http().get(url, params=params, headers=headers, timeout=timeout)
            except requests.exceptions.RequestException as exc:
                last_exc = exc
                if attempt < attempts - 1:
                    time.sleep(0.5 * (attempt + 1))
        assert last_exc is not None
        raise last_exc

    def _http_post(
        self,
        url: str,
        *,
        json_body: dict | None = None,
        headers: dict | None = None,
        timeout=HTTP_TIMEOUT,
    ) -> requests.Response:
        """POST через keep-alive сессию текущего потока (повторы только на connect)."""
        return self._get_http().post(url, json=json_body, headers=headers, timeout=timeout)

    def _post_idempotent(
        self,
        url: str,
        json_body: dict,
        request_id: str,
    ) -> tuple[str, dict | None, str]:
        """
        Возвращает (state, data, err_msg):
          - "ok"      : сервер подтвердил успех
          - "reject"  : запрос точно не выполнен (ConnectTimeout или HTTP 4xx) — откат безопасен
          - "unknown" : статус неизвестен (ReadTimeout/5xx/обрыв) — НЕ откатывать предмет
        """
        headers = self._market_headers(request_id=request_id)
        for attempt in range(2):
            try:
                r = self._http_post(url, json_body=json_body, headers=headers)
            except requests.exceptions.ConnectTimeout as exc:
                return "reject", None, f"Таймаут подключения: {exc}"
            except (requests.exceptions.ReadTimeout, requests.exceptions.RequestException) as exc:
                if attempt == 0:
                    time.sleep(1.0)
                    continue
                return "unknown", None, f"Связь прервалась после отправки запроса: {exc}"

            if r.status_code == 401:
                return "reject", {"auth_required": True}, "Войди в аккаунт"
            if 400 <= r.status_code < 500:
                try:
                    d = r.json()
                    return "reject", d, d.get("error", f"Ошибка сервера ({r.status_code})")
                except Exception:
                    return "reject", None, f"Запрос отклонён ({r.status_code})"
            if r.status_code >= 500:
                if attempt == 0:
                    time.sleep(1.0)
                    continue
                return "unknown", None, f"Ошибка сервера ({r.status_code})"

            try:
                data = r.json()
            except Exception as exc:
                return "unknown", None, f"Не удалось прочитать ответ сервера: {exc}"

            if data.get("ok"):
                return "ok", data, ""
            return "reject", data, data.get("error", "Операция отклонена")
        return "unknown", None, "Неизвестный статус операции"

    # --- Реестр выданных лаунчером предметов и очередь проверки ---
    def _load_granted_items(self) -> dict[int, int]:
        with self._ledger_lock:
            if not GRANTED_LEDGER_PATH.exists():
                return {}
            try:
                raw = json.loads(GRANTED_LEDGER_PATH.read_text(encoding="utf-8"))
                return {int(k): int(v) for k, v in raw.items()} if isinstance(raw, dict) else {}
            except Exception:
                return {}

    def _record_granted_item(self, item_id: int, count: int) -> None:
        with self._ledger_lock:
            cur: dict[str, int] = {}
            if GRANTED_LEDGER_PATH.exists():
                try:
                    loaded = json.loads(GRANTED_LEDGER_PATH.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        cur = {str(k): int(v) for k, v in loaded.items()}
                except Exception:
                    cur = {}
            key = str(int(item_id))
            cur[key] = cur.get(key, 0) + max(0, int(count))
            GRANTED_LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
            tmp = GRANTED_LEDGER_PATH.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, GRANTED_LEDGER_PATH)

    def _save_pending_op(self, op: dict) -> None:
        with self._ledger_lock:
            items = []
            if PENDING_OPS_PATH.exists():
                try:
                    loaded = json.loads(PENDING_OPS_PATH.read_text(encoding="utf-8"))
                    if isinstance(loaded, list):
                        items = loaded
                except Exception:
                    items = []
            items.append({**op, "ts": int(time.time())})
            PENDING_OPS_PATH.parent.mkdir(parents=True, exist_ok=True)
            tmp = PENDING_OPS_PATH.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, PENDING_OPS_PATH)

    def _has_inventory_space(self, game_dir: Path, world_folder: str, player_uid: str) -> tuple[bool, str]:
        """Проверяет, что мир доступен и в основном инвентаре (слоты 0..35) есть хотя бы 1 свободный слот."""
        try:
            inv = world_editor.get_inventory(game_dir, world_folder, player_uid)
        except Exception as exc:
            return False, f"Не удалось прочитать инвентарь мира: {exc}"
        used_main_slots = {int(it["slot"]) for it in inv if 0 <= int(it.get("slot", -1)) <= 35}
        if len(used_main_slots) >= 36:
            return False, "Инвентарь полон — освободи хотя бы 1 слот в игре перед получением доставки"
        return True, ""

    def poll_world_sync(
        self,
        world_folder: str | None = None,
        player_uid: str | None = None,
        force: bool = False,
    ) -> dict:
        if not self._sync_lock.acquire(blocking=False):
            return {"ok": True, "changed": False}
        try:
            token = (self.config.get("auth_token") or "").strip()
            if not token:
                return {"ok": False, "changed": False}
            game_dir_str = (self.config.get("game_dir") or "").strip()
            if not game_dir_str:
                return {"ok": False, "changed": False}

            game_dir = Path(game_dir_str)
            target_world = (world_folder or SKYBLOCK_WORLD_FOLDER).strip() or SKYBLOCK_WORLD_FOLDER
            save_path = game_dir / "Windows64" / "GameHDD" / target_world / "saveData.ms"
            if not save_path.exists():
                if force:
                    return {"ok": False, "changed": False, "error": "Сначала зайди в мир Skyblock один раз"}
                return {"ok": True, "changed": False}

            try:
                st = save_path.stat()
            except OSError:
                return {"ok": True, "changed": False}

            # Ждём 1.5 сек после сохранения, чтобы игра точно дописала saveData.ms
            if not force and (time.time() - st.st_mtime) < 1.5:
                return {"ok": True, "changed": False}

            cache_key = (token, target_world)
            sig = (st.st_mtime_ns, st.st_size)
            if not force and self._last_synced_save_sig.get(cache_key) == sig:
                return {"ok": True, "changed": False}

            uid = player_uid
            if not uid:
                try:
                    worlds = world_editor.list_worlds(game_dir)
                    sb = next((w for w in worlds if w["folder"] == target_world), None)
                    if sb:
                        uid = sb.get("default_player") or (sb["players"][0] if sb.get("players") else None)
                except Exception:
                    pass

            res = self.sync_stats(target_world, uid)
            if res.get("ok"):
                self._last_synced_save_sig[cache_key] = sig
                res["changed"] = True
                return res
            return {
                "ok": False,
                "changed": False,
                "auth_required": bool(res.get("auth_required")),
                "error": res.get("error", ""),
            }
        finally:
            self._sync_lock.release()

    # --- Статистика и награды монетами ---
    def get_stats(self) -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        try:
            r = self._http_get(
                f"{self._market_base()}/stats/me",
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Не удалось загрузить статистику")}
            return {"ok": True, "stats": data["stats"]}
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сети: {exc}"}

    def sync_stats(self, world_folder: str, player_uid: str | None = None) -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        game_dir_str = (self.config.get("game_dir") or "").strip()
        if not game_dir_str:
            return {"ok": False, "error": "Сначала выбери папку с игрой"}

        target_world = (world_folder or SKYBLOCK_WORLD_FOLDER).strip() or SKYBLOCK_WORLD_FOLDER

        try:
            raw_stats = world_editor.read_world_stats(
                Path(game_dir_str),
                target_world,
                player_uid,
                granted_counts=self._load_granted_items(),
            )
        except Exception as exc:
            return {"ok": False, "error": f"Не удалось прочитать мир: {exc}"}

        try:
            r = self._http_post(
                f"{self._market_base()}/stats/sync",
                json_body=raw_stats,
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Ошибка синхронизации")}
            gained = data.get("gained") or {}
            gained_total = int(gained.get("total", 0))
            new_ach = gained.get("new_achievements") or []

            if gained_total > 0:
                msg = f"Начислено +{gained_total} монет за статистику!"
                if new_ach:
                    titles = ", ".join(a["title"] for a in new_ach[:2])
                    if len(new_ach) > 2:
                        titles += f" и ещё {len(new_ach) - 2}"
                    msg += f" Достижения: {titles}"
            else:
                msg = "Новых наград пока нет — поиграй ещё!"

            return {
                "ok": True,
                "gained": gained,
                "balance": data["balance"],
                "stats": data["stats"],
                "message": msg,
            }
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сервера: {exc}"}

    # --- Бесконечные квесты со сдачей предметов ---
    def _enrich_quests(
        self,
        quests: list[dict],
        world_folder: str | None = None,
        player_uid: str | None = None,
    ) -> list[dict]:
        counts_map: dict[tuple[int, int], int] = {}
        game_dir_str = (self.config.get("game_dir") or "").strip()
        target_world = (world_folder or SKYBLOCK_WORLD_FOLDER).strip() or SKYBLOCK_WORLD_FOLDER

        if game_dir_str and player_uid:
            try:
                inv = world_editor.get_inventory(Path(game_dir_str), target_world, player_uid)
                for it in inv:
                    if it.get("nbt_json"):
                        continue
                    key = (int(it["id"]), int(it.get("damage", 0)))
                    counts_map[key] = counts_map.get(key, 0) + int(it["count"])
            except Exception:
                pass

        enriched = []
        for q in quests:
            iid = int(q["item_id"])
            dmg = int(q.get("damage", 0))
            need = int(q["count"])
            have = counts_map.get((iid, dmg), 0)
            enriched.append(
                {
                    **q,
                    "item_name": world_editor.item_label(iid, dmg),
                    "have_count": have,
                    "can_complete": have >= need,
                }
            )
        return enriched

    def get_quests(
        self,
        world_folder: str | None = None,
        player_uid: str | None = None,
    ) -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        try:
            r = self._http_get(
                f"{self._market_base()}/quests",
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Не удалось загрузить квесты")}
            quests = self._enrich_quests(data.get("quests") or [], world_folder, player_uid)
            return {"ok": True, "quests": quests}
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сети: {exc}"}

    def complete_quest(
        self,
        slot: int,
        quest_id: str,
        world_folder: str,
        player_uid: str,
    ) -> dict:
        if not self._delivery_lock.acquire(blocking=False):
            return {"ok": False, "error": "Подожди завершения предыдущей операции с миром"}
        try:
            if not (self.config.get("auth_token") or "").strip():
                return self._auth_err()
            if self._is_game_running():
                return {
                    "ok": False,
                    "error": "Закрой Minecraft перед сдачей квеста, иначе игра перезапишет сохранение",
                }
            game_dir_str = (self.config.get("game_dir") or "").strip()
            if not game_dir_str:
                return {"ok": False, "error": "Сначала выбери папку с игрой"}
            if not player_uid:
                return {
                    "ok": False,
                    "error": "Сначала зайди в мир Skyblock один раз, чтобы создался профиль",
                }

            game_dir = Path(game_dir_str)
            target_world = (world_folder or SKYBLOCK_WORLD_FOLDER).strip() or SKYBLOCK_WORLD_FOLDER

            q_resp = self._http_get(
                f"{self._market_base()}/quests",
                headers=self._market_headers(),
            )
            if q_resp.status_code == 401:
                return self._auth_err()
            q_data = q_resp.json()
            if not q_data.get("ok"):
                return {"ok": False, "error": q_data.get("error", "Не удалось проверить квест")}

            quest = next(
                (
                    q
                    for q in (q_data.get("quests") or [])
                    if int(q["slot"]) == int(slot) and str(q["id"]) == str(quest_id)
                ),
                None,
            )
            if not quest:
                return {"ok": False, "error": "Квест уже обновился — нажми «Обновить»"}

            item_id = int(quest["item_id"])
            damage = int(quest.get("damage", 0))
            count = int(quest["count"])

            try:
                world_editor.remove_item(
                    game_dir,
                    BACKUPS_DIR,
                    target_world,
                    player_uid,
                    item_id,
                    count,
                    damage,
                    nbt_json="",
                )
            except Exception as exc:
                return {"ok": False, "error": str(exc)}

            request_id = str(uuid.uuid4())
            state, data, err = self._post_idempotent(
                f"{self._market_base()}/quests/complete",
                {"slot": int(slot), "quest_id": str(quest_id)},
                request_id,
            )

            if state == "reject":
                try:
                    world_editor.add_item(
                        game_dir,
                        BACKUPS_DIR,
                        target_world,
                        player_uid,
                        item_id,
                        count,
                        damage,
                        nbt_json="",
                    )
                except Exception:
                    pass
                if data and data.get("auth_required"):
                    return self._auth_err()
                return {"ok": False, "error": f"Не удалось сдать квест: {err}"}

            if state == "unknown":
                self._save_pending_op(
                    {
                        "type": "quest_complete",
                        "request_id": request_id,
                        "slot": int(slot),
                        "quest_id": str(quest_id),
                        "item_id": item_id,
                        "damage": damage,
                        "count": count,
                    }
                )
                return {
                    "ok": False,
                    "error": (
                        "Связь прервалась после отправки квеста. Предмет не возвращён "
                        "во избежание дюпа — нажми «Обновить», чтобы проверить награду."
                    ),
                }

            quests = self._enrich_quests(data.get("quests") or [], target_world, player_uid)
            reward_type = data.get("reward_type", "coins")
            reward_coins = int(data.get("reward_coins", 0))
            msg = (
                "Сложный квест выполнен! Открываем обычный сундук..."
                if reward_type == "common_crate"
                else f"Квест выполнен! Начислено +{reward_coins} монет"
            )

            return {
                "ok": True,
                "reward_type": reward_type,
                "reward_coins": reward_coins,
                "crate_type": data.get("crate_type"),
                "drops": data.get("drops") or [],
                "balance": data.get("balance"),
                "quests": quests,
                "message": msg,
            }
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка: {exc}"}
        finally:
            self._delivery_lock.release()

    # --- Аккаунты и сессии ---
    def auth_check(self) -> dict:
        token = (self.config.get("auth_token") or "").strip()
        if not token:
            return {"ok": True, "logged_in": False}
        try:
            r = self._http_get(
                f"{self._market_base()}/users/me",
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                self.config["auth_token"] = ""
                persist_config(self.config)
                return {"ok": True, "logged_in": False}
            data = r.json()
            if not data.get("ok"):
                return {"ok": True, "logged_in": False}
            self.config["username"] = data["username"]
            persist_config(self.config)
            return {
                "ok": True,
                "logged_in": True,
                "username": data["username"],
                "balance": data.get("balance", 0),
            }
        except Exception as exc:
            return {"ok": False, "logged_in": False, "error": f"Нет связи с сервером: {exc}"}

    def auth_register(self, username: str, password: str) -> dict:
        try:
            r = self._http_post(
                f"{self._market_base()}/auth/register",
                json_body={"username": (username or "").strip(), "password": password or ""},
                headers=self._market_headers(),
            )
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Ошибка регистрации")}
            self.config["username"] = data["username"]
            self.config["auth_token"] = data["token"]
            persist_config(self.config)
            return {
                "ok": True,
                "username": data["username"],
                "balance": data.get("balance", 0),
                "message": f"Добро пожаловать, {data['username']}!",
            }
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сети: {exc}"}

    def auth_login(self, username: str, password: str) -> dict:
        try:
            r = self._http_post(
                f"{self._market_base()}/auth/login",
                json_body={"username": (username or "").strip(), "password": password or ""},
                headers=self._market_headers(),
            )
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Не удалось войти")}
            self.config["username"] = data["username"]
            self.config["auth_token"] = data["token"]
            persist_config(self.config)
            return {
                "ok": True,
                "username": data["username"],
                "balance": data.get("balance", 0),
                "message": f"С возвращением, {data['username']}!",
            }
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сети: {exc}"}

    def auth_logout(self) -> dict:
        try:
            if self.config.get("auth_token"):
                self._http_post(
                    f"{self._market_base()}/auth/logout",
                    headers=self._market_headers(),
                    timeout=(6, 8),
                )
        except Exception:
            pass
        self.config["auth_token"] = ""
        self.config["username"] = ""
        persist_config(self.config)
        return {"ok": True, "message": "Ты вышел из аккаунта"}

    # --- Менеджер скинов ---
    def _find_game_char_png(self) -> Path | None:
        game_dir_str = (self.config.get("game_dir") or "").strip()
        if not game_dir_str:
            return None
        d = Path(game_dir_str)
        for candidate in (
            d / "Common" / "res" / "mob" / "char.png",
            d / "Windows64" / "Common" / "res" / "mob" / "char.png",
        ):
            if candidate.exists():
                return candidate
        return None

    def _save_skin_as_legacy_64x32(self, src_path: Path, dst_path: Path) -> None:
        with Image.open(src_path) as raw_img:
            img = raw_img.convert("RGBA")
            w, h = img.size

            if w == h:
                base = img.crop((0, 0, w, h // 2))
                overlays = (
                    ((0, h // 2, w // 4, (h * 3) // 4), (0, h // 4)),
                    ((w // 4, h // 2, (w * 5) // 8, (h * 3) // 4), (w // 4, h // 4)),
                    (((w * 5) // 8, h // 2, (w * 7) // 8, (h * 3) // 4), ((w * 5) // 8, h // 4)),
                )
                for src_box, dst_xy in overlays:
                    overlay = img.crop(src_box)
                    dst_box = (dst_xy[0], dst_xy[1], dst_xy[0] + overlay.width, dst_xy[1] + overlay.height)
                    merged = Image.alpha_composite(base.crop(dst_box), overlay)
                    base.paste(merged, dst_xy)
            elif w == h * 2:
                base = img.copy()
            else:
                base = img.resize((64, 32), Image.Resampling.NEAREST)

            if base.width < 64 or base.width % 64 != 0:
                base = base.resize((64, 32), Image.Resampling.NEAREST)

            s = base.width // 64

            arm_gap = base.crop((54 * s, 20 * s, 56 * s, 32 * s))
            if arm_gap.getchannel("A").getbbox() is None:
                arm_src = base.crop((40 * s, 16 * s, 56 * s, 32 * s))
                arm_fixed = Image.new("RGBA", (16 * s, 16 * s), (0, 0, 0, 0))
                arm_fixed.paste(arm_src.crop((0, 4 * s, 4 * s, 16 * s)), (0, 4 * s))
                arm_fixed.paste(
                    arm_src.crop((4 * s, 4 * s, 7 * s, 16 * s)).resize((4 * s, 12 * s), Image.Resampling.NEAREST),
                    (4 * s, 4 * s),
                )
                arm_fixed.paste(arm_src.crop((7 * s, 4 * s, 11 * s, 16 * s)), (8 * s, 4 * s))
                arm_fixed.paste(
                    arm_src.crop((11 * s, 4 * s, 14 * s, 16 * s)).resize((4 * s, 12 * s), Image.Resampling.NEAREST),
                    (12 * s, 4 * s),
                )
                arm_fixed.paste(
                    arm_src.crop((4 * s, 0, 7 * s, 4 * s)).resize((4 * s, 4 * s), Image.Resampling.NEAREST),
                    (4 * s, 0),
                )
                arm_fixed.paste(
                    arm_src.crop((7 * s, 0, 10 * s, 4 * s)).resize((4 * s, 4 * s), Image.Resampling.NEAREST),
                    (8 * s, 0),
                )
                base.paste(arm_fixed, (40 * s, 16 * s))

            solid_regions = (
                (8 * s, 0, 24 * s, 8 * s),
                (0, 8 * s, 32 * s, 16 * s),
                (4 * s, 16 * s, 12 * s, 20 * s),
                (0, 20 * s, 16 * s, 32 * s),
                (20 * s, 16 * s, 36 * s, 20 * s),
                (16 * s, 20 * s, 40 * s, 32 * s),
                (44 * s, 16 * s, 52 * s, 20 * s),
                (40 * s, 20 * s, 56 * s, 32 * s),
            )
            px = base.load()
            for x0, y0, x1, y1 in solid_regions:
                for y in range(y0, y1):
                    for x in range(x0, x1):
                        r, g, b, a = px[x, y]
                        if a == 0:
                            fallback = (32, 32, 32, 255)
                            if x > x0 and px[x - 1, y][3] > 0:
                                fallback = (*px[x - 1, y][:3], 255)
                            elif y > y0 and px[x, y - 1][3] > 0:
                                fallback = (*px[x, y - 1][:3], 255)
                            px[x, y] = fallback
                        elif a < 255:
                            px[x, y] = (r, g, b, 255)

            base.save(dst_path, format="PNG")

    def _apply_skin_to_game(self, skin_path: Path | None) -> bool:
        char_png = self._find_game_char_png()
        if not char_png:
            return False
        backup_png = char_png.with_name("char_original_backup.png")
        if not backup_png.exists():
            shutil.copy2(char_png, backup_png)
        if skin_path and skin_path.exists():
            self._save_skin_as_legacy_64x32(skin_path, char_png)
            return True
        if backup_png.exists():
            shutil.copy2(backup_png, char_png)
        return False

    def list_skins(self) -> dict:
        SKINS_DIR.mkdir(parents=True, exist_ok=True)
        skins = []
        for p in sorted(SKINS_DIR.glob("*.png"), key=lambda x: x.stat().st_mtime, reverse=True):
            try:
                b64 = base64.b64encode(p.read_bytes()).decode("ascii")
                skins.append(
                    {
                        "filename": p.name,
                        "name": p.stem,
                        "data_url": f"data:image/png;base64,{b64}",
                    }
                )
            except Exception:
                continue
        return {
            "ok": True,
            "skins": skins,
            "selected_skin": self.config.get("selected_skin", ""),
        }

    def upload_skin(self) -> dict:
        if not self._window:
            return {"ok": False, "error": "Окно ещё не инициализировано"}
        try:
            dialog_type = (
                webview.FileDialog.OPEN
                if hasattr(webview, "FileDialog")
                else webview.OPEN_DIALOG
            )
            result = self._window.create_file_dialog(
                dialog_type,
                allow_multiple=False,
                file_types=("PNG скины (*.png)",),
            )
            if not result:
                return {"ok": False, "error": "Выбор отменён"}

            src = Path(result if isinstance(result, str) else str(result[0]))
            if src.suffix.lower() != ".png" or not src.exists():
                return {"ok": False, "error": "Выбери файл скина в формате .png"}

            SKINS_DIR.mkdir(parents=True, exist_ok=True)
            target = SKINS_DIR / src.name
            counter = 1
            while target.exists():
                target = SKINS_DIR / f"{src.stem}_{counter}.png"
                counter += 1

            shutil.copy2(src, target)
            listing = self.list_skins()
            return {
                "ok": True,
                "uploaded": target.name,
                "skins": listing["skins"],
                "selected_skin": listing["selected_skin"],
                "message": f"Скин «{target.stem}» загружен",
            }
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка загрузки скина: {exc}"}

    def equip_skin(self, filename: str) -> dict:
        safe_name = Path(filename or "").name
        skin_path = SKINS_DIR / safe_name
        if not safe_name or not skin_path.exists():
            return {"ok": False, "error": "Файл скина не найден"}

        self.config["selected_skin"] = safe_name
        persist_config(self.config)
        applied = self._apply_skin_to_game(skin_path)
        msg = (
            f"Скин «{skin_path.stem}» надет и установлен в игру"
            if applied
            else f"Скин «{skin_path.stem}» выбран в лаунчере"
        )
        return {"ok": True, "selected_skin": safe_name, "message": msg}

    def delete_skin(self, filename: str) -> dict:
        safe_name = Path(filename or "").name
        skin_path = SKINS_DIR / safe_name
        if not safe_name or not skin_path.exists():
            return {"ok": False, "error": "Файл скина не найден"}

        try:
            skin_path.unlink()
        except Exception as exc:
            return {"ok": False, "error": f"Не удалось удалить скин: {exc}"}

        if self.config.get("selected_skin") == safe_name:
            self.config["selected_skin"] = ""
            persist_config(self.config)
            self._apply_skin_to_game(None)

        listing = self.list_skins()
        return {
            "ok": True,
            "skins": listing["skins"],
            "selected_skin": listing["selected_skin"],
            "message": f"Скин «{skin_path.stem}» удалён",
        }

    def set_window(self, window):
        self._window = window

    # --- Внутренние хелперы ---
    def _find_game_exe(self, game_dir_str: str) -> Path | None:
        if not game_dir_str:
            return None
        d = Path(game_dir_str)
        for candidate in (
            d / "Minecraft.Client.exe",
            d / "Windows64" / "Minecraft.Client.exe",
        ):
            if candidate.exists():
                return candidate
        return None

    def _game_exe_exists(self, game_dir_str: str) -> bool:
        return self._find_game_exe(game_dir_str) is not None

    def _is_game_running(self) -> bool:
        if self._game_proc is not None:
            if self._game_proc.poll() is None:
                return True
            self._game_proc = None
        try:
            out = subprocess.check_output(
                ["tasklist", "/FI", "IMAGENAME eq Minecraft.Client.exe", "/NH"],
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=3,
            )
            return b"minecraft.client.exe" in out.lower()
        except Exception:
            return False

    def _is_host_port_listening(self, port: int = 25565) -> bool:
        try:
            out = subprocess.check_output(
                ["netstat", "-ano", "-p", "TCP"],
                text=True,
                encoding="oem",
                errors="ignore",
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=3,
            )
        except Exception:
            return False

        port_str = str(int(port))
        for line in out.splitlines():
            parts = line.split()
            if len(parts) < 4 or parts[0].upper() != "TCP":
                continue
            local_addr, state = parts[1], parts[3].upper()
            if local_addr.rsplit(":", 1)[-1] == port_str and state in ("LISTENING", "ПРОСЛУШИВАНИЕ"):
                return True
        return False

    def _detect_presence_status(self) -> str:
        if not self._is_game_running():
            self._game_session_mode = None
            return "online"
        if self._game_session_mode == "join":
            return "in_friend_world"
        if self._game_session_mode == "solo":
            return "online"
        if self._game_session_mode == "host":
            return "in_world"
        if self._is_host_port_listening(25565):
            return "in_world"
        return "online"

    def _heartbeat_loop(self) -> None:
        while not self._heartbeat_stop.wait(12.0):
            try:
                if (self.config.get("auth_token") or "").strip():
                    self.send_heartbeat()
            except Exception:
                pass

    def _trigger_heartbeat_async(self) -> None:
        threading.Thread(target=self.send_heartbeat, daemon=True).start()

    def _skyblock_dir(self) -> Path | None:
        game_dir = (self.config.get("game_dir") or "").strip()
        if not game_dir:
            return None
        return Path(game_dir) / "Windows64" / "GameHDD" / SKYBLOCK_WORLD_FOLDER

    def _market_base(self) -> str:
        url = (self.config.get("market_url") or DEFAULT_CONFIG["market_url"]).strip()
        return url.rstrip("/")

    def _market_headers(self, request_id: str | None = None) -> dict:
        headers = {"Content-Type": "application/json"}
        api_key = (self.config.get("market_api_key") or "").strip()
        if api_key:
            headers["X-API-Key"] = api_key
        token = (self.config.get("auth_token") or "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if request_id:
            headers["X-Request-Id"] = request_id
        return headers

    # --- Конфиг и выбор папки ---
    def get_config(self) -> dict:
        valid = self._game_exe_exists(self.config.get("game_dir", ""))
        return {
            "ok": True,
            **self.config,
            "valid": valid,
            "exe_found": valid,
            "skyblock_world": SKYBLOCK_WORLD_FOLDER,
            "radmin_network": RADMIN_NETWORK,
            "config": self.config,
        }

    def save_config(self, patch: dict) -> dict:
        if not isinstance(patch, dict):
            return {"ok": False, "error": "Некорректные настройки"}

        allowed_keys = (
            "game_dir",
            "selected_skin",
            "market_url",
            "market_api_key",
            "radmin_path",
            "online_mode",
        )
        for key in allowed_keys:
            if key in patch:
                self.config[key] = patch[key]

        persist_config(self.config)
        valid = self._game_exe_exists(self.config.get("game_dir", ""))
        return {
            "ok": True,
            **self.config,
            "valid": valid,
            "exe_found": valid,
            "skyblock_world": SKYBLOCK_WORLD_FOLDER,
            "radmin_network": RADMIN_NETWORK,
            "config": self.config,
            "message": "Настройки сохранены",
        }

    def choose_game_dir(self) -> dict:
        if not self._window:
            return {"ok": False, "error": "Окно ещё не инициализировано"}
        try:
            dialog_type = (
                webview.FileDialog.FOLDER
                if hasattr(webview, "FileDialog")
                else webview.FOLDER_DIALOG
            )
            result = self._window.create_file_dialog(dialog_type)
            if not result:
                return {"ok": False, "error": "Выбор отменён"}

            folder = result if isinstance(result, str) else str(result[0])
            self.config["game_dir"] = folder
            persist_config(self.config)
            valid = self._game_exe_exists(folder)

            return {
                "ok": True,
                "game_dir": folder,
                "path": folder,
                "folder": folder,
                "valid": valid,
                "exe_found": valid,
                "skyblock_world": SKYBLOCK_WORLD_FOLDER,
                "radmin_network": RADMIN_NETWORK,
                **self.config,
                "config": self.config,
            }
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка выбора папки: {exc}"}

    select_game_dir = choose_game_dir
    pick_game_dir = choose_game_dir
    browse_game_dir = choose_game_dir

    # --- Шаблон Skyblock и запуск игры ---
    def ensure_skyblock_world(self) -> dict:
        target_dir = self._skyblock_dir()
        if not target_dir:
            return {"ok": False, "error": "Сначала выбери папку с игрой"}

        template_save = TEMPLATE_DIR / "saveData.ms"
        if not template_save.exists():
            return {"ok": False, "error": "Не найден шаблон template/saveData.ms"}

        target_save = target_dir / "saveData.ms"
        if target_save.exists():
            return {"ok": True, "created": False, "folder": SKYBLOCK_WORLD_FOLDER}

        target_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(template_save, target_save)

        thumb = TEMPLATE_DIR / "saveThumbnail.png"
        if thumb.exists():
            shutil.copy2(thumb, target_dir / "saveThumbnail.png")

        return {
            "ok": True,
            "created": True,
            "folder": SKYBLOCK_WORLD_FOLDER,
            "message": "Создан базовый мир Skyblock",
        }

    def reset_skyblock_world(self) -> dict:
        if self._is_game_running():
            return {"ok": False, "error": "Сначала закрой Minecraft"}

        target_dir = self._skyblock_dir()
        if not target_dir:
            return {"ok": False, "error": "Сначала выбери папку с игрой"}

        target_save = target_dir / "saveData.ms"
        if target_save.exists():
            BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target_save, BACKUPS_DIR / "SkyblockIsland_before_reset.ms")
            target_save.unlink()

        if GRANTED_LEDGER_PATH.exists():
            try:
                GRANTED_LEDGER_PATH.unlink()
            except OSError:
                pass

        return self.ensure_skyblock_world()

    def _ensure_bridge_dll(self, exe_path: Path) -> bool:
        """Копирует актуальную XINPUT9_1_0.dll в папку с Minecraft.Client.exe."""
        if self._is_game_running() or not BRIDGE_DLL_SRC.exists():
            return False
        dst = exe_path.parent / "XINPUT9_1_0.dll"
        try:
            if dst.exists() and dst.stat().st_size == BRIDGE_DLL_SRC.stat().st_size:
                if dst.read_bytes() == BRIDGE_DLL_SRC.read_bytes():
                    return True
            shutil.copy2(BRIDGE_DLL_SRC, dst)
            return True
        except Exception:
            return False

    def _ensure_lava_spawn_patch(self, exe_path: Path) -> bool:
        """Отключает запрет на выливание лавы рядом со спавном (с бэкапом оригинала)."""
        if self._is_game_running():
            return False
        try:
            data = exe_path.read_bytes()
            if _LAVA_SPAWN_PATCHED in data:
                return True
            if data.count(_LAVA_SPAWN_ORIG) != 1:
                return False
            backup_path = exe_path.with_name(exe_path.name + ".orig")
            if not backup_path.exists():
                shutil.copy2(exe_path, backup_path)
            patched = data.replace(_LAVA_SPAWN_ORIG, _LAVA_SPAWN_PATCHED, 1)
            exe_path.write_bytes(patched)
            return True
        except Exception:
            return False

    @staticmethod
    def _parse_join_target(raw: str, default_port: int = 25565):
        text = (raw or "").strip()
        if not text:
            return None, None, "Укажи IP друга"
        host = text
        port = default_port
        if ":" in text:
            parts = text.rsplit(":", 1)
            host = parts[0].strip()
            port_str = parts[1].strip()
            if not port_str.isdigit():
                return None, None, "Порт должен быть числом (например, 26.1.2.3:25565)"
            port = int(port_str)
            if not (1 <= port <= 65535):
                return None, None, "Порт должен быть в диапазоне 1–65535"
        if not host or any(ch.isspace() for ch in host):
            return None, None, "Некорректный IP адрес"
        return host, port, None

    def _spawn_game(self, exe_path: Path, username: str, env_overrides: dict, extra_args=None) -> dict:
        env = os.environ.copy()
        for key in (
            "SKYBLOCK_AUTOLOAD",
            "SKYBLOCK_AUTOJOIN",
            "SKYBLOCK_AUTOJOIN_PORT",
            "SKYBLOCK_AUTOJOIN_NAME",
            "SKYBLOCK_AUTOEXIT",
        ):
            env.pop(key, None)
        env.update(env_overrides)

        cmd = [str(exe_path), "-name", username, "-fullscreen"]
        if extra_args:
            cmd.extend(extra_args)

        try:
            self._game_proc = subprocess.Popen(cmd, cwd=str(exe_path.parent), env=env)
            return {"ok": True, "message": f"Запуск Minecraft как {username}..."}
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка запуска: {exc}"}

    def launch_game(self, online_mode: bool | None = None) -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        game_dir_str = (self.config.get("game_dir") or "").strip()
        exe_path = self._find_game_exe(game_dir_str)
        if not exe_path:
            return {"ok": False, "error": "Не найден Minecraft.Client.exe в выбранной папке"}

        self.ensure_skyblock_world()
        self._ensure_lava_spawn_patch(exe_path)
        self._ensure_bridge_dll(exe_path)

        selected_skin = (self.config.get("selected_skin") or "").strip()
        if selected_skin:
            skin_file = SKINS_DIR / Path(selected_skin).name
            if skin_file.exists():
                self._apply_skin_to_game(skin_file)

        username = (self.config.get("username") or "Player").strip() or "Player"
        res = self._spawn_game(
            exe_path,
            username,
            {
                "SKYBLOCK_AUTOLOAD": SKYBLOCK_WORLD_FOLDER,
                "SKYBLOCK_AUTOEXIT": "1",
            },
        )
        is_online = bool(self.config.get("online_mode", False)) if online_mode is None else bool(online_mode)
        self.config["online_mode"] = is_online
        persist_config(self.config)
        if res.get("ok"):
            self._game_session_mode = "host" if is_online else "solo"
            res["message"] = (
                "Запуск Minecraft (Онлайн — друзья могут зайти)..."
                if is_online
                else "Запуск Minecraft (Оффлайн — закрыто для друзей)..."
            )
            self._trigger_heartbeat_async()
        return res

    def join_friend(self, ip: str, name: str = "") -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        host, port, err = self._parse_join_target(ip)
        if err:
            return {"ok": False, "error": err}

        game_dir_str = (self.config.get("game_dir") or "").strip()
        exe_path = self._find_game_exe(game_dir_str)
        if not exe_path:
            return {"ok": False, "error": "Не найден Minecraft.Client.exe в выбранной папке"}

        self._ensure_lava_spawn_patch(exe_path)
        self._ensure_bridge_dll(exe_path)

        selected_skin = (self.config.get("selected_skin") or "").strip()
        if selected_skin:
            skin_file = SKINS_DIR / Path(selected_skin).name
            if skin_file.exists():
                self._apply_skin_to_game(skin_file)

        username = (self.config.get("username") or "Player").strip() or "Player"
        friend_name = (name or "Friend").strip() or "Friend"
        res = self._spawn_game(
            exe_path,
            username,
            {
                "SKYBLOCK_AUTOJOIN": host,
                "SKYBLOCK_AUTOJOIN_PORT": str(port),
                "SKYBLOCK_AUTOJOIN_NAME": friend_name,
                "SKYBLOCK_AUTOEXIT": "1",
            },
            extra_args=["-ip", host, "-port", str(port)],
        )
        if res.get("ok"):
            self._game_session_mode = "join"
            self._trigger_heartbeat_async()
            res["message"] = f"Подключение к {friend_name} ({host}:{port})..."
        return res

    # --- RadminVPN, онлайн-присутствие и социальные функции ---
    def get_radmin_status(self) -> dict:
        running = False
        connected = False
        ip = None
        exe = Path(self.config.get("radmin_path") or DEFAULT_CONFIG["radmin_path"])
        installed = exe.exists()

        try:
            tasks = subprocess.check_output(
                ["tasklist", "/NH"],
                text=True,
                encoding="oem",
                errors="ignore",
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=3,
            )
            running = "RvControlSvc.exe" in tasks or "RvRvpnGui.exe" in tasks
        except Exception:
            pass

        try:
            ipcfg = subprocess.check_output(
                ["ipconfig"],
                text=True,
                encoding="oem",
                errors="ignore",
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=3,
            )
            sections = re.split(r"(?=^[^\s].*:\s*$)", ipcfg, flags=re.MULTILINE)
            for sec in sections:
                lines = sec.strip().splitlines()
                if not lines or "radmin" not in lines[0].lower():
                    continue
                m = re.search(
                    r"IPv4[^:]*:\s*(26\.\d{1,3}\.\d{1,3}\.\d{1,3})\b",
                    sec,
                    flags=re.IGNORECASE,
                )
                if m:
                    cand = m.group(1)
                    if all(0 <= int(o) <= 255 for o in cand.split(".")):
                        ip = cand
                        connected = True
                        running = True
                        break
        except Exception:
            pass

        return {
            "ok": True,
            "installed": installed,
            "running": running,
            "connected": connected,
            "ip": ip,
            "network": RADMIN_NETWORK,
        }

    def start_radmin(self) -> dict:
        exe = Path(self.config.get("radmin_path") or DEFAULT_CONFIG["radmin_path"])
        if not exe.exists():
            return {"ok": False, "error": f"RadminVPN не найден по пути: {exe}"}
        try:
            subprocess.Popen([str(exe)])
            return {"ok": True, "message": "RadminVPN запускается..."}
        except Exception as exc:
            return {"ok": False, "error": f"Не удалось запустить RadminVPN: {exc}"}

    def ensure_radmin_running(self) -> dict:
        """Мягко запускает RadminVPN один раз за сессию лаунчера, если он установлен, но не запущен."""
        status = self.get_radmin_status()
        if status.get("connected") or status.get("running"):
            return status
        if self._radmin_autostart_attempted or not status.get("installed"):
            return status
        self._radmin_autostart_attempted = True
        self.start_radmin()
        return {**status, "auto_started": True}

    def send_heartbeat(self) -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return {"ok": False, "auth_required": True}
        radmin = self.get_radmin_status()
        status = self._detect_presence_status()
        try:
            r = self._http_post(
                f"{self._market_base()}/presence/heartbeat",
                json_body={
                    "radmin_ip": radmin.get("ip") or "",
                    "status": status,
                    "host_port": 25565,
                },
                headers=self._market_headers(),
                timeout=(6, 10),
            )
            if r.status_code == 401:
                return {"ok": False, "auth_required": True}
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Ошибка heartbeat")}
            return {
                "ok": True,
                "status": data.get("status", status),
                "radmin": radmin,
                "pending_gifts_count": int(data.get("pending_gifts_count", 0)),
                "pending_friend_requests_count": int(data.get("pending_friend_requests_count", 0)),
                "latest_event_id": int(data.get("latest_event_id", 0)),
            }
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка heartbeat: {exc}", "radmin": radmin}

    def get_network_players(self) -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        radmin = self.get_radmin_status()
        try:
            r = self._http_get(
                f"{self._market_base()}/presence/players",
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Не удалось загрузить игроков")}
            return {
                "ok": True,
                "network": data.get("network") or RADMIN_NETWORK,
                "players": data.get("players") or [],
                "friends": data.get("friends") or [],
                "incoming_requests": data.get("incoming_requests") or [],
                "radmin": radmin,
            }
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сети: {exc}", "radmin": radmin}

    def add_network_friend(self, username: str) -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        target = (username or "").strip()
        if not target:
            return {"ok": False, "error": "Укажи ник игрока"}
        try:
            r = self._http_post(
                f"{self._market_base()}/friends/add",
                json_body={"friend_username": target},
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Не удалось добавить в друзья")}
            added = data.get("friend_username") or target
            status = data.get("status") or "pending"
            msg = data.get("message") or (
                f"{added} теперь у тебя в друзьях"
                if status in ("friend", "accepted")
                else f"Заявка в друзья отправлена игроку {added}"
            )
            return {"ok": True, "status": status, "friend_username": added, "message": msg}
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сети: {exc}"}

    def respond_friend_request(self, sender: str, action: str) -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        target = (sender or "").strip()
        act = (action or "").strip().lower()
        if not target or act not in ("accept", "decline"):
            return {"ok": False, "error": "Некорректные параметры заявки"}
        try:
            r = self._http_post(
                f"{self._market_base()}/friends/respond",
                json_body={"sender": target, "action": act},
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Ошибка обработки заявки")}
            msg = data.get("message") or (
                f"{target} добавлен в друзья" if act == "accept"
                else f"Заявка от {target} отклонена"
            )
            return {"ok": True, "action": act, "sender": target, "message": msg}
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сети: {exc}"}

    def remove_network_friend(self, username: str) -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        target = (username or "").strip()
        if not target:
            return {"ok": False, "error": "Укажи ник игрока"}
        try:
            r = self._http_post(
                f"{self._market_base()}/friends/remove",
                json_body={"friend_username": target},
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Не удалось удалить из друзей")}
            return {"ok": True, "friend_username": target, "message": f"{target} удалён из друзей"}
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сети: {exc}"}

    def get_player_profile(self, username: str = "") -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        target = (username or "").strip()
        params = {"username": target} if target else None
        try:
            r = self._http_get(
                f"{self._market_base()}/users/profile",
                params=params,
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Не удалось загрузить профиль")}
            return {"ok": True, "profile": data["profile"]}
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сети: {exc}"}

    def transfer_coins(self, recipient: str, amount: int) -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        target = (recipient or "").strip()
        try:
            amt = int(amount)
        except Exception:
            return {"ok": False, "error": "Укажи корректную сумму"}
        if not target:
            return {"ok": False, "error": "Укажи получателя"}
        if amt <= 0:
            return {"ok": False, "error": "Сумма должна быть больше 0"}
        try:
            r = self._http_post(
                f"{self._market_base()}/coins/transfer",
                json_body={"recipient": target, "amount": amt},
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Ошибка перевода")}
            rec = data.get("recipient") or target
            return {
                "ok": True,
                "recipient": rec,
                "amount": amt,
                "balance": data.get("balance"),
                "message": f"Переведено {amt} монет игроку {rec}",
            }
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сети: {exc}"}

    def gift_crate(self, recipient: str, crate_type: str, message: str = "") -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        target = (recipient or "").strip()
        ctype = (crate_type or "").strip()
        if not target or not ctype:
            return {"ok": False, "error": "Укажи получателя и тип сундука"}
        try:
            r = self._http_post(
                f"{self._market_base()}/crates/gift",
                json_body={
                    "recipient": target,
                    "crate_type": ctype,
                    "message": (message or "").strip()[:120],
                },
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Не удалось отправить подарок")}
            rec = data.get("recipient") or target
            crate_label = "Эндер-сундук" if ctype == "ender" else "Обычный сундук"
            return {
                "ok": True,
                "recipient": rec,
                "crate_type": ctype,
                "balance": data.get("balance"),
                "message": f"{crate_label} подарен игроку {rec}!",
            }
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сети: {exc}"}

    def get_crate_gifts(self) -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        try:
            r = self._http_get(
                f"{self._market_base()}/crates/gifts",
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Не удалось загрузить подарки")}
            return {"ok": True, "gifts": data.get("gifts") or []}
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сети: {exc}"}

    def open_crate_gift(self, gift_id: int) -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        try:
            r = self._http_post(
                f"{self._market_base()}/crates/gifts/{int(gift_id)}/open",
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Не удалось открыть подарок")}
            return {
                "ok": True,
                "gift_id": data.get("gift_id"),
                "sender": data.get("sender"),
                "crate_type": data.get("crate_type"),
                "message": data.get("message") or "",
                "drops": data.get("drops") or [],
            }
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сети: {exc}"}

    def get_leaderboard(self) -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        try:
            r = self._http_get(
                f"{self._market_base()}/leaderboard",
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Не удалось загрузить рейтинг")}
            return {"ok": True, "leaderboard": data.get("leaderboard") or []}
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сети: {exc}"}

    def get_social_events(self) -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        try:
            r = self._http_get(
                f"{self._market_base()}/events",
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Не удалось загрузить события")}
            return {"ok": True, "events": data.get("events") or []}
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сети: {exc}"}

    # Совместимость со старым списком друзей (до обновления UI)
    def add_friend(self, name: str, ip: str) -> dict:
        name = (name or "").strip()
        host, port, err = self._parse_join_target(ip)
        if not name:
            return {"ok": False, "error": "Укажи имя друга"}
        if err:
            return {"ok": False, "error": err}
        saved_ip = host if port == 25565 else f"{host}:{port}"
        friends = list(self.config.get("friends") or [])
        friends.append({"name": name, "ip": saved_ip})
        self.config["friends"] = friends
        persist_config(self.config)
        return {"ok": True, "friends": friends, "message": f"Друг {name} добавлен"}

    def remove_friend(self, index: int) -> dict:
        friends = list(self.config.get("friends") or [])
        if index < 0 or index >= len(friends):
            return {"ok": False, "error": "Запись не найдена"}
        removed = friends.pop(index)
        self.config["friends"] = friends
        persist_config(self.config)
        return {"ok": True, "friends": friends, "message": f"Удалён {removed['name']}"}

    # --- Чтение мира и инвентаря ---
    def list_worlds(self) -> dict:
        game_dir_str = (self.config.get("game_dir") or "").strip()
        if not game_dir_str:
            return {"ok": False, "error": "Сначала выбери папку с игрой"}
        self.ensure_skyblock_world()
        try:
            worlds = world_editor.list_worlds(Path(game_dir_str))
            return {"ok": True, "worlds": worlds}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def get_world_inventory(self, world_folder: str, player_uid: str) -> dict:
        try:
            items = world_editor.get_inventory(
                Path(self.config["game_dir"]), world_folder, player_uid
            )
            return {"ok": True, "items": items}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # --- Облачный рынок и кейсы ---
    def market_status(self) -> dict:
        username = (self.config.get("username") or "Player").strip()
        base = self._market_base()
        headers = self._market_headers()

        try:
            u_resp = self._http_get(f"{base}/users/me", headers=headers)
            if u_resp.status_code == 401:
                return self._auth_err()
            u_res = u_resp.json()
            l_res = self._http_get(f"{base}/listings", headers=headers).json()
            d_resp = self._http_get(f"{base}/deliveries", headers=headers)
            if d_resp.status_code == 401:
                return self._auth_err()
            d_res = d_resp.json()

            if not u_res.get("ok"):
                return {"ok": False, "error": u_res.get("error", "Ошибка профиля рынка")}

            return {
                "ok": True,
                "username": username,
                "balance": u_res.get("balance", 0),
                "crates": l_res.get("crates"),
                "crate_chances": l_res.get("crate_chances"),
                "listings": [
                    {
                        **x,
                        "item_name": world_editor.item_label(x["item_id"], x.get("damage", 0)),
                        "nbt_summary": world_editor.format_nbt_summary(x.get("nbt_json")),
                    }
                    for x in l_res.get("listings", [])
                ],
                "deliveries": [
                    {
                        **x,
                        "item_name": world_editor.item_label(x["item_id"], x.get("damage", 0)),
                        "nbt_summary": world_editor.format_nbt_summary(x.get("nbt_json")),
                    }
                    for x in d_res.get("deliveries", [])
                ],
            }
        except Exception as exc:
            return {"ok": False, "error": f"Нет связи с рынком: {exc}"}

    def market_sell_item(
        self,
        world_folder: str,
        player_uid: str,
        item_id: int,
        count: int,
        price: int,
        damage: int = 0,
        nbt_json: str = "",
    ) -> dict:
        if not self._delivery_lock.acquire(blocking=False):
            return {"ok": False, "error": "Подожди завершения предыдущей операции с миром"}
        try:
            if not (self.config.get("auth_token") or "").strip():
                return self._auth_err()
            if self._is_game_running():
                return {"ok": False, "error": "Закрой Minecraft перед выставлением предмета на рынок"}

            username = (self.config.get("username") or "Player").strip()
            game_dir = Path(self.config["game_dir"])
            nbt_str = nbt_json or ""

            try:
                world_editor.remove_item(
                    game_dir,
                    BACKUPS_DIR,
                    world_folder,
                    player_uid,
                    int(item_id),
                    int(count),
                    int(damage),
                    nbt_json=nbt_str,
                )
            except Exception as exc:
                return {"ok": False, "error": str(exc)}

            request_id = str(uuid.uuid4())
            state, data, err = self._post_idempotent(
                f"{self._market_base()}/listings/create",
                {
                    "seller": username,
                    "item_id": int(item_id),
                    "damage": int(damage),
                    "count": int(count),
                    "price": int(price),
                    "nbt_json": nbt_str or None,
                },
                request_id,
            )

            if state == "reject":
                try:
                    world_editor.add_item(
                        game_dir,
                        BACKUPS_DIR,
                        world_folder,
                        player_uid,
                        int(item_id),
                        int(count),
                        int(damage),
                        nbt_json=nbt_str,
                    )
                except Exception:
                    pass
                if data and data.get("auth_required"):
                    return self._auth_err()
                return {"ok": False, "error": f"Не удалось выставить лот: {err}"}

            if state == "unknown":
                self._save_pending_op(
                    {
                        "type": "listings_create",
                        "request_id": request_id,
                        "item_id": int(item_id),
                        "damage": int(damage),
                        "count": int(count),
                        "price": int(price),
                    }
                )
                return {
                    "ok": False,
                    "error": (
                        "Связь прервалась после отправки лота. Предмет не возвращён "
                        "во избежание дюпа — проверь лоты на рынке через пару секунд."
                    ),
                }

            return {"ok": True, "message": f"Лот выставлен за {price}"}
        finally:
            self._delivery_lock.release()

    def market_buy_listing(self, listing_id: int) -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        username = (self.config.get("username") or "Player").strip()
        try:
            r = self._http_post(
                f"{self._market_base()}/listings/{int(listing_id)}/buy",
                json_body={"buyer": username},
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Не удалось купить лот")}
            return {
                "ok": True,
                "balance": data.get("balance"),
                "message": "Куплено! Предмет ждёт в «Доставке» на вкладке «Игра»",
            }
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка покупки: {exc}"}

    def market_claim_delivery(
        self,
        delivery_id: int,
        world_folder: str,
        player_uid: str,
        item_id: int,
        count: int,
        damage: int = 0,
        nbt_json: str = "",
    ) -> dict:
        if not self._delivery_lock.acquire(blocking=False):
            return {"ok": False, "error": "Доставка уже выполняется, подожди пару секунд"}
        try:
            if not (self.config.get("auth_token") or "").strip():
                return self._auth_err()
            if self._is_game_running():
                return {
                    "ok": False,
                    "error": "Закрой Minecraft перед выдачей предметов, иначе игра перезапишет сохранение",
                }

            username = (self.config.get("username") or "Player").strip()
            game_dir = Path(self.config["game_dir"])

            has_space, space_err = self._has_inventory_space(game_dir, world_folder, player_uid)
            if not has_space:
                return {"ok": False, "error": space_err}

            r = self._http_post(
                f"{self._market_base()}/deliveries/{int(delivery_id)}/claim",
                json_body={"username": username},
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Ошибка подтверждения доставки")}

            world_editor.add_item(
                game_dir,
                BACKUPS_DIR,
                world_folder,
                player_uid,
                int(item_id),
                int(count),
                int(damage),
                nbt_json=nbt_json or "",
            )
            self._record_granted_item(int(item_id), int(count))
            return {"ok": True, "message": "Предмет доставлен на остров"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        finally:
            self._delivery_lock.release()

    def market_claim_all_deliveries(self, world_folder: str, player_uid: str) -> dict:
        if not self._delivery_lock.acquire(blocking=False):
            return {"ok": False, "error": "Доставка уже выполняется, подожди пару секунд"}
        try:
            if not (self.config.get("auth_token") or "").strip():
                return self._auth_err()
            if self._is_game_running():
                return {
                    "ok": False,
                    "error": "Закрой Minecraft перед выдачей предметов, иначе игра перезапишет сохранение",
                }

            username = (self.config.get("username") or "Player").strip()
            game_dir = Path(self.config["game_dir"])
            d_resp = self._http_get(
                f"{self._market_base()}/deliveries",
                params={"username": username},
                headers=self._market_headers(),
            )
            if d_resp.status_code == 401:
                return self._auth_err()
            d_res = d_resp.json()
            deliveries = d_res.get("deliveries", [])
            if not deliveries:
                return {"ok": True, "claimed": 0, "remaining": 0, "message": "Доставок нет"}

            claimed = 0
            for d in deliveries:
                has_space, space_err = self._has_inventory_space(game_dir, world_folder, player_uid)
                if not has_space:
                    remaining = len(deliveries) - claimed
                    return {
                        "ok": False,
                        "claimed": claimed,
                        "remaining": remaining,
                        "error": f"Выдано {claimed}, осталось {remaining}: {space_err}",
                    }

                claim_resp = self._http_post(
                    f"{self._market_base()}/deliveries/{int(d['id'])}/claim",
                    json_body={"username": username},
                    headers=self._market_headers(),
                )
                if claim_resp.status_code == 401:
                    return self._auth_err()
                claim_data = claim_resp.json()
                if not claim_data.get("ok"):
                    remaining = len(deliveries) - claimed
                    return {
                        "ok": False,
                        "claimed": claimed,
                        "remaining": remaining,
                        "error": (
                            f"Выдано {claimed}, осталось {remaining}: "
                            f"{claim_data.get('error', 'Ошибка подтверждения доставки')}"
                        ),
                    }

                try:
                    world_editor.add_item(
                        game_dir,
                        BACKUPS_DIR,
                        world_folder,
                        player_uid,
                        int(d["item_id"]),
                        int(d["count"]),
                        int(d["damage"]),
                        nbt_json=d.get("nbt_json") or "",
                    )
                    self._record_granted_item(int(d["item_id"]), int(d["count"]))
                except Exception as inv_err:
                    remaining = len(deliveries) - claimed
                    return {
                        "ok": False,
                        "claimed": claimed,
                        "remaining": remaining,
                        "error": f"Выдано {claimed}, осталось {remaining}: {inv_err}",
                    }

                claimed += 1

            return {
                "ok": True,
                "claimed": claimed,
                "remaining": 0,
                "message": f"Все предметы ({claimed}) доставлены на остров",
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        finally:
            self._delivery_lock.release()

    def market_open_crate(self, crate_type: str) -> dict:
        if not (self.config.get("auth_token") or "").strip():
            return self._auth_err()
        username = (self.config.get("username") or "Player").strip()
        try:
            r = self._http_post(
                f"{self._market_base()}/crates/open",
                json_body={"username": username, "crate_type": crate_type},
                headers=self._market_headers(),
            )
            if r.status_code == 401:
                return self._auth_err()
            data = r.json()
            if not data.get("ok"):
                return {"ok": False, "error": data.get("error", "Не удалось открыть сундук")}
            return {
                "ok": True,
                "balance": data["balance"],
                "crate_type": data["crate_type"],
                "drops": data["drops"],
            }
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сервера: {exc}"}

    def check_update(self) -> dict:
        return updater.check_update()

    def apply_update(self) -> dict:
        if self._is_game_running():
            return {"ok": False, "error": "Закрой Minecraft перед обновлением лаунчера"}
        res = updater.apply_update()
        if res.get("ok"):
            updater.schedule_restart(self._window, delay=0.6)
        return res


def main():
    api = LauncherAPI()
    window = webview.create_window(
        "Skyblock Launcher (TU19)",
        url=str(UI_DIR / "index.html"),
        js_api=api,
        width=1120,
        height=740,
        min_size=(920, 620),
    )
    api.set_window(window)
    webview.start()


if __name__ == "__main__":
    main()
