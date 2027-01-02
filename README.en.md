<p align="center">
  <img src="frontend/public/icon-192.png" width="84" alt="Opportunity Radar Icon">
</p>

<h1 align="center">Opportunity Radar · 机会雷达</h1>

<p align="center">
  <strong>A local-first, open-source desktop radar for funded PhDs, summer research, fellowships, AI internships, and tech jobs.</strong><br>
  Monitor global universities, labs, ATS career boards, and RSS feeds privately on your own computer · Zero account required · Full local search without any API key
</p>

<p align="center">
  <a href="https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v2.2.0-beta.1"><img src="docs/images/badges/beta.svg" alt="Latest Beta v2.2.0-beta.1"></a>
  <a href="https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v2.1.0"><img src="docs/images/badges/release.svg" alt="Stable v2.1.0"></a>
  <a href="LICENSE"><img src="docs/images/badges/license.svg" alt="MIT License"></a>
  <a href="pyproject.toml"><img src="docs/images/badges/python.svg" alt="Python 3.11+"></a>
  <a href="frontend/package.json"><img src="docs/images/badges/react.svg" alt="React 19"></a>
</p>

<p align="center">
  <strong><a href="https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v2.2.0-beta.1">⬇ Download Native Beta (v2.2.0-beta.1)</a></strong> ·
  <a href="https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v2.1.0">Stable Release (v2.1.0)</a> ·
  <a href="README.md">简体中文</a> ·
  <a href="https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.7.1/opportunity-radar-1.7.1.mp4">27s Demo Video</a> ·
  <a href="docs/GUIDE.md">User Guide</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

---

> **Language note**: The app interface and most linked docs are in Simplified Chinese (with built-in bilingual Chinese–English search & source coverage across global universities and employers). No OR account or AI API key is needed for browsing, searching, bookmarking, or tracking applications.

## Why Opportunity Radar?

Finding a funded PhD, international summer research internship, fellowship, or AI engineering role usually means checking dozens of university departments, lab pages, Greenhouse/Lever/Ashby job boards, Hacker News threads, and RSS feeds—and still discovering deadlines too late.

**Opportunity Radar (OR)** turns that scattered workflow into a calm, **local-first desktop & self-hosted intelligence radar**:

| Manual Opportunity Hunting | Opportunity Radar (OR) |
| --- | --- |
| Jumping across 40+ bookmarks and mailing lists | **15 curated source packs · 154 configurations** covering global universities, labs, observatories, tech ATS boards, hackathons, and open-source internships |
| Academic postings mixed with industry recruiting | **Mutually exclusive Research & Jobs radars** sharing one source library, bookmark list, and application tracker |
| Cluttered pages hiding stipends and deadlines | **5-layer high-scannability cards** surfacing institution, funding/compensation, location, work mode, and deadline with 1-click source verification |
| Rigid keyword filters missing synonyms | **Local SQLite FTS5 + BM25 + bilingual rules engine** working completely offline with zero API key cost |
| Cloud trackers risking personal notes & keys | **100% local SQLite database** with OS-native secret protection (**Windows DPAPI** & **macOS Login Keychain**) |
| Missed deadlines and forgotten follow-ups | Application pipeline (`Saved → Preparing → Submitted`), **ICS calendar export**, scheduled digests, LAN mobile pairing, and **MCP server** |

| Light Mode · Research Radar | Dark Mode · Spotlight Search & Research Radar |
| :---: | :---: |
| ![Light mode research board](docs/images/v220-research-light.png) | ![Dark mode research board](docs/images/v220-research-dark.png) |

| Dark Mode · Employment Radar | Dark Mode · 66ch Reading Desk | Responsive Mobile (390px) |
| :---: | :---: | :---: |
| ![Employment board dark mode](docs/images/v220-employment-dark.png) | ![Reading desk dark mode](docs/images/v220-reading-dark.png) | ![Mobile light mode](docs/images/v220-mobile-light.png) |

---

## What's New in `v2.2.0-beta.1`

- **Native Standalone Desktop App (Tauri 2 + Rust Host)**: Launches straight into a dedicated desktop window (~1.5s cold start) with system tray controls, single-instance locking, automatic port-conflict fallback, and one-time ticket `WindowGate` authentication. Installs side-by-side in an isolated profile without touching stable `v2.1.0`.
- **Apple HIG Visual Craft & WCAG AA Verification**: Refined 5-layer result cards, macOS Spotlight-style translucent dark search bar, automated WCAG AA contrast compliance across Light & Dark palettes, 66ch Reading Desk typography, calm explicit empty states with 1-click filter reset, and zero horizontal overflow across `320px–1280px`.
- **78.9% Lighter Frontend & 10,000-Record Stress Benchmark**: Lazy-loaded secondary modals/drawers and vendor chunking shrank the main JS entry from `850.44 kB` to **`179.80 kB`** (`61.66 kB` gzip). Verified at **10,000 records** (`20–380 ms` FTS5 search latency, **`83.1 MiB`** peak Python memory).
- **Commercial-Grade Signed Update Protocol**: Pure-stdlib **RFC 8032 Ed25519** manifest signature verification, HTTPS trusted-host allowlist, streaming SHA-256 + byte-size verification, and automatic SQLite WAL checkpoint + SHA-256 verified pre-upgrade backups with rollback metadata.
- **Cross-Platform macOS Architecture & Multi-OS CI/Release**: Conditional Rust host (`Windows` / `macOS` Dock reopen / Linux fallback), macOS Login Keychain backend (anti-overwrite read-only decrypt + `errSecItemNotFound`-only creation), POSIX sidecar locks, `.app`/`.dmg` build pipeline (`scripts/macos/build_macos.sh`), and automated GitHub Actions workflows for Windows x64 + macOS Apple Silicon (`arm64`) & Intel (`x64`).

---

## Quick Start

| Platform | Recommended Option | Documentation |
| --- | --- | --- |
| **Windows 10/11 (Native Beta)** | **[Download `OpportunityRadar-2.2.0-beta.1-x64.exe`](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v2.2.0-beta.1)** (isolated from v2.1.0) | [Windows Setup](docs/WINDOWS-SETUP.md#english) |
| **Windows 10/11 (Stable)** | **[Download `Setup.exe` (v2.1.0)](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.1.0/Setup.exe)** | [Windows Setup](docs/WINDOWS-SETUP.md#english) |
| **macOS (Apple Silicon & Intel)** | Get `.dmg` from **[v2.2.0-beta.1 Release](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v2.2.0-beta.1)** or build from source | [macOS Guide](docs/MACOS-SETUP.md) |
| **Docker Compose (Linux / NAS)** | Run `docker compose up -d --build` (port `8010`) | [Docker Guide](docs/DOCKER.md#english) |
| **From Source** | Requires `uv` + `Node.js 22` | [Getting Started](docs/getting-started.md) |

### Docker Compose

```sh
git clone https://github.com/risingstarmier/opportunity-radar-oss.git
cd opportunity-radar-oss
docker compose up -d --build
docker compose ps
docker compose exec opportunity-radar python -m opportunity_radar.docker_console
```

Open [http://127.0.0.1:8010/](http://127.0.0.1:8010/) once healthy and enter the one-time console code.

### Run from Source

```sh
git clone https://github.com/risingstarmier/opportunity-radar-oss.git
cd opportunity-radar-oss
```

- **Windows**: `.\scripts\start-windows.bat`
- **macOS / Linux**: `bash scripts/start-mac-linux.sh`
- **WSL 2**: `bash scripts/start-wsl.sh` (or double-click `scripts\start-wsl.cmd`)
- **Background daemon**: `.venv/bin/opp-radar open` / `.venv/bin/opp-radar service install`

---

## Architecture & Tech Stack

- **Desktop Shell**: Tauri 2 + Rust (WebView2 / WKWebView, system tray, single-instance lock, dynamic loopback port, `WindowGate` session isolation)
- **Backend Core**: Python 3.12 + FastAPI + SQLAlchemy + SQLite (WAL + FTS5 incremental index + APScheduler + pure-stdlib RFC 8032 Ed25519 updater)
- **Frontend UI**: React 19 + TypeScript + Vite 6 (`React.lazy` code splitting) + TanStack Query + WCAG AA Light/Dark design tokens
- **Integrations**: Built-in **RSS feeds**, **ICS calendar export**, **MCP (Model Context Protocol) server** for AI agents, optional DeepSeek / OpenAI-compatible / local Ollama enrichment, and LAN PIN-protected mobile access.

```mermaid
flowchart LR
  A["Public Websites / RSS / ATS / Lab Pages"] --> B["Parallel Ingestion · Normalization · Dedupe"]
  B --> C[("Local SQLite + FTS5\nDPAPI / macOS Keychain Sealed")]
  C --> D["Dual-Radar Scope · Event Clustering\nHybrid Search · Recommendations"]
  D --> E["Tauri 2 Native Desktop App\nWindows / macOS / Web / Mobile"]
  C --> F["Daily Digest · ICS Calendar\nRSS · MCP Server"]
  C -. "Opt-in only" .-> G["DeepSeek / OpenAI-Compatible / Ollama"]
  G -. "Summaries & Extraction" .-> C
```

---

## Privacy, Verification & Contributing

- **Local-First Storage**: All opportunities, bookmarks, notes, and application statuses stay in local SQLite (`%LOCALAPPDATA%\OpportunityRadarBeta` on Windows Beta, `~/Library/Application Support/OpportunityRadarBeta` on macOS Beta, or `data/opportunity_radar.db` for Docker/source).
- **Unsigned Beta Transparency**: Community beta builds are unsigned unless built with maintainer signing secrets; verify every binary against `SHA256SUMS.txt` on the Releases page. See [RELEASE-GUIDE.md](docs/RELEASE-GUIDE.md) for Ed25519 manifest signing and CI release workflows.
- **Documentation & Support**: [Architecture](docs/ARCHITECTURE.md) · [Release Guide](docs/RELEASE-GUIDE.md) · [macOS Guide](docs/MACOS-SETUP.md) · [Privacy](docs/privacy.md) · [Security](SECURITY.md) · [Troubleshooting](docs/troubleshooting.md) · [Contributing](CONTRIBUTING.md) · [MIT License](LICENSE).

<p align="center">
  If Opportunity Radar helps you discover your next PhD, fellowship, internship, or dream role, please consider giving it a ⭐ <strong>Star</strong>!<br>
  Contact: <a href="mailto:risingstarmier1019@gmail.com">risingstarmier1019@gmail.com</a>
</p>
