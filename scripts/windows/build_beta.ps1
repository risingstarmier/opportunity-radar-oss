param([string]$MakeNSIS = "makensis.exe", [switch]$QA)
$ErrorActionPreference = "Stop"
$root = Split-Path (Split-Path $PSScriptRoot)
Set-Location $root
function Assert-BetaBuild {
    if ($LASTEXITCODE -ne 0) { throw "Build failed ($LASTEXITCODE)" }
}
$revision = git rev-parse --short=12 HEAD
Assert-BetaBuild
$dirty = git status --porcelain --untracked-files=no
if ($dirty) { throw "Commit tracked changes first so the build ID is accurate." }
$python = "$root\.venv\Scripts\python.exe"
$target = "$root\src-tauri\target"
cargo build --manifest-path src-tauri/Cargo.toml --target-dir $target --target x86_64-pc-windows-msvc --release --locked
Assert-BetaBuild
& "$root\scripts\build_windows.ps1" -TauriHost "$target\x86_64-pc-windows-msvc\release\opportunity-radar.exe" -BuildId $revision
Assert-BetaBuild
& $python scripts/windows/rust_notices.py dist/OpportunityRadar/RUST-NOTICES.txt
Assert-BetaBuild
& $python scripts/windows/manifest.py
Assert-BetaBuild
$options = @('/INPUTCHARSET','UTF8','/DNATIVE')
if ($QA) { $options += '/DQA' }
& $MakeNSIS @options scripts/windows/setup.nsi
Assert-BetaBuild
$version = (Get-Content frontend/package.json -Raw | ConvertFrom-Json).version
$setup = if ($QA) { 'Setup-QA.exe' } else { "OpportunityRadar-$version-x64.exe" }
Get-FileHash -LiteralPath "dist/$setup" -Algorithm SHA256
