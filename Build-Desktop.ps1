# Builds the AIRA desktop app (one folder, AIRA.exe) with PyInstaller.
# Prerequisites: 64-bit Python installed. Model weights are downloaded in Settings.
# Output: dist\AIRA\AIRA.exe  (zip the whole dist\AIRA folder to share it)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    & py -3 -m venv (Join-Path $PSScriptRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the build Python environment.' }
}

& $python -m pip install --disable-pip-version-check --no-cache-dir -r requirements.txt 'pyinstaller>=6.10,<7'
if ($LASTEXITCODE -ne 0) { throw 'Could not install the desktop build dependencies.' }

$icon = Join-Path $PSScriptRoot 'docs\aira-white.ico'
$iconArgs = @()
if (Test-Path -LiteralPath $icon) { $iconArgs = @('--icon', $icon, '--add-data', "$icon;docs") }

& $python -m PyInstaller --noconfirm --clean --windowed --name AIRA `
    --contents-directory . `
    --add-data 'robogenius_dobot_magician_3d_digital_twin_studio.html;.' `
    --add-data 'aira_launch.html;.' `
    --add-data '.env.example;.' `
    --add-data 'Setup-ArtLine.ps1;.' `
    --add-data 'artline_runner.py;.' `
    --add-data 'docs\aira-app-icon.jpg;docs' `
    --add-data 'docs\aira-logo-mark.png;docs' `
    --add-data 'docs\aira-launch-logo.png;docs' `
    --collect-data HersheyFonts `
    --collect-data faster_whisper `
    --collect-binaries ai_edge_litert `
    --collect-submodules skimage `
    --hidden-import portrait_lineart.service `
    --hidden-import portrait_lineart.create `
    --hidden-import portrait_lineart.archive `
    --hidden-import portrait_lineart.cloud_ai `
    --hidden-import portrait_lineart.pipeline `
    --hidden-import portrait_lineart.vectorize `
    --hidden-import portrait_lineart.ai_sessions `
    @iconArgs `
    aira_desktop.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed.' }

# PyInstaller may bundle an older MSVC runtime than ctranslate2 (Whisper) needs; ship the system's
# current one (the Visual C++ runtime is redistributable)
foreach ($dll in 'msvcp140.dll', 'vcruntime140.dll', 'vcruntime140_1.dll') {
    $sys = Join-Path $env:WINDIR "System32\$dll"
    $out = Join-Path $PSScriptRoot "dist\AIRA\$dll"
    if ((Test-Path -LiteralPath $sys) -and (Test-Path -LiteralPath $out) -and
        ([version](Get-Item $sys).VersionInfo.ProductVersion -gt [version](Get-Item $out).VersionInfo.ProductVersion)) {
        Copy-Item -LiteralPath $sys -Destination $out -Force
    }
}

Write-Host ''
Write-Host 'Built: dist\AIRA\AIRA.exe'
Write-Host 'Open Settings to install local models or configure AI Coloring.'
