# Opportunity Radar

[简体中文](README.md) · [95-second video guide](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.5.0/opportunity-radar.mp4) · [Source audit](docs/sources.md)

Track research internships, funded degrees, fellowships and jobs on your own computer. Search across listings, check eligibility against the original announcement and keep a shortlist with application status. The interface is primarily in Chinese.

[![Download the 95-second walkthrough in Mandarin](docs/images/tutorial.png)](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.5.0/opportunity-radar.mp4)

## Run locally

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node.js 22](https://nodejs.org/). [Download and extract the source](https://github.com/risingstarmier/opportunity-radar-oss/archive/refs/heads/main.zip).

- **Windows** — Double-click `scripts\start-windows.bat`.
- **macOS, Linux and WSL** — Run `bash scripts/start-mac-linux.sh` from the project root.

The first launch downloads dependencies and builds the UI. Keep the terminal open and visit [your local dashboard](http://127.0.0.1:8010/). Press Ctrl+C to stop. Native scripts are recommended for setup. Docker bridge connections may be treated as read-only visitors.

## Follow one application

1. Pick regions and topics under **来源** (Sources). The bundled packs focus on astronomy, physics, computing and AI. Add your own RSS feed, careers page or lab website. Keep login-only portals in **快捷链接** (Shortcuts).
2. Search **发现** (Discover) by institution or keyword. Compare funding, eligibility and dates, then open **查看官网** to check the current call. Some entries are curated directories. A reachable page does not establish an open position.
3. Bookmark a project and change its status under **申请** (Applications) as you prepare and submit. **完整版** opens advanced filters, a star chart and calendar export without changing your data.

## Mobile and privacy

Use **手机** on the desktop to set up access on a trusted network. Guests have read-only access by default. Pair a device to edit progress, or export an offline HTML copy before shutting down the computer. Exported copies retain their original data until replaced.

Core tracking works without an AI key. Optional model, speech and notification providers may receive content. Keep databases, backups and exported applications private. Do not expose the service directly to the internet.

Built with Python, FastAPI, SQLite, React and TypeScript.

## Development and feedback

[Project structure](docs/ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md) · [Automated setup](INSTALL_FOR_AI.md) · [Troubleshooting](docs/troubleshooting.md) · [MIT license](LICENSE)

If you run into a problem, [open an issue](https://github.com/risingstarmier/opportunity-radar-oss/issues) or [contact the author](mailto:risingstarmier1019@gmail.com). Include your operating system, app version and steps to reproduce the problem. Remove API keys and personal information before sharing. For security concerns, [report privately](SECURITY.md).

Email: [risingstarmier1019@gmail.com](mailto:risingstarmier1019@gmail.com)

Open source is at the heart of the internet. I hope everyone finds an opportunity they’re excited about.
