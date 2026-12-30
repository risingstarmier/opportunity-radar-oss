<p align="center">
  <img src="frontend/public/icon-192.png" width="76" alt="">
</p>

<h1 align="center">Opportunity Radar</h1>

<p align="center">A local dashboard for research internships, scholarships, graduate programs and jobs.</p>

<p align="center">
  <a href="https://github.com/risingstarmier/opportunity-radar-oss/releases/latest"><img alt="Release v1.7.0" src="docs/images/badges/release.svg"></a>
  <a href="LICENSE"><img alt="MIT License" src="docs/images/badges/license.svg"></a>
  <a href="pyproject.toml"><img alt="Python 3.11+" src="docs/images/badges/python.svg"></a>
  <a href="frontend/package.json"><img alt="React 19" src="docs/images/badges/react.svg"></a>
</p>

<p align="center">
  <a href="README.md">简体中文</a> ·
  <a href="docs/getting-started.md">Setup</a> ·
  <a href="docs/GUIDE.md">User guide</a> ·
  <a href="https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.5.0/opportunity-radar.mp4">95-second demo</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

**Opportunity Radar** brings university announcements, lab websites and job boards into one searchable list. Compare eligibility, funding and deadlines, then track each application. The interface is primarily in Chinese. Core features work without an AI key.

![The reading desk shows a research internship in Okinawa alongside a list of opportunities](docs/images/discovery.png)

## Quick start

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node.js 22](https://nodejs.org/). [Download the stable release](https://github.com/risingstarmier/opportunity-radar-oss/archive/refs/tags/v1.7.0.zip) and extract the archive.
2. From the project folder, double-click `scripts\start-windows.bat` on Windows. On macOS, Linux or WSL, run `bash scripts/start-mac-linux.sh` in a terminal.
3. The first launch downloads dependencies. Keep the terminal open and visit [the local dashboard](http://127.0.0.1:8010/). Press Ctrl+C to stop.

Skip model setup if you prefer. Start with one region and one topic, then review the websites before adding them. [Deployment and updates, in Chinese](docs/getting-started.md)

## From discovery to submission

| Task | Where to start |
| --- | --- |
| Follow a website | Under **来源** (Sources), select a pack or paste a feed, a job listing page or a lab URL. Save login-only sites under **快捷链接** (Shortcuts). |
| Verify a listing | Search **发现** (Discover) by project, institution or location. Select **查看官网** to confirm funding, deadlines and eligibility. |
| Track applications | Bookmark a project. In **申请** (Applications), choose **准备中** (Preparing) or **已投递** (Submitted). Switch to **完整版** for advanced filters, the star chart and calendar export. |
| Schedule a digest | Open **设置 → 推送与定时**. The computer must be awake and the service running at the scheduled time. |

| Regions and topics | Source packs |
| :---: | :---: |
| [![Regions and topics](docs/images/regions17.jpg)](docs/images/regions17.jpg) | [![Source packs](docs/images/packs17.jpg)](docs/images/packs17.jpg) |

| Filters and calendar export | Opportunities by source |
| :---: | :---: |
| [![Filters and calendar export](docs/images/board.png)](docs/images/board.png) | [![Opportunities by source](docs/images/stars.png)](docs/images/stars.png) |

Research and Jobs share saved opportunities and applications. Each board keeps its own recommendations and source selection. Research starts with astronomy and AI. Jobs starts with careers, internships and AI.

Open **来源 → 初始组合** to choose cities or regions, adjust topics per region and review individual sites. Choose from 154 configurations in 15 packs or build a custom group. Select **只保留未添加的网站** to keep manual edits. Some configurations use the same URL. See the [source audit](docs/sources.md).

### Mobile access

Open **手机** on your computer to set up access on a trusted network or export an offline HTML file. Guests have read-only access by default. Set a PIN and pair your phone to edit application status. Offline copies reflect the time of export.

| Project details | Application status | Offline reader |
| :---: | :---: | :---: |
| ![Project details](docs/images/detail.png) | ![Application status](docs/images/applications.png) | ![Offline reader](docs/images/offline.png) |

Screenshots use sample records. The star chart uses an expanded simulation. Mobile views were captured in a narrow browser viewport.

## Data and privacy

This single-user app listens on the local computer by default. Do not expose it directly to the internet. Databases and backups may contain credentials. Optional model, voice and notification providers may receive content.

[Privacy](docs/privacy.md) · [Security reports](SECURITY.md) · [Backup and restore](docs/GUIDE.md#备份与恢复)

## Development and feedback

[Project structure](docs/ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md) · [Automated setup](INSTALL_FOR_AI.md) · [Troubleshooting](docs/troubleshooting.md) · [MIT license](LICENSE)

If you run into a problem, [open an issue](https://github.com/risingstarmier/opportunity-radar-oss/issues) or [contact the author](mailto:risingstarmier1019@gmail.com). Include your operating system, app version and steps to reproduce the problem. Remove API keys and personal information before sharing. For security concerns, [report privately](SECURITY.md).

Email: [risingstarmier1019@gmail.com](mailto:risingstarmier1019@gmail.com)

Open source is at the heart of the internet. I hope everyone finds an opportunity they’re excited about.
