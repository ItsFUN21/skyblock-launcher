import re
import subprocess
from pathlib import Path

DEFAULT_RADMIN_PATHS = [
    Path(r"C:\Program Files (x86)\Radmin VPN\RvRvpnGui.exe"),
    Path(r"C:\Program Files\Radmin VPN\RvRvpnGui.exe"),
]


def find_radmin_exe(custom_path: str = "") -> Path | None:
    if custom_path:
        p = Path(custom_path)
        if p.exists():
            return p
    for p in DEFAULT_RADMIN_PATHS:
        if p.exists():
            return p
    return None


def get_radmin_ip() -> str:
    """Возвращает активный IPv4 из подсети 26.x.x.x (RadminVPN), если он есть."""
    try:
        out = subprocess.check_output(
            ["ipconfig"],
            text=True,
            encoding="cp866",
            errors="ignore",
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        matches = re.findall(r"\b(26\.\d{1,3}\.\d{1,3}\.\d{1,3})\b", out)
        return matches[0] if matches else ""
    except Exception:
        return ""


def is_radmin_running() -> bool:
    try:
        out = subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq RvRvpnGui.exe", "/NH"],
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return "RvRvpnGui.exe" in out
    except Exception:
        return False


def ensure_radmin_started(custom_path: str = "") -> dict:
    ip = get_radmin_ip()
    if ip:
        return {"installed": True, "running": True, "connected": True, "ip": ip}

    exe = find_radmin_exe(custom_path)
    if not exe:
        return {
            "installed": False,
            "running": False,
            "connected": False,
            "ip": "",
            "error": "RadminVPN не найден на ПК",
        }

    if not is_radmin_running():
        try:
            subprocess.Popen([str(exe)], cwd=str(exe.parent))
        except Exception as exc:
            return {
                "installed": True,
                "running": False,
                "connected": False,
                "ip": "",
                "error": f"Не удалось запустить RadminVPN: {exc}",
            }

    return {
        "installed": True,
        "running": True,
        "connected": False,
        "ip": "",
        "message": "RadminVPN запущен — ожидание подключения к сети...",
    }
