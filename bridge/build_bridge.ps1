$ErrorActionPreference = "Stop"
$GameDir = "C:\MinecraftLegacyRelease"

g++ -shared -O2 -static -static-libgcc -static-libstdc++ `
    bridge\bridge.cpp bridge\xinput9_1_0.def `
    -o bridge\XINPUT9_1_0.dll

Copy-Item bridge\XINPUT9_1_0.dll -Destination (Join-Path $GameDir "XINPUT9_1_0.dll") -Force
Write-Host "OK! Собрано и скопировано в $GameDir\XINPUT9_1_0.dll" -ForegroundColor Green
