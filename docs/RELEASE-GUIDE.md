# 商业级发布、Ed25519 签名与双平台构建指南

本文说明如何为 Windows (`x64`) 和 macOS (`arm64` / `x64`) 构建、签名并发布 Opportunity Radar。

## 1. Ed25519 更新清单签名（零外部加密依赖）

应用内自动更新（`src/opportunity_radar/updater.py`）使用纯标准库 RFC 8032 Ed25519 验证 `release-manifest.json`，仅在 **HTTPS 可信域名 + Ed25519 签名通过 + SHA-256 与字节数匹配 + 升级前完成数据备份** 全部满足时，才允许用户确认后启动安装器。

### 首次生成离线签名密钥对（仅执行一次）

```bash
python scripts/release/sign_manifest.py keygen --private-out ~/secure-vault/or-release.key
```

1. **私钥（`or-release.key`）**：严禁提交进 Git。保存到密码管理器，并配置为 GitHub 仓库 Secret：`OR_RELEASE_SIGNING_KEY`。
2. **公钥（`PUBLIC_KEY_B64`）**：写入 `src/opportunity_radar/updater.py` 的 `TRUSTED_RELEASE_PUBLIC_KEYS` 并提交，之后发布的应用即可验证您签署的所有更新清单。

### 本地手动签名与校验示例

```bash
python scripts/release/sign_manifest.py sign \
  --version 2.2.0 \
  --tag v2.2.0 \
  --min-compatible 2.0.0 \
  --notes-file PROGRESS.md \
  --asset windows-x64=dist/OpportunityRadar-2.2.0-x64.exe \
  --asset macos-arm64=dist/OpportunityRadar-2.2.0-arm64.dmg \
  --asset macos-x64=dist/OpportunityRadar-2.2.0-x64.dmg \
  --key-file ~/secure-vault/or-release.key \
  -o dist/release-manifest.json

python scripts/release/sign_manifest.py verify dist/release-manifest.json --public-key "<PUBLIC_KEY_B64>"
python scripts/release/prepare_release.py dist/OpportunityRadar-2.2.0-* dist/release-manifest.json --manifest dist/release-manifest.json -o dist/SHA256SUMS.txt
```

## 2. GitHub Actions 双平台自动构建与草稿发布

仓库已内置两条工作流：

- [ci.yml](../.github/workflows/ci.yml)：在 Ubuntu、Windows、macOS 15 上自动运行 Python `pytest` + `ruff` + 前端构建与 JS 断言 + Rust `cargo check`。
- [release.yml](../.github/workflows/release.yml)：推送 `v*` 标签或手动触发后，在云端并行构建 Windows x64 安装包、macOS `arm64` `.dmg`、macOS `x64` `.dmg`，生成 `SHA256SUMS.txt` 与签名 `release-manifest.json`，并创建 **Draft Release** 等待人工审核后点击 Publish。

### 可选代码签名 Secrets（配置即自动生效）

| Secret | 用途 |
|---|---|
| `OR_RELEASE_SIGNING_KEY` | Base64 编码的 32 字节 Ed25519 私钥，用于签署 `release-manifest.json` |
| `WINDOWS_CERT_PFX_B64` / `WINDOWS_CERT_PASSWORD` | Windows Authenticode 证书与口令，自动为 `.exe` 添加时间戳签名 |
| `APPLE_SIGNING_IDENTITY` / `APPLE_NOTARY_PROFILE` | Apple Developer ID 签名与 `notarytool` 公证配置 |

## 3. 发布前人工检查清单

1. 确认所有版本号一致（`pytest tests/test_versions.py` 全通）。
2. 确认 Windows 与 macOS 构建物通过隔离安装、单实例、升级备份、卸载保留数据与界面检查。
3. 确认未将个人数据库、API Key、私钥、日志或测试快照带入仓库或 Release 附件。
4. 仅在用户明确批准后推送分支/标签并发布 GitHub Release。
