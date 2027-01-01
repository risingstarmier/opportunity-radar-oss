<p align="center"><img src="frontend/public/icon-192.png" width="76" alt="Opportunity Radar icon"></p>

# Opportunity Radar · 机会雷达

**Opportunity Radar (OR) is an open-source, local-first research opportunity finder, job alert reader and application tracker.** Follow public university notices, lab websites, company career pages and RSS feeds from your own computer. Compare funded PhD positions, scholarships, summer research internships and industry jobs, then track applications and export deadlines to your calendar.

[Download for Windows](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.1.0/Setup.exe) · [简体中文](README.md) · [Latest release](https://github.com/risingstarmier/opportunity-radar-oss/releases/latest) · [27-second demo](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.7.1/opportunity-radar-1.7.1.mp4) · [Setup guide](docs/getting-started.md) · [User guide](docs/GUIDE.md) · [Changelog](CHANGELOG.md)

[![Release 2.1.0](docs/images/badges/release.svg)](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v2.1.0) [![MIT](docs/images/badges/license.svg)](LICENSE) [![Python 3.11+](docs/images/badges/python.svg)](pyproject.toml) [![React 19](docs/images/badges/react.svg)](frontend/package.json)

The interface and most linked guides are in Simplified Chinese. This page includes the exact Chinese labels for the main controls. Browsing, filtering and saving opportunities work without a model API key or an OR account.

**2.1.0**　Try “full-stack engineer” or “top quark” after syncing relevant sources. Open a result to review the original listing, eligibility and application link. Directories are marked separately.

The local index combines SQLite FTS5, BM25, bilingual synonyms and structured filters. Coverage depends on the feeds you enable and the last successful sync. Explicit AI filtering sends the query and candidates from the current selection to your configured provider. Optional cloud embeddings are a separate setting that also sends text. Provider charges may apply. Verify condensed headlines and dates against the source.

![Research dashboard with subject filters, funding details and academic opportunities](docs/images/research210.png)

## Which board should I use?

| Goal | Where to look | Check before applying |
| --- | --- | --- |
| Summer research, exchange programs and academic internships | Research (科研版) → 暑研 / 实习 | Eligible year of study, dates, travel and housing support |
| Funded master's or PhD positions, fellowships and scholarships | Filter academic opportunities by degree, location and funding | Tuition, stipend, international eligibility and separate scholarship deadlines |
| Postdoctoral and research assistant jobs | Follow university departments, institutes and individual lab pages | Contract duration, research fit, references and submission details |
| AI internships, graduate recruitment or remote jobs | Jobs (就业版) → 实习 or 招聘 | Currency, salary period, work authorization and on-site requirements |
| Open-source programs, startup accelerators and conference grants | Subscribe to the program's public page and search by name | Application windows, travel eligibility and limits on reimbursement |

For example, you can follow astronomy labs abroad while looking for machine learning internships in Shanghai. Each board keeps separate recommendation preferences and source selection drafts. Both use the same installed sources and application history. Switch boards without copying notes or maintaining a second spreadsheet.

![Jobs dashboard with company, location, compensation, job category and application filters](docs/images/jobs210.png)

## Choose how to run it

Run the service on your computer and optionally pair a phone. Browsing, saving opportunities and rule-based digests work without a model key. External AI providers may charge for API usage.

| Environment | Download | Instructions |
| --- | --- | --- |
| Windows x64 | **[Download Setup.exe](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.1.0/Setup.exe)** | [Install, upgrade and uninstall](docs/WINDOWS-SETUP.md#english) |
| Docker Compose | [Source ZIP](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.1.0/opportunity-radar-2.1.0.zip) | [Sign in, configure and back up](docs/DOCKER.md#english) |
| macOS, Linux, WSL or development | [Source ZIP](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.1.0/opportunity-radar-2.1.0.zip) | Use the launchers below |

### Windows installer

Run Setup.exe, then open **机会雷达 (Windows)** from the desktop or Start menu. The control window starts the local service and opens your default browser. No terminal, WSL, Docker, Python or Node.js installation is required.

The installer is unsigned. Windows may show an unknown publisher warning. [SHA-256 checksums](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.1.0/SHA256SUMS.txt) · [Previous release v1.9.0](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v1.9.0)

### Docker Compose

Extract the archive and open the directory containing `docker-compose.yml`.

```sh
docker compose up -d --build
docker compose ps
docker compose exec opportunity-radar python -m opportunity_radar.docker_console
```

Wait for the service to be healthy before running the last command. Enter its single-use code on the [local dashboard](http://127.0.0.1:8010/). Windows and Docker store data separately. Keep your old installation and back up its data before upgrading.

### Run from source

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node.js 22](https://nodejs.org/). Reopen the terminal. The first run needs an internet connection to install dependencies and build the web app.
2. [Download the v2.1.0 source archive](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v2.1.0/opportunity-radar-2.1.0.zip). Extract it to a writable folder you plan to keep. Open the folder containing `pyproject.toml`.
3. Start the service using the instructions below. Open [the local dashboard](http://127.0.0.1:8010/) once the server is ready.

| Platform | Start the app |
| --- | --- |
| Windows | Double-click `scripts\start-windows.bat` or run `.\scripts\start-windows.bat` in PowerShell |
| macOS or Linux | Run `bash scripts/start-mac-linux.sh` in the project directory |
| WSL 2 | Double-click `scripts\start-wsl.cmd` in Windows Explorer (syncs dependencies, registers a background service, creates a desktop shortcut and opens the dashboard), or run `bash scripts/start-wsl.sh` inside WSL |

For a Git checkout, run the following commands, then use the launcher for your platform.

```sh
git clone https://github.com/risingstarmier/opportunity-radar-oss.git
cd opportunity-radar-oss
```

Leave the terminal open for scheduled tasks. Closing the browser leaves the server running. Press Ctrl+C in the terminal to stop it. If port 8010 is in use, set `RADAR_PORT` to another available port before launching. Check [service health](http://127.0.0.1:8010/api/v1/health) if the default page does not open.

To skip the terminal, run `.venv/bin/opp-radar open` in the project folder: it opens the dashboard directly when the server is already running, otherwise it starts the server in the background first. `.venv/bin/opp-radar service install` registers a `systemd --user` service; see [background service and one-click open](docs/getting-started.md#后台运行与一键打开).

**Updating an installation?** Back up your data first. A new folder starts with a separate database by default. Follow the [upgrade guide](docs/getting-started.md#更新并保留数据) and avoid running two instances against the same database.

## Build a personal watchlist

1. Open **来源 → 初始组合** (Sources → Starter selection). Choose cities, broader regions, nationwide or remote sources, Hong Kong, Macao, Taiwan or international regions. Selecting a specific mainland city removes the blanket mainland selection.
2. Pick topics independently for each region. For example, choose AI in Beijing, physics in Wuhan and astronomy in the UK and Ireland. Use **编辑名单** to edit a list or add a topic.
3. Review individual websites. A source selected through multiple groups is counted once. Choose **只保留未添加的网站** to add new sites while preserving manual settings. Reapplying bundled settings can overwrite edits and enable a paused source.
4. Select **添加并同步** (Add and sync). Check **我的来源** for the last sync and individual errors. If there are no results, check the original site and your filters before changing the source.
5. Use **新建组合** to save a custom group. Temporary selections are stored in the current browser.

| Choose locations and topics | Browse curated source packs |
| --- | --- |
| [![Combining Beijing, Shanghai, Guangzhou and Shenzhen](docs/images/regions17.jpg)](docs/images/regions17.jpg) | [![Source packs for labs, employers and universities](docs/images/packs17.jpg)](docs/images/packs17.jpg) |

### Supported sources and coverage

The bundled library includes **15 packs with 154 configurations across 129 distinct landing URLs**. Multiple configurations can query the same site. An institution's listed region may differ from a particular job's location.

| Source | How to add it |
| --- | --- |
| Department notices, public job listings, RSS and Atom feeds | Paste the URL under **添加来源**, select **识别网址** and review the preview |
| A professor's homepage or a program page | Where available, choose **单页更新** to monitor changes |
| Greenhouse, Lever and Ashby recruiting boards | Check existing packs or try the public careers URL |
| A login-only page or social media post | Use **快捷链接** to save a shortcut or add an individual announcement manually. Respect platform access rules |
| Your own configuration file | Import source settings and review the URLs before syncing. A full database backup is a separate operation |

In the most recent [source audit](docs/sources.md), 121 URLs returned HTTP 200, five restricted access and three had connection or gateway errors. A successful response does not guarantee that a collector can read the page or that a position is still open. See the [source definitions](config/source-packs/) to inspect individual collectors.

## Search, shortlist and track applications

- **Search.** Press Ctrl+K or ⌘K to search across loaded opportunities and actions. Try an institution, a city or a research area. Use the board search to refine the current view.
- **Compare.** Choose **简约版** for a reading layout or **完整版** for cards, platform filters, funding views and maps. Browse recommendations in batches. Ranking reflects your preferences and cannot predict an admission or hiring decision.
- **Verify.** Open a detail panel, review the requirements and follow **查看官网** to the original announcement. Rolling positions can close early. Confirm deadlines, eligibility, funding and pay with the institution.
- **Track.** Bookmark an opportunity. In **我的申请** (My applications), move it from **已收藏** (Saved) to **准备中** (Preparing) or **已投递** (Submitted). Write down your next action. Submit the application through the original provider.
- **Plan.** Use **导出日历** to download an ICS file. Entries without a definite deadline are skipped. A downloaded file does not update when a website changes.

| Reading layout | Source constellation |
| --- | --- |
| ![Read a listing next to its eligibility and funding information](docs/images/discovery.png) | ![Explore the distribution of opportunities across sources](docs/images/stars.png) |

## Settings, daily digests and mobile access

Open **设置**. Use the sidebar on a computer or the grouped list on a phone. Save changes within each section. The dark mode switch is at the bottom of the menu.

![Settings on desktop with preferences, notifications, mobile access, AI services and backup tools](docs/images/desktop171.jpg)

| Control | What it does |
| --- | --- |
| 偏好与同步 | Set your career stage, interests, region, lower-priority keywords and refresh interval |
| 简报与通知 | Choose email, WeCom, DingTalk, Feishu or another delivery channel. Verify the recipient before sending a test. Enable scheduling to get a daily digest. The default time is 08:00 on the host computer |
| 手机访问 | Pair a phone on a trusted network, configure access or export an offline snapshot |
| AI 模型 | Optionally connect DeepSeek, a compatible API or local Ollama. Test the connection before summarizing listings or asking questions |
| 语音 | Configure dictation and spoken answers. Browser speech services may use the network |
| 应用集成 | Copy RSS feeds, calendar subscriptions or Model Context Protocol (MCP) configuration for other applications |
| 数据与备份 | Review service status and create a backup before an upgrade, migration or bulk cleanup |

| Details | Application progress | Offline view |
| --- | --- | --- |
| ![Opportunity detail on a narrow screen](docs/images/detail.png) | ![Application status on mobile](docs/images/applications.png) | ![Offline mobile snapshot](docs/images/offline.png) |

Screenshots and the video use example data. Mobile views were captured in a narrow browser. The constellation includes simulated entries. Listings and compensation shown in examples are illustrative.

## Privacy and troubleshooting

**Can I work offline?** You can read saved data locally. Building from source, fetching websites, remote AI and message delivery need a connection. Scheduled jobs require an awake computer and a running service.

**Where does the data live?** Windows stores data under `%LOCALAPPDATA%\OpportunityRadar\data`. For Docker and source installs, the default database is `data/opportunity_radar.db`. Backups may contain preferences, notes, applications and provider keys. Keep databases, pairing codes and exports private.

**What leaves my computer?** Syncing contacts selected websites. A remote model may receive questions, relevant listings and filters. Review permissions for notes and chat history. Third-party AI, speech and notification providers may charge fees.

**Can I use my phone away from home?** The service listens locally by default. Pair on a trusted network or take an offline snapshot. Read-only visitors can still see listings and application status. Avoid exposing the service directly to the public internet.

**Why is my board empty?** Clear search terms and filters, check that sources are enabled and inspect their last sync. A site may change its structure or restrict automated requests. Save a manual shortcut until the collector is working again. See [troubleshooting](docs/troubleshooting.md).

## Architecture and self-hosting

Python 3.11+, FastAPI, SQLAlchemy and SQLite handle ingestion, storage, queries and scheduling. React 19, TypeScript, Vite and TanStack Query power the interface. The CLI, REST API and MCP integration share the Python business logic. Native launchers and [Docker Compose](docs/getting-started.md#docker-compose) are available.

```mermaid
flowchart LR
  A[Public sites and feeds] --> B[Collect and deduplicate]
  B --> C[(Local SQLite)]
  C --> D[Research and job boards]
  D --> E[Bookmarks and applications]
  C --> F[Daily digest and calendar]
  C -. Optional .-> G[Model provider]
  G -. Summaries .-> C
```

[Data and privacy](docs/privacy.md) · [Private security reports](SECURITY.md) · [Backup and restore](docs/GUIDE.md#备份与恢复)

## Development and feedback

[Project structure](docs/ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md) · [Automated setup](INSTALL_FOR_AI.md) · [Troubleshooting](docs/troubleshooting.md) · [MIT license](LICENSE)

If you run into a problem, [open an issue](https://github.com/risingstarmier/opportunity-radar-oss/issues) or [contact the author](mailto:risingstarmier1019@gmail.com). Include your operating system, app version and steps to reproduce the problem. Remove API keys and personal information before sharing. For security concerns, [report privately](SECURITY.md).

Email: [risingstarmier1019@gmail.com](mailto:risingstarmier1019@gmail.com)

Open source is at the heart of the internet. I hope everyone finds an opportunity they’re excited about.
