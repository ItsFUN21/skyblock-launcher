# Скрипт сборки портативного пакета SkyblockLauncher для отправки друзьям.
# Запускай из папки skyblock_launcher:  .\build_portable.ps1

param(
    [string]$PythonVersion = "3.11.9",
    [string]$OutDir = "dist\SkyblockLauncher"
)

$ErrorActionPreference = "Stop"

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

# 2. Устанавливаем pip и зависимости прямо в runtime
$GetPip = Join-Path $env:TEMP "get-pip.py"
if (-not (Test-Path $GetPip)) {
    Write-Host "Скачиваем get-pip.py..." -ForegroundColor Yellow
    Invoke-WebRequest -Uri "https://bootstrap.pypa.io/get-pip.py" -OutFile $GetPip
}

$PyExe = Join-Path $RuntimeDir "python.exe"
Write-Host "Устанавливаем pip..." -ForegroundColor Yellow
& $PyExe $GetPip --no-warn-script-location | Out-Null

Write-Host "Устанавливаем pywebview, requests, pillow и nbtlib..." -ForegroundColor Yellow
& $PyExe -m pip install --no-warn-script-location --upgrade pywebview requests pillow nbtlib

# 3. Копируем только нужные файлы лаунчера в app/ (без личного конфига, скинов и бэкапов)
Write-Host "Копируем файлы лаунчера..." -ForegroundColor Yellow
$CopyFiles = @("main.py", "world_editor.py", "radmin_helper.py", "updater.py", "version.json")
foreach ($f in $CopyFiles) {
    $src = Join-Path $Root $f
    if (Test-Path $src) {
        Copy-Item $src -Destination $AppDir -Force
    } else {
        Write-Warning "Файл не найден (пропущен): $f"
    }
}

foreach ($d in @("ui", "template")) {
    $srcDir = Join-Path $Root $d
    if (Test-Path $srcDir) {
        Copy-Item $srcDir -Destination $AppDir -Recurse -Force
    }
}

# 4. Собираем лёгкий запускатор SkyblockLauncher.exe (без окна консоли) через встроенный csc.exe
$CscPath = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$LauncherExe = Join-Path $Target "SkyblockLauncher.exe"
if (Test-Path $CscPath) {
    Write-Host "Собираем SkyblockLauncher.exe..." -ForegroundColor Yellow
    $CsFile = Join-Path $env:TEMP "SkyblockStarter.cs"
    @'
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

class Program {
    [STAThread]
    static void Main() {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string pyw = Path.Combine(root, "runtime", "pythonw.exe");
        string appDir = Path.Combine(root, "app");
        string script = Path.Combine(appDir, "main.py");
        if (!File.Exists(pyw) || !File.Exists(script)) {
            MessageBox.Show("Не найдены runtime\\pythonw.exe или app\\main.py", "Skyblock Launcher");
            return;
        }
        ProcessStartInfo psi = new ProcessStartInfo {
            FileName = pyw,
            Arguments = "\"" + script + "\"",
            WorkingDirectory = appDir,
            UseShellExecute = false,
            CreateNoWindow = true
        };
        Process.Start(psi);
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
sh.Run """" & root & "\runtime\pythonw.exe"" """ & root & "\app\main.py""", 0, False
'@ | Set-Content -Path (Join-Path $Target "SkyblockLauncher.vbs") -Encoding ASCII
}

Write-Host "`nГотово! Портативный лаунчер собран в: $Target" -ForegroundColor Green
Write-Host "Если хочешь включить игру прямо в архив — скопируй чистую папку игры в: $Target\game" -ForegroundColor Gray
