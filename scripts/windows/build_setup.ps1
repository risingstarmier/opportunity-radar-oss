# Use a clean Windows checkout with Python 3.12, Node and the build dependencies.
param([string]$Compiler = 'makensis.exe', [switch]$QA, [switch]$UseWslCompiler)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path (Split-Path $PSScriptRoot))
& ./scripts/build_windows.ps1
if ($LASTEXITCODE -ne 0) { throw 'Failed to build EXE' }
& ./.venv/Scripts/python.exe scripts/windows/manifest.py
if ($LASTEXITCODE -ne 0) { throw 'Invalid payload' }
$options = @()
if ($UseWslCompiler) {
    # Only the build host uses WSL. Run inside the current directory.
    if ($QA) { $options += '-DQA' }
    & wsl.exe -d Ubuntu-24.04 --exec makensis -V2 -INPUTCHARSET UTF8 @options scripts/windows/setup.nsi
} else {
    if ($QA) { $options += '/DQA' }
    & $Compiler /V2 /INPUTCHARSET UTF8 @options scripts/windows/setup.nsi
}
if ($LASTEXITCODE -ne 0) {throw "NSIS failed ($LASTEXITCODE)"}
if ($QA) {Get-FileHash dist/Setup-QA.exe} else {Get-FileHash dist/Setup.exe}
