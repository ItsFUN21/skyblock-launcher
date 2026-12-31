"""Автообновление лаунчера из GitHub и разделение app/userdata для портативной сборки."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from typing import Any

import requests

# --- НАСТРОЙКИ РЕПОЗИТОРИЯ ---
# Укажи свой репозиторий в формате "username/repo_name"
GITHUB_REPO = "ItsFUN21/skyblock-launcher"
GITHUB_BRANCH = "main"
# Оставь пустым для публичного репозитория.
# Для приватного укажи Fine-Grained Read-Only токен (Contents: Read-only).
GITHUB_TOKEN = ""

APP_DIR = Path(__file__).resolve().parent

# Файлы и папки, которые НИКОГДА не перезаписываются при обновлении
PROTECTED_NAMES = {
    "launcher_config.json",
    "skins",
    "backups",
    "userdata",
    "runtime",
    "game",
    "dist",
    ".git",
    ".github",
    ".idea",
    ".vscode",
    "__pycache__",
    ".venv",
    "venv",
}


def get_data_dir() -> Path:
    """
    В портативной сборке (SkyblockLauncher/app/ + SkyblockLauncher/userdata/)
    хранит конфиг, скины и бэкапы в ../userdata, чтобы они переживали любые обновления.
    В папке разработки (skyblock_launcher/) использует текущую папку.
    """
    sibling_userdata = APP_DIR.parent / "userdata"
    if APP_DIR.name.lower() == "app" or sibling_userdata.exists():
        sibling_userdata.mkdir(parents=True, exist_ok=True)
        return sibling_userdata
    return APP_DIR


def detect_bundled_game_dir() -> Path | None:
    """Ищет папку с игрой рядом с лаунчером (для готовой портативной сборки)."""
    candidates = [
        APP_DIR.parent / "game",
        APP_DIR / "game",
    ]
    for cand in candidates:
        if (cand / "Minecraft.Client.exe").exists():
            return cand
    return None


def _parse_version(ver: str) -> tuple[int, ...]:
    cleaned = (ver or "0.0.0").strip().lstrip("vV")
    parts = []
    for chunk in cleaned.split("."):
        num = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(num) if num else 0)
    return tuple(parts) if parts else (0, 0, 0)


def get_local_version_info() -> dict[str, str]:
    path = APP_DIR / "version.json"
    if not path.exists():
        return {"version": "1.0.0", "changelog": ""}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {
            "version": str(data.get("version", "1.0.0")).strip(),
            "changelog": str(data.get("changelog", "")).strip(),
        }
    except Exception:
        return {"version": "1.0.0", "changelog": ""}


def _is_repo_configured() -> bool:
    repo = (GITHUB_REPO or "").strip()
    return bool(repo and "/" in repo and "YOUR_GITHUB_USER" not in repo)


def _github_headers(raw_content: bool = False) -> dict[str, str]:
    headers = {
        "User-Agent": "SkyblockLauncher-Updater/1.0",
        "Cache-Control": "no-cache",
    }
    if raw_content:
        headers["Accept"] = "application/vnd.github.raw+json"
    if GITHUB_TOKEN.strip():
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN.strip()}"
    return headers


def check_update() -> dict[str, Any]:
    """Проверяет version.json на GitHub и сравнивает с локальной версией."""
    local = get_local_version_info()
    local_ver = local["version"]

    if not _is_repo_configured():
        return {
            "ok": True,
            "configured": False,
            "update_available": False,
            "local_version": local_ver,
            "remote_version": local_ver,
            "changelog": "",
        }

    repo = GITHUB_REPO.strip()
    branch = GITHUB_BRANCH.strip() or "main"
    remote_data = None
    last_err = ""

    # 1. Через GitHub Contents API (без 5-минутной задержки кэша raw)
    api_url = f"https://api.github.com/repos/{repo}/contents/version.json?ref={branch}"
    try:
        r = requests.get(api_url, headers=_github_headers(raw_content=True), timeout=7)
        if r.status_code == 200:
            remote_data = r.json()
        else:
            last_err = f"GitHub API HTTP {r.status_code}"
    except Exception as exc:
        last_err = str(exc)

    # 2. Фолбэк на raw.githubusercontent.com (если публичный репо и API упёрся в лимит)
    if remote_data is None and not GITHUB_TOKEN.strip():
        raw_url = (
            f"https://raw.githubusercontent.com/{repo}/{branch}/version.json"
            f"?t={int(time.time())}"
        )
        try:
            r = requests.get(raw_url, headers=_github_headers(), timeout=7)
            if r.status_code == 200:
                remote_data = r.json()
            else:
                last_err = f"GitHub Raw HTTP {r.status_code}"
        except Exception as exc:
            last_err = str(exc)

    if not isinstance(remote_data, dict):
        return {
            "ok": False,
            "configured": True,
            "update_available": False,
            "local_version": local_ver,
            "error": f"Не удалось проверить обновления: {last_err}",
        }

    remote_ver = str(remote_data.get("version", local_ver)).strip()
    changelog = str(remote_data.get("changelog", "")).strip()
    has_update = _parse_version(remote_ver) > _parse_version(local_ver)

    return {
        "ok": True,
        "configured": True,
        "update_available": has_update,
        "local_version": local_ver,
        "remote_version": remote_ver,
        "changelog": changelog,
    }


def _copy_tree_overwrite(src_root: Path, dst_root: Path) -> int:
    """Копирует файлы из распакованного архива в APP_DIR, пропуская защищённые пути."""
    updated_count = 0
    for item in src_root.iterdir():
        if item.name in PROTECTED_NAMES:
            continue
        target = dst_root / item.name
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            for root, dirs, files in os.walk(item):
                # Пропускаем защищённые подпапки вроде __pycache__
                dirs[:] = [d for d in dirs if d not in PROTECTED_NAMES]
                rel_dir = Path(root).relative_to(item)
                out_dir = target / rel_dir
                out_dir.mkdir(parents=True, exist_ok=True)
                for fname in files:
                    if fname in PROTECTED_NAMES:
                        continue
                    shutil.copy2(Path(root) / fname, out_dir / fname)
                    updated_count += 1
        else:
            shutil.copy2(item, target)
            updated_count += 1
    return updated_count


def apply_update() -> dict[str, Any]:
    """Скачивает свежий архив ветки с GitHub и обновляет файлы в APP_DIR."""
    if not _is_repo_configured():
        return {"ok": False, "error": "Не указан GITHUB_REPO в updater.py"}

    repo = GITHUB_REPO.strip()
    branch = GITHUB_BRANCH.strip() or "main"

    if GITHUB_TOKEN.strip():
        zip_url = f"https://api.github.com/repos/{repo}/zipball/{branch}"
    else:
        zip_url = f"https://github.com/{repo}/archive/refs/heads/{branch}.zip"

    try:
        resp = requests.get(zip_url, headers=_github_headers(), timeout=30, stream=True)
        if resp.status_code != 200:
            return {"ok": False, "error": f"GitHub вернул ошибку HTTP {resp.status_code}"}

        with tempfile.TemporaryDirectory(prefix="skyblock_upd_") as tmp:
            tmp_path = Path(tmp)
            zip_path = tmp_path / "update.zip"
            with open(zip_path, "wb") as f:
                for chunk in resp.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)

            extract_dir = tmp_path / "extracted"
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(extract_dir)

            subdirs = [p for p in extract_dir.iterdir() if p.is_dir()]
            if not subdirs:
                return {"ok": False, "error": "Некорректная структура архива обновления"}

            repo_root = subdirs[0]
            # Поддерживаем случай, если файлы лаунчера лежат в подпапке app/ внутри репо
            if not (repo_root / "main.py").exists() and (repo_root / "app" / "main.py").exists():
                repo_root = repo_root / "app"

            if not (repo_root / "main.py").exists():
                return {"ok": False, "error": "В архиве обновления не найден main.py"}

            count = _copy_tree_overwrite(repo_root, APP_DIR)

        new_info = get_local_version_info()
        return {
            "ok": True,
            "version": new_info["version"],
            "files_updated": count,
            "message": f"Обновлено до v{new_info['version']}! Перезапуск...",
        }
    except Exception as exc:
        return {"ok": False, "error": f"Ошибка обновления: {exc}"}


def schedule_restart(window=None, delay: float = 0.6) -> None:
    """Перезапускает лаунчер после небольшой паузы, чтобы UI успел получить ответ."""

    def _do_restart() -> None:
        main_script = APP_DIR / "main.py"
        # Запускаем мини-хелпер, который подождёт закрытия текущего WebView2 и откроет новый процесс
        helper_code = (
            "import subprocess, sys, time; "
            "time.sleep(0.9); "
            "subprocess.Popen(sys.argv[1:], cwd=sys.argv[2])"
        )
        creationflags = 0
        if sys.platform == "win32":
            creationflags = (
                getattr(subprocess, "CREATE_NO_WINDOW", 0)
                | getattr(subprocess, "DETACHED_PROCESS", 0)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            )
        try:
            subprocess.Popen(
                [sys.executable, "-c", helper_code, sys.executable, str(main_script), str(APP_DIR)],
                cwd=str(APP_DIR),
                creationflags=creationflags,
                close_fds=True,
            )
        except Exception:
            pass

        try:
            if window is not None:
                window.destroy()
        except Exception:
            pass
        os._exit(0)

    threading.Timer(delay, _do_restart).start()
