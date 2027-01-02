# 在 macOS 上安装与构建机会雷达（Opportunity Radar）

[项目首页](../README.md) · [Windows 安装说明](WINDOWS-SETUP.md) · [发布与签名指南](RELEASE-GUIDE.md)

## 系统要求

- **操作系统**：macOS 13 (Ventura) 及以上
- **处理器架构**：优先支持 Apple Silicon（`arm64`），同时提供 Intel（`x64`）构建目标
- **运行依赖**：普通用户安装 `.dmg` 后无需安装 Python、Node.js 或 Docker；应用使用系统原生 `WKWebView` 与内置 `RadarService`

## 安装与日常使用

1. 从 GitHub Releases 下载与本机芯片匹配的镜像文件：
   - Apple Silicon（M1 / M2 / M3 / M4）：`OpportunityRadar-<版本>-arm64.dmg`
   - Intel Mac：`OpportunityRadar-<版本>-x64.dmg`
2. 在终端核对 SHA-256（与 `SHA256SUMS.txt` 逐字一致）：
   ```bash
   shasum -a 256 OpportunityRadar-*.dmg
   ```
3. 双击 `.dmg`，将 **OpportunityRadar Beta.app**（正式版为 **OpportunityRadar.app**）拖入 `Applications` 文件夹。
4. 首次打开：
   - 若为已通过 Apple Developer ID 签名与公证的版本，可直接双击打开。
   - 若为本地自签测试包，首次需右键应用 → 「打开」，或在「系统设置 → 隐私与安全性」中明确允许。
5. 后台与 Dock 行为：
   - 关闭主窗口后，应用默认驻留菜单栏（Tray）继续运行；点击 Dock 图标或菜单栏「打开机会雷达」立即恢复窗口。
   - 可在「关于机会雷达」中切换关闭窗口行为、检查已签名更新或导出/核对诊断信息。

## 数据位置与钥匙串保护

| 内容 | macOS 当前用户路径 |
|---|---|
| 应用程序 | `/Applications/OpportunityRadar Beta.app`（正式版 `OpportunityRadar.app`） |
| 数据库、日志、备份 | `~/Library/Application Support/OpportunityRadarBeta/data`（正式版 `OpportunityRadar`） |
| 可编辑信源包 | `~/Library/Application Support/OpportunityRadarBeta/source-packs` |
| 升级前自动校验备份 | `~/Library/Application Support/OpportunityRadarBeta/upgrade-backups` |
| 加密主密钥 | macOS 登录钥匙串（Service：`com.risingstarmier.opportunityradar.beta`） |

## 卸载与回退

- 从菜单栏选择「退出机会雷达」，将应用从 `Applications` 移至废纸篓即可卸载程序；个人资料默认保留在 `~/Library/Application Support/OpportunityRadarBeta` 中。
- 如需彻底清理个人数据，请先确认已备份重要记录，再删除对应 `Application Support` 目录及钥匙串中的对应条目。
- 升级前自动备份位于 `upgrade-backups/<时间戳>/`；回退时退出新版，另存当前目录后恢复对应旧版本备份并重新启动旧版 `.app`。

## 在 Mac 本机从源码构建 `.dmg`

需要 Xcode Command Line Tools、Rust、Node.js 22+、Python 3.12+ 与 `uv`：

```bash
# Apple Silicon
bash scripts/macos/build_macos.sh arm64

# Intel Mac
bash scripts/macos/build_macos.sh x64
```

如需正式签名与公证，提前设置环境变量：

```bash
export APPLE_SIGNING_IDENTITY="Developer ID Application: <Your Name> (<TEAMID>)"
export APPLE_NOTARY_PROFILE="opportunity-radar-notary"
bash scripts/macos/build_macos.sh arm64
```
