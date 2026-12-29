param([int]$Port = 8010)
netsh interface portproxy delete v4tov4 listenaddress=0.0.0.0 listenport=$Port | Out-Null
Remove-NetFirewallRule -DisplayName "Opportunity Radar Mobile ($Port)" -ErrorAction SilentlyContinue | Out-Null
Write-Host "已关闭局域网手机访问端口转发 ($Port)。" -ForegroundColor Yellow
