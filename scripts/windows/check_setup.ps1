param([switch]$Installed, [string]$PreviousQA)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path (Split-Path $PSScriptRoot))
$setup = (Resolve-Path dist/Setup-QA.exe).Path
$base = Join-Path $env:LOCALAPPDATA 'OR-Phase4-Sandbox'
$app = Join-Path $base 'Programs\OpportunityRadar'
$profileDir = Join-Path $base 'OpportunityRadar'
$exe = Join-Path $app 'app\OpportunityRadar.exe'
$reg = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\OpportunityRadar-Phase4-QA'
$shortcuts = @('Desktop','StartMenu') | ForEach-Object {
    Join-Path (Join-Path $base $_) '机会雷达 QA (Windows).lnk'
}
function Test-RadarInstall([switch]$BeforeUpgrade) {
    if ((Get-ItemProperty $reg).InstallLocation -ne $app) { throw "Wrong registry path" }
    $shell = New-Object -ComObject WScript.Shell
    foreach ($link in $shortcuts) {
        if (!(Test-Path $link) -or $shell.CreateShortcut($link).TargetPath -ne $exe) {
            throw "Missing or invalid shortcut"
        }
    }
    if ($BeforeUpgrade -and $PreviousQA) {
        if ((Get-ItemProperty $reg).DisplayVersion -ne '1.8.0') {throw 'Unexpected baseline'}
        Write-Output 'PASS baseline installer 1.8.0'
        return
    }
    if ((Get-ItemProperty $reg).DisplayVersion -ne '2.2.0-beta.1') {throw 'Unexpected revision'}
    if ((Get-FileHash $exe).Hash -ne (Get-FileHash dist/OpportunityRadar/OpportunityRadar.exe).Hash) {
        throw "Wrong payload"
    }
}
function Invoke-RadarSetup([string]$Program) {
    $job = Start-Process -FilePath $Program -ArgumentList '/S' -WindowStyle Hidden -Wait -PassThru
    if ($job.ExitCode -ne 0) {throw "Install failed ($($job.ExitCode))"}
}
function Start-RadarTest {
    $old = $env:LOCALAPPDATA
    try {
        $env:LOCALAPPDATA = $base
        $script:service = Start-Process -FilePath $exe -ArgumentList '--background','--port','18183' -WorkingDirectory $app -WindowStyle Hidden -PassThru
    } finally { $env:LOCALAPPDATA = $old }
    $state = "$profileDir\running.json"
    for ($i=0;$i -lt 120;$i++) {
        if (Test-Path $state) {
            $info = Get-Content $state -Raw | ConvertFrom-Json
            if ($info.pid -eq $service.Id) {
                $script:api = "http://127.0.0.1:$($info.port)/api/v1"
                if ((Invoke-RestMethod -Uri "$api/health" -NoProxy).status -eq 'ok') {return}
            }
        }
        Start-Sleep -Milliseconds 250
    }
    throw "Service unavailable"
}
function Test-RadarKeep {
    if ((Get-Content "$profileDir\opportunity-radar.cmd" -Raw).Trim() -ne 'legacy') {throw 'WSL marker lost'}
    if (!(Test-Path "$profileDir\source-packs\qa.yaml")) {throw 'Custom pack lost'}
    if (!(Test-Path "$profileDir\data\opportunity_radar.db")) {throw 'DB missing'}
}
if (!$Installed) {
    foreach ($path in @($app,$reg)+$shortcuts) {
        if (Test-Path $path) {throw "Occupied: $path"}
    }
    if ($PreviousQA) {
        Invoke-RadarSetup (Resolve-Path $PreviousQA).Path
    } else {
        Invoke-RadarSetup $setup
    }
}
Test-RadarInstall -BeforeUpgrade
$beforeHash = (Get-FileHash $exe).Hash
Write-Output 'PASS install, registry, both shortcuts'
if (Test-Path $profileDir) {
    if ((Get-Content "$profileDir\opportunity-radar.cmd" -Raw).Trim() -ne "legacy" -or (Test-Path "$profileDir\data")) {throw "Unexpected test files"}
} else {
    New-Item -ItemType Directory $profileDir | Out-Null
    Set-Content "$profileDir\opportunity-radar.cmd" 'legacy'
}
Start-RadarTest
$seed = Invoke-RestMethod -Uri "$api/demo/seed" -Method Post -NoProxy
if ($seed.inserted -ne 6) {throw 'Demo seed failed'}
$null = Invoke-RestMethod -Uri "$api/settings/llm" -Method Put -Body (@{provider='deepseek';api_key=[guid]::NewGuid().ToString()} | ConvertTo-Json) -ContentType 'application/json' -NoProxy
Set-Content "$profileDir\source-packs\qa.yaml" 'sources: []'
if (Test-Path "$profileDir\upgrade-backups") {throw "Unexpected backup"}
New-Item -ItemType File "$profileDir\upgrade-backups" | Out-Null
$job = Start-Process -FilePath $setup -ArgumentList '/S' -WindowStyle Hidden -Wait -PassThru
if ($job.ExitCode -eq 0 -or (Test-Path "$app\stage")) {throw "Failed to abort upgrade"}
Test-RadarInstall -BeforeUpgrade
if ((Get-FileHash $exe).Hash -ne $beforeHash) {throw "Changed original program"}
Test-RadarKeep
Rename-Item -LiteralPath "$profileDir\upgrade-backups" -NewName ("disabled-backup-marker-" + [guid]::NewGuid())
Write-Output 'PASS failed backup blocked replacement and retained original data'
Start-RadarTest
Invoke-RadarSetup $setup
if (!$service.HasExited) {throw 'Upgrade did not stop service'}
Test-RadarInstall
Test-RadarKeep
if ($PreviousQA -and (Get-FileHash $exe).Hash -eq $beforeHash) {throw "Payload did not change"}
$copy = (Get-ChildItem "$profileDir\upgrade-backups" -Directory | Select-Object -Last 1).FullName
foreach ($path in 'data\opportunity_radar.db','source-packs\qa.yaml') {
    if ((Get-FileHash "$copy\$path").Hash -ne (Get-FileHash "$profileDir\$path").Hash) {throw 'Backup mismatch'}
}
Write-Output 'PASS live upgrade, service exit, verified DB and pack backup'
Start-RadarTest
if (!(Invoke-RestMethod "$api/settings" -NoProxy).llm.has_api_key) {throw 'DPAPI settings lost'}
if ((Invoke-RestMethod "$api/sources" -NoProxy).slug -notcontains 'demo-showcase') {throw 'Source lost'}
Invoke-RadarSetup "$app\Uninstall.exe"
if (!$service.HasExited) {throw 'Uninstall did not stop service'}
foreach ($path in @($app,$reg)+$shortcuts) {
    if (Test-Path $path) {throw "Unexpected residue: $path"}
}
Test-RadarKeep
Write-Output 'PASS silent uninstall, profile and legacy script retained'
Invoke-RadarSetup $setup
Test-RadarInstall
Test-RadarKeep
Start-RadarTest
if (!(Invoke-RestMethod "$api/settings" -NoProxy).llm.has_api_key) {throw 'Reinstall failed'}
Write-Output 'PASS reinstall and DPAPI read, ready for interactive QA uninstall'
