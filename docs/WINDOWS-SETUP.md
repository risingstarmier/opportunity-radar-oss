# 在 Windows 安装机会雷达

[English](#english) · [项目首页](../README.md) · [Docker 部署](DOCKER.md)

**[下载 Setup.exe](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.9.0/Setup.exe)**　[校验文件](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.9.0/SHA256SUMS.txt)　[版本说明](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v1.9.0)

请下载名为 `Setup.exe` 的文件。Release 页面上的 ZIP 和 tar.gz 供源码或 Docker 部署使用。

v1.9.0，适用于 Windows x64。安装器内含应用、Python 运行时、前端和内置信源包。日常使用无需安装 Python、Node.js、Docker 或 WSL。此版本尚未签名，Windows 可能显示未知发布者提示。请核对校验文件并保持系统防护开启。

## 下载后先检查

在可信的独立文件夹中保存安装器。若希望核对文件，可在该文件夹打开 PowerShell，运行下方命令，将结果与 SHA256SUMS.txt 中 Setup.exe 那一行逐字比较。校验不一致时请停止安装。校验不能替代发布者签名。

```powershell
Get-FileHash -Algorithm SHA256 .\Setup.exe
```

## 安装与打开

1. 把 Setup.exe 放在独立目录中，双击启动中文向导。程序仅安装给当前 Windows 用户。升级时请先保存工作。
2. 安装完成后选择「打开机会雷达」，或双击桌面上的「机会雷达 (Windows)」。开始菜单也有同名入口。
3. 等控制中心显示「正在运行」。如果浏览器未打开，点「打开机会雷达」，或在浏览器输入控制中心显示的地址。默认端口为 8010，冲突时会另选空闲端口。
4. 关闭浏览器或最小化控制窗口后服务仍在运行。要彻底退出，在控制中心选「停止并退出」。运行日志可从控制中心打开。定时任务需要电脑保持运行并登录，当前版本不注册开机自启动。
5. 仅本机访问为默认状态。如需手机查看，请先在网页设置访问口令并选用口令模式，然后在控制窗口选择本机私网地址并明确开启。仅限可信网络使用，局域网 HTTP 不加密。

## 第一次打开

进入「来源 → 初始组合」，选地区和研究领域或求职方向，检查网站名单并添加。同步后回到「机会看板」，在科研版和就业版间切换。点开机会核对官网、收藏，再到「我的申请」更新进度。需要用 AI 查找来源时，在设置中配置自己的模型服务和密钥。

若看到空看板，先核对控制中心显示的地址。已经运行的 WSL 或 Docker 服务可能占用了 8010。首次打开 Windows 安装版不会自动读入其他部署的数据。

## 升级与数据

| 内容 | 当前 Windows 账户下的位置 |
|---|---|
| 应用文件 | %LOCALAPPDATA%\Programs\OpportunityRadar\app |
| 数据库、日志、数据库快照 | %LOCALAPPDATA%\OpportunityRadar\data |
| 可编辑信源包 | %LOCALAPPDATA%\OpportunityRadar\source-packs |
| 安装前自动备份 | %LOCALAPPDATA%\OpportunityRadar\upgrade-backups |

再次运行安装器即可覆盖安装。安装器请求旧服务正常停止，等待约 30 秒。无法取得独占锁时会中止。存在用户数据时，程序先复制 data 和 source-packs，逐文件比较 SHA-256，再替换程序。备份失败时请检查剩余空间、文件权限和目录链接，原程序可以重新打开。升级备份按时间分开保存，不会嵌套复制历史备份，也不自动清除。请定期检查剩余空间。

便携版与安装版共用当前用户的数据及单实例锁。不要同时运行两个版本。Docker、WSL 版的数据库不会自动合并到 Windows 数据中。Windows 桌面版设置使用当前账户 DPAPI 加密，其他表、信源文件、旧版备份可能含明文。请妥善保护整个用户目录。使用过未加密版本的用户应在升级前另存离线副本。

## 卸载

打开 Windows「设置 → 应用 → 已安装的应用」，搜索「机会雷达 (Windows)」并选择「卸载」。也可运行安装目录中的 Uninstall.exe。

- 建议选「否」保留个人数据。只删除程序、快捷方式和卸载登记。重新安装后可继续使用。
- 选「是」后仍需在「最后确认」窗口再次选「是」才永久删除 data、source-packs 和 upgrade-backups。此操作包括本机所有升级备份，也会影响同账户便携版。需要保留资料时请先复制到其他安全位置。
- 静默卸载默认保留数据。安装器不会整目录递归删除用户根目录，原有 WSL 启动脚本和图标不属于清理对象。

## 回退

[v1.8.0](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v1.8.0) 是之前的源码版，没有官方 Windows 安装器。如果之前使用源码、Docker 或 WSL，请保留旧目录和当时的数据库副本。退出 Windows 控制中心后，用旧版原来的方式启动。不要把新版 Windows 数据库直接交给旧版。

已使用过 Windows 原生安装器的用户，先停止服务，备份当前用户目录。卸载时选保留数据。需要恢复升级前状态时，用原 Windows 账户将现有 data 和 source-packs 分别改名留存，再从同一次 upgrade-backups 子目录复制对应文件夹到用户目录。确认数据完好后，运行原便携版或原安装包。请勿把含加密设置的数据库交给不支持解密的旧版本，勿覆盖唯一备份。

## English

1. On a Windows x64 PC, [download Setup.exe](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.9.0/Setup.exe) into a dedicated folder. The installer is unsigned. Windows may display an unknown publisher warning. Compare the optional PowerShell check above with [SHA256SUMS.txt](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.9.0/SHA256SUMS.txt). Do not run a mismatched file.
2. Double-click Setup.exe and follow the Chinese wizard. It installs for your account. Open **机会雷达 (Windows)** on the desktop or Start menu. No development tools are required.
3. The controller opens the browser when ready. If 8010 is busy, use the address shown in the controller. Closing the browser leaves the service running. Choose **停止并退出** to stop it. This version does not start automatically at sign-in.
4. Open **来源 → 初始组合** to select sources. Sync and return to **机会看板**. Phone access is off by default. Set a PIN in the browser, then enable LAN access in the controller on a trusted private network. HTTP is unencrypted.
5. Before upgrading, stop the service and copy `%LOCALAPPDATA%\OpportunityRadar` to a safe location. Rerun the installer. It checks backups in `upgrade-backups` before replacing the program. Settings are protected with Windows DPAPI for the current account. Keep backups private.
6. Uninstall through Windows Settings → Apps. Select **否** to keep your data. Confirming deletion twice also removes upgrade backups. To return to [v1.8.0](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v1.8.0), start the previous source, Docker or WSL installation with its own pre-upgrade data. The older release has no Windows installer.
