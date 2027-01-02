# Скрипт сборки портативного пакета SkyblockLauncher для отправки друзьям.
# Запускай из папки skyblock_launcher:
#   powershell -ExecutionPolicy Bypass -File .\build_portable.ps1

param(
    [string]$PythonVersion = "3.11.9",
    [string]$OutDir = "dist\SkyblockLauncher"
)

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Root = (Get-Location).Path
$Target = Join-Path $Root $OutDir
$RuntimeDir = Join-Path $Target "runtime"
$AppDir = Join-Path $Target "app"
$UserDataDir = Join-Path $Target "userdata"

Write-Host "=== Сборка портативного SkyblockLauncher ===" -ForegroundColor Cyan
Write-Host "Выходная папка: $Target"

if (Test-Path $Target) {
    Remove-Item -Recurse -Force $Target
}
New-Item -ItemType Directory -Path $RuntimeDir, $AppDir, $UserDataDir | Out-Null

# 1. Скачиваем портативный Python (Embeddable Package)
$PyZipUrl = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip"
$PyZip = Join-Path $env:TEMP "python-$PythonVersion-embed-amd64.zip"
if (-not (Test-Path $PyZip)) {
    Write-Host "Скачиваем Python $PythonVersion Embeddable..." -ForegroundColor Yellow
    Invoke-WebRequest -Uri $PyZipUrl -OutFile $PyZip
}

Write-Host "Распаковываем runtime..." -ForegroundColor Yellow
Expand-Archive -Path $PyZip -DestinationPath $RuntimeDir -Force

# Включаем import site и добавляем пути к site-packages и app в python311._pth
$PthFile = Get-ChildItem -Path $RuntimeDir -Filter "python*._pth" | Select-Object -First 1
if (-not $PthFile) {
    throw "Не найден файл python*._pth в $RuntimeDir"
}
$PthText = Get-Content $PthFile.FullName -Raw
$PthText = $PthText -replace "#import site", "import site"
if ($PthText -notmatch "Lib\\site-packages") {
    $PthText = $PthText.TrimEnd() + "`r`nLib\site-packages`r`n"
}
if ($PthText -notmatch "\.\.\\app") {
    $PthText = $PthText.TrimEnd() + "`r`n..\app`r`n"
}
Set-Content -Path $PthFile.FullName -Value $PthText -Encoding ASCII

# Разрешаем .NET загружать DLL из скачанных архивов (защита от ошибки Python.Runtime.dll)
$DotNetConfig = @'
<?xml version="1.0" encoding="utf-8" ?>
<configuration>
  <runtime>
    <loadFromRemoteSources enabled="true" />
  </runtime>
</configuration>
'@
Set-Content -Path (Join-Path $RuntimeDir "python.exe.config") -Value $DotNetConfig -Encoding UTF8
Set-Content -Path (Join-Path $RuntimeDir "pythonw.exe.config") -Value $DotNetConfig -Encoding UTF8

# 2. Устанавливаем pip и ВСЕ зависимости прямо в runtime (изолированно с -s)
$GetPip = Join-Path $env:TEMP "get-pip.py"
if (-not (Test-Path $GetPip)) {
    Write-Host "Скачиваем get-pip.py..." -ForegroundColor Yellow
    Invoke-WebRequest -Uri "https://bootstrap.pypa.io/get-pip.py" -OutFile $GetPip
}

$PyExe = Join-Path $RuntimeDir "python.exe"
Write-Host "Устанавливаем pip..." -ForegroundColor Yellow
& $PyExe -s $GetPip --no-warn-script-location | Out-Null

$ReqFile = Join-Path $Root "requirements.txt"
if (Test-Path $ReqFile) {
    Write-Host "Устанавливаем зависимости из requirements.txt..." -ForegroundColor Yellow
    & $PyExe -s -m pip install --no-warn-script-location --upgrade -r $ReqFile
} else {
    Write-Host "Устанавливаем базовые зависимости..." -ForegroundColor Yellow
    & $PyExe -s -m pip install --no-warn-script-location --upgrade pywebview requests pillow nbtlib certifi
}

# 3. Копируем только нужные файлы лаунчера в app/ (без личного конфига, скинов и бэкапов)
Write-Host "Копируем файлы лаунчера..." -ForegroundColor Yellow
$CopyFiles = @("main.py", "world_editor.py", "radmin_helper.py", "updater.py", "version.json", "requirements.txt")
foreach ($f in $CopyFiles) {
    $src = Join-Path $Root $f
    if (Test-Path $src) {
        Copy-Item $src -Destination $AppDir -Force
    } else {
        Write-Warning "Файл не найден (пропущен): $f"
    }
}

foreach ($d in @("ui", "template", "bridge")) {
    $srcDir = Join-Path $Root $d
    if (Test-Path $srcDir) {
        Copy-Item $srcDir -Destination $AppDir -Recurse -Force
    }
}

# 4. Собираем SkyblockLauncher.exe с авторазблокировкой DLL (Zone.Identifier), изоляцией (-s) и crash.log
$CscPath = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$LauncherExe = Join-Path $Target "SkyblockLauncher.exe"
if (Test-Path $CscPath) {
    Write-Host "Собираем SkyblockLauncher.exe..." -ForegroundColor Yellow
    $CsFile = Join-Path $env:TEMP "SkyblockStarter.cs"
    @'
using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

class Program {
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    static extern bool DeleteFile(string lpFileName);

    static void UnblockTree(string dir) {
        if (!Directory.Exists(dir)) return;
        try {
            foreach (string file in Directory.EnumerateFiles(dir, "*", SearchOption.AllDirectories)) {
                string ext = Path.GetExtension(file);
                if (string.Equals(ext, ".dll", StringComparison.OrdinalIgnoreCase) ||
                    string.Equals(ext, ".pyd", StringComparison.OrdinalIgnoreCase) ||
                    string.Equals(ext, ".exe", StringComparison.OrdinalIgnoreCase)) {
                    try {
                        DeleteFile(file + ":Zone.Identifier");
                    } catch {}
                }
            }
        } catch {}
    }

    [STAThread]
    static void Main() {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string runtimeDir = Path.Combine(root, "runtime");
        string appDir = Path.Combine(root, "app");
        string py = Path.Combine(runtimeDir, "python.exe");
        string script = Path.Combine(appDir, "main.py");
        string userData = Path.Combine(root, "userdata");

        if (!File.Exists(py) || !File.Exists(script)) {
            MessageBox.Show(
                "Не найдены runtime\\python.exe или app\\main.py",
                "Skyblock Launcher",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error
            );
            return;
        }

        // Снимаем метку Mark of the Web (Zone.Identifier) со всех DLL/PYD/EXE
        UnblockTree(runtimeDir);
        UnblockTree(appDir);

        ProcessStartInfo psi = new ProcessStartInfo {
            FileName = py,
            Arguments = "-s \"" + script + "\"",
            WorkingDirectory = appDir,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardError = true,
            StandardErrorEncoding = Encoding.UTF8
        };
        psi.EnvironmentVariables["PYTHONUTF8"] = "1";
        psi.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";

        StringBuilder errBuf = new StringBuilder();
        try {
            using (Process proc = new Process()) {
                proc.StartInfo = psi;
                proc.ErrorDataReceived += (s, e) => {
                    if (e.Data != null) errBuf.AppendLine(e.Data);
                };
                proc.Start();
                proc.BeginErrorReadLine();
                proc.WaitForExit();
                Thread.Sleep(100);
                try { proc.CancelErrorRead(); } catch {}

                if (proc.ExitCode != 0) {
                    string stderr = errBuf.ToString().Trim();
                    Directory.CreateDirectory(userData);
                    string logPath = Path.Combine(userData, "crash.log");
                    File.WriteAllText(logPath, stderr, Encoding.UTF8);

                    string msg = string.IsNullOrWhiteSpace(stderr)
                        ? "Лаунчер завершился с кодом " + proc.ExitCode
                        : stderr;
                    if (msg.Length > 1200) msg = msg.Substring(msg.Length - 1200);

                    MessageBox.Show(
                        "Ошибка запуска лаунчера (лог сохранён в userdata\\crash.log):\n\n" + msg,
                        "Skyblock Launcher",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Error
                    );
                }
            }
        } catch (Exception ex) {
            MessageBox.Show(
                "Не удалось запустить процесс:\n" + ex.Message,
                "Skyblock Launcher",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error
            );
        }
    }
}
'@ | Set-Content -Path $CsFile -Encoding UTF8

    & $CscPath /nologo /target:winexe /r:System.Windows.Forms.dll /out:$LauncherExe $CsFile
    Remove-Item $CsFile -Force -ErrorAction SilentlyContinue
} else {
    Write-Warning "csc.exe не найден — создаём VBS-запускатор."
    @'
Set fso = CreateObject("Scripting.FileSystemObject")
root = fso.GetParentFolderName(WScript.ScriptFullName)
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = root & "\app"
sh.Run """" & root & "\runtime\pythonw.exe"" -s """ & root & "\app\main.py""", 0, False
'@ | Set-Content -Path (Join-Path $Target "SkyblockLauncher.vbs") -Encoding ASCII
}

# 5. Изолированный тест всех импортов (как на чистом ПК друга)
Write-Host "Проверяем все импорты в изолированном runtime (-s)..." -ForegroundColor Yellow
$CheckScript = @'
import ast, importlib, sys
from pathlib import Path

app_dir = Path(sys.argv[1])
py_files = [p for p in app_dir.rglob("*.py") if "__pycache__" not in p.parts]
local_mods = {p.stem for p in py_files}
imports = set()

for p in py_files:
    tree = ast.parse(p.read_text(encoding="utf-8-sig"), filename=str(p))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            imports.add(node.module.split(".")[0])

extra_checks = [
    "webview", "clr", "clr_loader", "bottle", "proxy_tools",
    "requests", "urllib3", "certifi", "PIL", "nbtlib", "numpy",
]
to_check = sorted((imports - local_mods) | set(extra_checks))

missing = []
for mod in to_check:
    try:
        importlib.import_module(mod)
    except Exception as e:
        missing.append((mod, f"{type(e).__name__}: {e}"))

if missing:
    print("НАЙДЕНЫ ПРОБЛЕМНЫЕ МОДУЛИ:")
    for mod, err in missing:
        print(f"  - {mod}: {err}")
    sys.exit(1)

print(f"OK! Все {len(to_check)} модулей успешно импортируются в изолированном runtime.")
'@
$CheckFile = Join-Path $env:TEMP "skyblock_check_imports.py"
Set-Content -Path $CheckFile -Value $CheckScript -Encoding UTF8
& $PyExe -s $CheckFile $AppDir
$CheckExit = $LASTEXITCODE
Remove-Item $CheckFile -Force -ErrorAction SilentlyContinue
if ($CheckExit -ne 0) {
    throw "Сборка остановлена: в портативном runtime не хватает модулей (см. список выше). Добавь их в requirements.txt и перезапусти сборку."
}

Write-Host "`nГотово! Проверенный портативный лаунчер собран в: $Target" -ForegroundColor Green
Write-Host "Если хочешь включить игру прямо в архив — скопируй чистую папку игры в: $Target\game" -ForegroundColor Gray
