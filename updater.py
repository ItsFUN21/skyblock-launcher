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


def _normalize_changelog(raw: Any) -> str:
    if isinstance(raw, list):
        lines = []
        for item in raw:
            text = str(item or "").strip()
            if not text:
                continue
            lines.append(text if text.startswith(("•", "-", "*")) else f"• {text}")
        return "\n".join(lines)
    return str(raw or "").strip()


def _parse_json_bytes(content: bytes) -> Any:
    """Безопасно парсит JSON, даже если файл сохранён с меткой UTF-8 BOM."""
    return json.loads(content.decode("utf-8-sig"))


def get_local_version_info() -> dict[str, str]:
    path = APP_DIR / "version.json"
    if not path.exists():
        return {"version": "1.0.0", "changelog": ""}
    try:
        data = _parse_json_bytes(path.read_bytes())
        return {
            "version": str(data.get("version", "1.0.0")).strip(),
            "changelog": _normalize_changelog(data.get("changelog", "")),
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
    local_changelog = local["changelog"]

    if not _is_repo_configured():
        return {
            "ok": True,
            "configured": False,
            "update_available": False,
            "local_version": local_ver,
            "local_changelog": local_changelog,
            "remote_version": local_ver,
            "changelog": local_changelog,
        }

    repo = GITHUB_REPO.strip()
    branch = GITHUB_BRANCH.strip() or "main"
    remote_data = None
    last_err = ""

    # 1. Через GitHub Contents API (без задержки кэша raw)
    api_url = f"https://api.github.com/repos/{repo}/contents/version.json?ref={branch}"
    try:
        r = requests.get(api_url, headers=_github_headers(raw_content=True), timeout=7)
        if r.status_code == 200:
            remote_data = _parse_json_bytes(r.content)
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
                remote_data = _parse_json_bytes(r.content)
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
            "local_changelog": local_changelog,
            "error": f"Не удалось проверить обновления: {last_err}",
        }

    remote_ver = str(remote_data.get("version", local_ver)).strip()
    changelog = _normalize_changelog(remote_data.get("changelog", ""))
    has_update = _parse_version(remote_ver) > _parse_version(local_ver)

    return {
        "ok": True,
        "configured": True,
        "update_available": has_update,
        "local_version": local_ver,
        "local_changelog": local_changelog,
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
            "changelog": new_info["changelog"],
            "files_updated": count,
            "message": f"Обновлено до v{new_info['version']}! Перезапуск...",
        }
    except Exception as exc:
        return {"ok": False, "error": f"Ошибка обновления: {exc}"}


def _build_restart_command() -> tuple[list[str], str, int]:
    """Подбирает команду перезапуска для портативной сборки и режима разработки."""
    main_script = APP_DIR / "main.py"
    launcher_exe = APP_DIR.parent / "SkyblockLauncher.exe"
    is_portable = APP_DIR.name.lower() == "app"

    if is_portable and launcher_exe.exists():
        # В портативной сборке перезапускаем через SkyblockLauncher.exe:
        # он выставляет -s, PYTHONUTF8=1, PYTHONNOUSERSITE=1, снимает Zone.Identifier и пишет crash.log
        return [str(launcher_exe)], str(launcher_exe.parent), 0

    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    if is_portable:
        runtime_py = APP_DIR.parent / "runtime" / "python.exe"
        if runtime_py.exists():
            return [str(runtime_py), "-s", str(main_script)], str(APP_DIR), no_window

    return [sys.executable, str(main_script)], str(APP_DIR), no_window


def _build_helper_code() -> str:
    # sys.argv: ['-c', cwd, flags, log_path, cmd_0, cmd_1, ...]
    return (
        "import os, subprocess, sys, time, traceback\n"
        "time.sleep(1.1)\n"
        "cwd = sys.argv[1]\n"
        "flags = int(sys.argv[2])\n"
        "log_path = sys.argv[3]\n"
        "cmd = sys.argv[4:]\n"
        "env = os.environ.copy()\n"
        "env.setdefault('PYTHONUTF8', '1')\n"
        "if '-s' in cmd:\n"
        "    env['PYTHONNOUSERSITE'] = '1'\n"
        "try:\n"
        "    subprocess.Popen(\n"
        "        cmd,\n"
        "        cwd=cwd,\n"
        "        env=env,\n"
        "        stdin=subprocess.DEVNULL,\n"
        "        stdout=subprocess.DEVNULL,\n"
        "        stderr=subprocess.DEVNULL,\n"
        "        close_fds=True,\n"
        "        creationflags=flags,\n"
        "    )\n"
        "except Exception:\n"
        "    try:\n"
        "        with open(log_path, 'w', encoding='utf-8') as f:\n"
        "            f.write(traceback.format_exc())\n"
        "    except Exception:\n"
        "        pass\n"
    )


def schedule_restart(window=None, delay: float = 0.8) -> None:
    """Перезапускает лаунчер после небольшой паузы, чтобы UI успел получить ответ."""

    def _do_restart() -> None:
        restart_cmd, restart_cwd, child_flags = _build_restart_command()
        restart_log = get_data_dir() / "restart.log"
        helper_code = _build_helper_code()

        helper_flags = 0
        if sys.platform == "win32":
            # Не смешиваем CREATE_NO_WINDOW и DETACHED_PROCESS — в Windows они конфликтуют
            helper_flags = (
                getattr(subprocess, "CREATE_NO_WINDOW", 0)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            )

        helper_cmd = [
            sys.executable,
            *(["-s"] if APP_DIR.name.lower() == "app" else []),
            "-c",
            helper_code,
            restart_cwd,
            str(child_flags),
            str(restart_log),
            *restart_cmd,
        ]

        try:
            subprocess.Popen(
                helper_cmd,
                cwd=restart_cwd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=helper_flags,
                close_fds=True,
            )
        except Exception as exc:
            try:
                restart_log.write_text(
                    f"Не удалось запустить helper перезапуска: {exc}\n",
                    encoding="utf-8",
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
