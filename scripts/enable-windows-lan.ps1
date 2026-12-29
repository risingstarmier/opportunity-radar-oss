param([int]$Port = 8010, [string]$Distro = "Ubuntu-24.04")
$ErrorActionPreference = "Stop"
$wslIp = (wsl.exe -d $Distro -- hostname -I).Trim().Split(" ")[0]
if (-not $wslIp) { throw "无法获取 WSL IP，请确认 WSL ($Distro) 正在运行。" }
netsh interface portproxy add v4tov4 listenaddress=0.0.0.0 listenport=$Port connectaddress=$wslIp connectport=$Port | Out-Null
New-NetFirewallRule -DisplayName "Opportunity Radar Mobile ($Port)" -Direction Inbound -LocalPort $Port -Protocol TCP -Action Allow -ErrorAction SilentlyContinue | Out-Null
Write-Host "已开启局域网手机访问转发 -> WSL $wslIp`:$Port" -ForegroundColor Green
