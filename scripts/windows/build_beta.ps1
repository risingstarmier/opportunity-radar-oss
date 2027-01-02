param(
    [string]$MakeNSIS = "makensis.exe",
    [switch]$QA,
    [switch]$UseWsl,
    [switch]$SkipFrontend,
    [switch]$Offline,
    [string]$WslDistro = "Ubuntu-24.04"
)
$ErrorActionPreference = "Stop"
$root = Split-Path (Split-Path $PSScriptRoot)
Set-Location $root

function Assert-BetaBuild {
    if ($LASTEXITCODE -ne 0) { throw "Build failed ($LASTEXITCODE)" }
}

function Convert-ToWslPath([string]$WinPath) {
    $full = [System.IO.Path]::GetFullPath($WinPath)
    $drive = $full.Substring(0, 1).ToLowerInvariant()
    $rest = $full.Substring(2).Replace('\', '/')
    return "/mnt/$drive$rest"
}

function Invoke-WslBash([string]$Script) {
    $old = $env:WSL_UTF8
    $env:WSL_UTF8 = "1"
    try {
        $b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($Script))
        & wsl.exe -d $WslDistro -- bash -c "printf '%s' '$b64' | base64 -d | bash"
        Assert-BetaBuild
    } finally {
        $env:WSL_UTF8 = $old
    }
}

$safeRoot = $root.Replace('\', '/')
$revision = git -c "safe.directory=$safeRoot" rev-parse --short=12 HEAD
Assert-BetaBuild
$dirty = git -c "safe.directory=$safeRoot" status --porcelain --untracked-files=no
if ($dirty) { throw "Commit tracked changes first so the build ID is accurate." }

$packVenv = Join-Path $root "build\pack-venv"
$python = Join-Path $packVenv "Scripts\python.exe"
$version = (Get-Content frontend/package.json -Raw | ConvertFrom-Json).version
$setup = if ($QA) { 'Setup-QA.exe' } else { "OpportunityRadar-$version-x64.exe" }

Write-Host "Preparing clean runtime packaging venv ($packVenv)..."
$oldUvEnv = $env:UV_PROJECT_ENVIRONMENT
$env:UV_PROJECT_ENVIRONMENT = $packVenv
$useOffline = $Offline -or ($env:CI -ne 'true' -and (Test-Path (Join-Path $packVenv "pyvenv.cfg")))
$uvSyncArgs = @("sync", "--frozen", "--no-dev", "--link-mode=copy")
$uvPipArgs = @("pip", "install", "--python", $python, "--link-mode=copy", "pyinstaller==6.22.3", "pillow==13.0.0")
if ($useOffline) {
    $uvSyncArgs += "--offline"
    $uvPipArgs += "--offline"
}
try {
    & uv @uvSyncArgs
    Assert-BetaBuild
    & uv @uvPipArgs
    Assert-BetaBuild
} finally {
    if ($null -eq $oldUvEnv) { Remove-Item Env:UV_PROJECT_ENVIRONMENT -ErrorAction SilentlyContinue }
    else { $env:UV_PROJECT_ENVIRONMENT = $oldUvEnv }
}

$nativeCargo = Get-Command cargo -ErrorAction SilentlyContinue
$nativeNsis = Get-Command $MakeNSIS -ErrorAction SilentlyContinue
$useWslRust = $UseWsl -or ($null -eq $nativeCargo)
$useWslNsis = $UseWsl -or ($null -eq $nativeNsis)

$hostStage = Join-Path $root "build\tauri-host"
New-Item -ItemType Directory -Force $hostStage | Out-Null
$tauriHostExe = Join-Path $hostStage "opportunity-radar.exe"
$noticesFile = Join-Path $hostStage "RUST-NOTICES.txt"

if ($useWslRust) {
    Write-Host "Building Tauri host via WSL ($WslDistro, x86_64-pc-windows-gnu, locked)..."
    $wslRepo = Convert-ToWslPath $root
    $wslStage = Convert-ToWslPath $hostStage
    $rustScript = @"
set -euo pipefail
export PATH="`$HOME/.cargo/bin:/usr/local/bin:/usr/bin:/bin"
export CC=/usr/bin/gcc
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=/usr/bin/gcc
export CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER=/usr/bin/x86_64-w64-mingw32-gcc
WORK="`$HOME/.cache/or-tauri-beta-build"
mkdir -p "`$WORK/src-tauri"
rm -rf "`$WORK/src-tauri/src" "`$WORK/src-tauri/shell"
cp -a "$wslRepo/src-tauri/Cargo.toml" "$wslRepo/src-tauri/Cargo.lock" "$wslRepo/src-tauri/build.rs" "$wslRepo/src-tauri/tauri.conf.json" "$wslRepo/src-tauri/radar.ico" "$wslRepo/src-tauri/radar.png" "`$WORK/src-tauri/"
cp -a "$wslRepo/src-tauri/src" "$wslRepo/src-tauri/shell" "`$WORK/src-tauri/"
cargo build --manifest-path "`$WORK/src-tauri/Cargo.toml" --target-dir "`$WORK/target" --target x86_64-pc-windows-gnu --release --locked --offline
cp -f "`$WORK/target/x86_64-pc-windows-gnu/release/opportunity-radar.exe" "$wslStage/opportunity-radar.exe"
LOADER="`$(find "`$WORK/target/x86_64-pc-windows-gnu/release" "`$HOME/.cargo/registry/src" -path '*/x64/WebView2Loader.dll' -o -name 'WebView2Loader.dll' 2>/dev/null | grep -iE 'release/WebView2Loader\.dll|x64/WebView2Loader\.dll' | head -n 1)"
if [ -z "`$LOADER" ]; then echo "WebView2Loader.dll not found" >&2; exit 1; fi
cp -f "`$LOADER" "$wslStage/WebView2Loader.dll"
python3 "$wslRepo/scripts/windows/rust_notices.py" "$wslStage/RUST-NOTICES.txt" --lockfile "$wslRepo/src-tauri/Cargo.lock" --cargo-home "`$HOME/.cargo"
"@
    Invoke-WslBash $rustScript
} else {
    Write-Host "Building Tauri host natively (x86_64-pc-windows-msvc, locked)..."
    $target = "$root\src-tauri\target"
    cargo build --manifest-path src-tauri/Cargo.toml --target-dir $target --target x86_64-pc-windows-msvc --release --locked
    Assert-BetaBuild
    $relDir = "$target\x86_64-pc-windows-msvc\release"
    Copy-Item -Force "$relDir\opportunity-radar.exe" $tauriHostExe
    $loader = $null
    if (Test-Path "$relDir\WebView2Loader.dll") {
        $loader = "$relDir\WebView2Loader.dll"
    } else {
        $found = Get-ChildItem -Path $relDir -Filter "WebView2Loader.dll" -Recurse -ErrorAction SilentlyContinue | Where-Object { $_.FullName -match 'x64' -or $_.DirectoryName -eq $relDir } | Select-Object -First 1
        if (-not $found) {
            $cargoReg = Join-Path $env:USERPROFILE ".cargo\registry\src"
            if (Test-Path $cargoReg) {
                $found = Get-ChildItem -Path $cargoReg -Filter "WebView2Loader.dll" -Recurse -ErrorAction SilentlyContinue | Where-Object { $_.FullName -match 'x64' } | Select-Object -First 1
            }
        }
        if ($found) { $loader = $found.FullName }
    }
    if (-not $loader) { throw "WebView2Loader.dll not found in MSVC target or Cargo cache." }
    Copy-Item -Force $loader (Join-Path $hostStage "WebView2Loader.dll")
    & $python scripts/windows/rust_notices.py $noticesFile
    Assert-BetaBuild
}

$winArgs = @{ TauriHost = $tauriHostExe; BuildId = $revision; Python = $python }
if ($SkipFrontend) { $winArgs.SkipFrontend = $true }
& "$root\scripts\build_windows.ps1" @winArgs
Assert-BetaBuild

Copy-Item -Force $noticesFile "dist/OpportunityRadar/RUST-NOTICES.txt"
foreach ($required in @("OpportunityRadar.exe", "RadarService.exe", "WebView2Loader.dll", "build-id.txt", "LICENSE.txt", "THIRD-PARTY-NOTICES.txt", "RUST-NOTICES.txt")) {
    if (!(Test-Path (Join-Path "dist\OpportunityRadar" $required))) {
        throw "Missing required payload file: $required"
    }
}

& $python scripts/windows/manifest.py
Assert-BetaBuild

if ($useWslNsis) {
    Write-Host "Packaging NSIS installer via WSL ($WslDistro)..."
    $wslRepo = Convert-ToWslPath $root
    $qaFlag = if ($QA) { "-DQA" } else { "" }
    $nsisScript = @"
set -euo pipefail
STAGE="`$(mktemp -d /tmp/or-nsis-beta.XXXXXX)"
trap 'rm -rf "`$STAGE"' EXIT
mkdir -p "`$STAGE/build" "`$STAGE/dist" "`$STAGE/scripts/windows"
cp -a "$wslRepo/build/radar.ico" "$wslRepo/build/runtime-files.nsh" "`$STAGE/build/"
cp -a "$wslRepo/scripts/windows/setup.nsi" "`$STAGE/scripts/windows/"
cp -a "$wslRepo/dist/OpportunityRadar" "`$STAGE/dist/"
if command -v makensis >/dev/null 2>&1; then
  NSIS_BIN="makensis"
elif [ -x "`$HOME/.cache/or-nsis/usr/bin/makensis" ]; then
  NSIS_BIN="`$HOME/.cache/or-nsis/usr/bin/makensis"
  export NSISDIR="`$HOME/.cache/or-nsis/usr/share/nsis"
  export NSISCONFDIR="`$HOME/.cache/or-nsis/etc"
else
  echo "makensis not found in WSL" >&2; exit 1
fi
(cd "`$STAGE" && "`$NSIS_BIN" -INPUTCHARSET UTF8 -DNATIVE $qaFlag scripts/windows/setup.nsi)
cp -f "`$STAGE/dist/$setup" "$wslRepo/dist/$setup"
"@
    Invoke-WslBash $nsisScript
} else {
    $options = @('/INPUTCHARSET','UTF8','/DNATIVE')
    if ($QA) { $options += '/DQA' }
    & $MakeNSIS @options scripts/windows/setup.nsi
    Assert-BetaBuild
}

$hash = Get-FileHash -LiteralPath "dist/$setup" -Algorithm SHA256
$size = (Get-Item -LiteralPath "dist/$setup").Length
Write-Host ("BUILT: dist/{0} ({1} bytes) build-id={2}" -f $setup, $size, $revision)
$hash
