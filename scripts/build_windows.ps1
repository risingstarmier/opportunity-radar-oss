param([switch]$SkipFrontend)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
function Assert-BuildSuccess {
    if ($LASTEXITCODE -ne 0) { throw "Build failed ($LASTEXITCODE)" }
}
if (!$SkipFrontend) {
    Push-Location frontend
    try {
        npm.cmd ci --no-audit --no-fund
        Assert-BuildSuccess
        npm.cmd run build
        Assert-BuildSuccess
    } finally { Pop-Location }
}
$python = ".\.venv\Scripts\python.exe"
New-Item -ItemType Directory -Force build | Out-Null
& $python -c "from PIL import Image; Image.open('frontend/public/icon-512.png').save('build/radar.ico', sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])"
Assert-BuildSuccess
$argsList = @(
    '--noconfirm','--onedir','--windowed','--noupx','--name','OpportunityRadar',
    '--paths','src','--icon','build/radar.ico','--add-data','build/radar.ico:.',
    '--add-data','frontend/dist:frontend/dist','--add-data','config/categories.yaml:config',
    '--add-data','src/opportunity_radar/search_rules.json:opportunity_radar',
    '--add-data','src/opportunity_radar/card_terms.json:opportunity_radar',
    '--add-data','config/external-links.yaml:config','--collect-submodules','uvicorn',
    '--collect-data','certifi','--exclude-module','pytest','--exclude-module','PIL',
    '--specpath','.'
)
$packs = git ls-files -- 'config/source-packs/*.yaml'
Assert-BuildSuccess
if (!$packs) { throw "Missing source packs" }
foreach ($pack in $packs) { $argsList += @('--add-data',($pack + ':config/source-packs')) }
& $python -m PyInstaller @argsList scripts/windows_entry.py
Assert-BuildSuccess
Move-Item -Force OpportunityRadar.spec build/OpportunityRadar.spec
Copy-Item LICENSE dist/OpportunityRadar/LICENSE.txt
& $python scripts/windows/notices.py
Assert-BuildSuccess
