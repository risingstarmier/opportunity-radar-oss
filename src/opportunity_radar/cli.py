from __future__ import annotations

import json
import sys
from pathlib import Path

import typer
from sqlalchemy import select

from . import launcher
from .daily_report import generate_daily_report, get_latest_daily_report
from .db import SessionLocal, init_db
from .demo import seed_demo_opportunities
from .enrichment import enrich_opportunities
from .ingestion.packs import (
    TRACK_DEFS,
    VALID_REGION_IDS,
    apply_source_pack,
    apply_starter_bundle,
    compose_starter_bundle,
    list_source_packs,
    list_starter_bundles,
)
from .ingestion.sync import dedupe_existing_opportunities, run_sync
from .mcp_server import _search_opps, run_mcp_stdio_server
from .mobile_access import (
    export_mobile_static_site,
    get_mobile_network_bundle,
    update_mobile_settings,
)
from .models import Opportunity, Source
from .notify import send_digest_notification, send_test_notification
from .scheduler import run_autopilot_cycle
from .settings import update_profile
from .system_health import create_db_backup, get_system_health, run_system_self_heal

app = typer.Typer(
    help="Opportunity Radar: local-first universal opportunity radar, AI daily reporter & MCP server."
)

service_app = typer.Typer(help="Manage the background service (systemd --user on Linux / WSL).")
app.add_typer(service_app, name="service")


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8010) -> None:
    """Run the FastAPI web server, REST API, RSS feeds & built-in daily autopilot scheduler."""
    import uvicorn

    uvicorn.run("opportunity_radar.api.main:app", host=host, port=port, reload=False)


@app.command("open")
def open_cmd(
    port: int = typer.Option(0, "--port", "-p", help="Local port (default: RADAR_PORT or 8010)"),
    host: str = typer.Option(launcher.DEFAULT_HOST, "--host", help="Bind host"),
    timeout: float = typer.Option(30.0, "--timeout", help="Seconds to wait for the server to become ready"),
    no_browser: bool = typer.Option(False, "--no-browser", help="Only start the server and print the URL"),
) -> None:
    """Start the dashboard in the background if needed, then open it in the browser."""
    res = launcher.open_dashboard(
        host=host, port=port or None, timeout=timeout, launch_browser=not no_browser
    )
    status = res["status"]
    label = f"机会雷达 {res['version']}" if res.get("version") else "机会雷达"
    if status == "already_running":
        print(f"{label} 已在运行：{res['url']}")
        return
    if status == "started":
        print(f"{label} 已启动（{res.get('via')}）：{res['url']}")
        return
    if status == "port_busy":
        print(
            f"端口 {res['port']} 已被其他程序占用。可用 --port 或设置 RADAR_PORT 换一个端口。",
            file=sys.stderr,
        )
        raise typer.Exit(code=1)
    print(f"机会雷达启动失败：{res.get('detail', '')}", file=sys.stderr)
    if res.get("log"):
        print(f"日志：{res['log']}", file=sys.stderr)
    raise typer.Exit(code=1)


@service_app.command("install")
def service_install(
    port: int = typer.Option(0, "--port", "-p", help="Local port (default: RADAR_PORT or 8010)"),
    host: str = typer.Option(launcher.DEFAULT_HOST, "--host", help="Bind host"),
    shortcut: bool = typer.Option(False, "--shortcut", help="Also create a Windows desktop shortcut (WSL only)"),
    shortcut_name: str = typer.Option(launcher.SHORTCUT_NAME, "--shortcut-name", help="Desktop shortcut file name"),
) -> None:
    """Install or refresh the systemd user service and start it now."""
    try:
        res = launcher.install_service(host=host, port=port or None)
    except launcher.LauncherError as exc:
        print(str(exc), file=sys.stderr)
        raise typer.Exit(code=1) from exc
    print(f"系统服务已安装：{res['unit_path']}")
    if res["ok"]:
        version = (res.get("health") or {}).get("version") or ""
        print(f"服务已启动：{res['url']}" + (f"（机会雷达 {version}）" if version else ""))
        if res.get("linger"):
            print("已开启 linger：WSL 或系统启动后服务会自动运行。")
    else:
        print(
            f"服务已安装但 {res['url']} 未就绪，请检查：systemctl --user status {launcher.SERVICE_NAME}",
            file=sys.stderr,
        )
    if shortcut:
        result = launcher.create_desktop_shortcut(name=shortcut_name)
        if result.get("ok"):
            print(f"已创建桌面快捷方式：{result.get('path')}")
        else:
            print(f"未能创建桌面快捷方式：{result.get('detail', '')}", file=sys.stderr)
    if not res["ok"]:
        raise typer.Exit(code=1)


@service_app.command("uninstall")
def service_uninstall() -> None:
    """Stop the systemd user service and remove its unit file."""
    result = launcher.uninstall_service()
    print(f"已移除系统服务：{result['unit_path']}" if result["removed"] else "当前没有安装系统服务。")


@service_app.command("status")
def service_status_cmd(
    port: int = typer.Option(0, "--port", "-p", help="Local port (default: RADAR_PORT or 8010)"),
    host: str = typer.Option(launcher.DEFAULT_HOST, "--host", help="Bind host"),
) -> None:
    """Show systemd unit state and the live health check."""
    print(json.dumps(launcher.service_status(host=host, port=port or None), ensure_ascii=False, indent=2))


@app.command()
def mcp() -> None:
    """Start the native MCP (Model Context Protocol) JSON-RPC 2.0 stdio server."""
    run_mcp_stdio_server()


@app.command()
def setup(
    bundle: list[str] = typer.Option(None, "--bundle", "-b", help="Regional starter bundle ID(s) (repeatable; run `opp-radar bundles` to list)"),  # noqa: B008
    track: list[str] = typer.Option(None, "--track", "-t", help="Track filter(s): astronomy | physics | cs | ai | career"),  # noqa: B008
    pack: list[str] = typer.Option(None, "--pack", "-p", help="Source pack(s) to install"),  # noqa: B008
    region: str = typer.Option("", "--region", help="global | overseas_only | china_only (optional when --bundle is set)"),
    focus: str = typer.Option("", "--focus", help="Focus topic description"),
    radar_name: str = typer.Option("", "--name", help="Display name in top bar"),
    replace: bool = typer.Option(False, "--replace", help="Replace existing non-clip sources when applying --bundle"),
    demo: bool = typer.Option(False, "--demo", help="Seed 6 offline demo opportunities"),
    do_sync: bool = typer.Option(False, "--sync", help="Run initial source sync immediately"),
) -> None:
    """One-command headless bootstrap for users and AI agents."""
    init_db()
    with SessionLocal() as session:
        bundle_res = None
        selected_bundles = [b.strip().lower() for b in (bundle or []) if b.strip()]
        if selected_bundles:
            if all(b in VALID_REGION_IDS for b in selected_bundles):
                bundle_res = compose_starter_bundle(
                    session,
                    regions=selected_bundles,
                    tracks=list(track or []) or None,
                    include_global_hubs=True,
                    apply_profile=True,
                    replace_existing=replace,
                )
            else:
                bundle_res = apply_starter_bundle(
                    session,
                    selected_bundles[0],
                    tracks=list(track or []) or None,
                    apply_profile=True,
                    replace_existing=replace,
                )

        patch: dict[str, object] = {"wizard_completed": True}
        if region:
            patch["region_mode"] = region
        elif not selected_bundles:
            patch["region_mode"] = "global"
        if focus:
            patch["focus_topic"] = focus
        if radar_name:
            patch["radar_name"] = radar_name
        update_profile(session, patch)

        applied = []
        for pname in pack or []:
            res = apply_source_pack(session, pname, lifecycle_status="ACTIVE")
            applied.append({"pack": pname, **res})
        demo_res = seed_demo_opportunities(session) if demo else None
        sync_res = None
        if do_sync and (applied or bundle_res):
            s = run_sync(session)
            sync_res = {"fetched": s.fetched, "inserted": s.inserted, "failed": s.failed}
    print(
        json.dumps(
            {
                "ok": True,
                "bundle": bundle_res,
                "region": region or (bundle_res["region_mode"] if bundle_res else "global"),
                "applied_packs": applied,
                "demo": demo_res,
                "sync": sync_res,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


@app.command()
def sync(source: str | None = None) -> None:
    """Sync active sources, or one source slug."""
    init_db()
    with SessionLocal() as session:
        summary = run_sync(session, source_slug=source)
    print(
        f"sync: fetched={summary.fetched} inserted={summary.inserted} "
        f"updated={summary.updated} deduped={summary.deduped} failed={summary.failed}"
    )
    for result in summary.results:
        print(
            f"  {result.slug}: {result.status} fetched={result.fetched} "
            f"inserted={result.inserted} {result.error or ''}"
        )


@app.command()
def search(
    query: str = typer.Argument("", help="Search keyword (Chinese or English)"),
    category: str = typer.Option("", "--category", "-c", help="Filter by category"),
    subfield: str = typer.Option("", "--subfield", "-s", help="Filter by arXiv subfield (e.g. astro-ph.CO)"),
    min_match: int = typer.Option(0, "--min-match", help="Minimum match score 0-100"),
    hot_only: bool = typer.Option(False, "--hot", help="Only show L3_hot items"),
    limit: int = typer.Option(15, "--limit", "-n"),
    as_json: bool = typer.Option(False, "--json", help="Output machine-readable JSON"),
) -> None:
    """Search local opportunities from the terminal."""
    init_db()
    with SessionLocal() as session:
        res = _search_opps(
            session,
            {
                "query": query,
                "category": category,
                "subfield": subfield,
                "min_match": min_match,
                "hot_only": hot_only,
                "limit": limit,
            },
        )
    if as_json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return
    print(f"Matched {res['total_matched']} opportunities (showing {len(res['items'])}):")
    for it in res["items"]:
        hot = "🔥" if it["heat_tier"] == "L3_hot" else "  "
        print(
            f"{hot} #{it['id']:<4} [{it['match_score']:>3}%] {it['title'][:46]:<46} "
            f"| {it['subfield_label'] or it['category']} | {it['location']} | 截止:{it['deadline']}"
        )


@app.command("daily-report")
def daily_report_cmd(
    generate: bool = typer.Option(False, "--generate", "-g", help="Generate a fresh AI daily report"),
    push: bool = typer.Option(False, "--push", help="Push the report to configured channel"),
    as_json: bool = typer.Option(False, "--json", help="Output JSON instead of Markdown"),
) -> None:
    """View or generate today's AI Daily Intelligence Report & Source Audit."""
    init_db()
    with SessionLocal() as session:
        rep = (
            generate_daily_report(session, use_llm=True, push=push)
            if (generate or push)
            else (get_latest_daily_report(session) or generate_daily_report(session, use_llm=True, push=False))
        )
    if as_json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(rep.get("markdown") or rep.get("summary") or "")


@app.command()
def autopilot(push: bool = typer.Option(True, "--push/--no-push", help="Push report after cycle")) -> None:
    """Run one full autopilot cycle (sync -> enrich -> daily report -> push)."""
    init_db()
    with SessionLocal() as session:
        res = run_autopilot_cycle(session, force_push=push)
    print(json.dumps(res, ensure_ascii=False, indent=2))


@app.command()
def notify(test: bool = typer.Option(False, "--test", help="Send a connectivity test message")) -> None:
    """Test or push today's digest to the configured notification channel."""
    init_db()
    with SessionLocal() as session:
        res = send_test_notification(session) if test else send_digest_notification(session)
    print(json.dumps(res, ensure_ascii=False, indent=2))


@app.command()
def doctor(repair: bool = typer.Option(False, "--repair", help="Auto-backup and run 1-click self-heal")) -> None:
    """Inspect SQLite integrity, source errors & noise, and optionally self-heal."""
    init_db()
    with SessionLocal() as session:
        res = run_system_self_heal(session) if repair else get_system_health(session)
    print(json.dumps(res, ensure_ascii=False, indent=2))


@app.command()
def backup(tag: str = "cli") -> None:
    """Create a WAL-safe hot SQLite backup snapshot."""
    init_db()
    print(json.dumps(create_db_backup(tag), ensure_ascii=False, indent=2))


@app.command("bundles")
def bundles_cmd() -> None:
    """List all 12 regional starter bundles and 5 tracks."""
    print("=== 12 全球地区推荐来源组合 (支持 -b 多选组合) ===")
    for b in list_starter_bundles():
        print(
            f"  {b['id']:16} — {b['emoji']} {b['title']:<14} [{b['group']}] "
            f"({b['total_sources_count']} 区域源, region={b['region_mode']})"
        )
    print("\n=== 5 大核心赛道 (支持 -t 叠加筛选) ===")
    for t in TRACK_DEFS:
        print(f"  {t['id']:12} — {t['emoji']} {t['label']}：{t['desc']}")


@app.command("packs")
def packs_cmd() -> None:
    """List available curated source packs."""
    for pack in list_source_packs():
        print(f"{pack['name']:28} — {pack['title']} ({pack['sources_count']} sources)")


@app.command("apply-pack")
def apply_pack_cmd(name: str, status: str = "ACTIVE") -> None:
    """Apply a YAML source pack."""
    init_db()
    with SessionLocal() as session:
        print(apply_source_pack(session, name, lifecycle_status=status))


@app.command()
def sources() -> None:
    """List sources."""
    init_db()
    with SessionLocal() as session:
        rows = session.execute(select(Source).order_by(Source.platform, Source.slug)).scalars().all()
        for src in rows:
            err = f" [ERR: {src.last_error[:40]}]" if src.last_error else ""
            print(f"{src.slug:32} {src.platform:22} {src.lifecycle_status:9} {src.source_type:12}{err}")


@app.command()
def export(output: Path = Path("data/opportunities.json")) -> None:
    """Export active opportunities as a portable JSON file."""
    init_db()
    with SessionLocal() as session:
        rows = session.execute(
            select(Opportunity)
            .join(Source, Source.id == Opportunity.source_id)
            .where(
                Opportunity.active.is_(True),
                Source.enabled.is_(True),
                Source.lifecycle_status.in_(["ACTIVE", "PROBATION"]),
            )
            .order_by(Opportunity.fit_score.desc())
        ).scalars().all()
    data = [
        {
            "id": o.id,
            "title": o.title,
            "zh_title": o.zh_title,
            "url": o.url,
            "apply_url": o.apply_url,
            "platform": o.platform,
            "category": o.category,
            "subfield": o.subfield,
            "subfield_label": o.subfield_label,
            "institution": o.institution,
            "location": o.location,
            "funding": o.funding,
            "deadline": o.deadline,
            "summary": o.summary,
            "fit_score": o.fit_score,
        }
        for o in rows
    ]
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"exported {len(data)} opportunities -> {output}")


@app.command()
def enrich(limit: int = 40, force: bool = False) -> None:
    """Incrementally translate and extract structured fields for active opportunities."""
    init_db()
    with SessionLocal() as session:
        res = enrich_opportunities(session, limit=limit, force=force)
    print(json.dumps(res, ensure_ascii=False, indent=2))


@app.command()
def dedupe() -> None:
    """Merge cross-source duplicate opportunities."""
    init_db()
    with SessionLocal() as session:
        merged = dedupe_existing_opportunities(session)
    print(f"dedupe: merged={merged}")



@app.command("export-mobile")
def export_mobile(
    out: Path = typer.Option(None, "--out", "-o", help="Output directory for static mobile site (index.html + snapshot.json)"),  # noqa: B008
    limit: int = typer.Option(200, "--limit", "-n", help="Max active opportunities to export"),
) -> None:
    """Export a credential-free, offline/cloud-ready static mobile reader (Option C)."""
    init_db()
    with SessionLocal() as session:
        res = export_mobile_static_site(session, out_dir=out, limit=limit)
    print(json.dumps(res, ensure_ascii=False, indent=2))


@app.command("mobile")
def mobile_cli(
    mode: str = typer.Option("", "--mode", "-m", help="readonly | pin_required | local_only"),
    pin: str = typer.Option("", "--pin", help="Set 4-32 character mobile access PIN"),
    clear_pin: bool = typer.Option(False, "--clear-pin", help="Clear existing PIN"),
    public_url: str = typer.Option("", "--public-url", help="Custom Tailscale / Cloudflare HTTPS URL"),
    ticket: bool = typer.Option(False, "--ticket", help="Generate a 10-minute 1-click pairing URL"),
    port: int = typer.Option(8010, "--port", help="Server port"),
) -> None:
    """Configure mobile security gate and print LAN (Option A), Tailscale (Option B), and Snapshot (Option C) endpoints."""
    init_db()
    with SessionLocal() as session:
        patch: dict[str, object] = {}
        if mode:
            patch["remote_mode"] = mode
        if pin:
            patch["pin"] = pin
        if clear_pin:
            patch["clear_pin"] = True
        if public_url:
            patch["custom_public_url"] = public_url
        if patch:
            update_mobile_settings(session, patch)
        info = get_mobile_network_bundle(session, port=port, issue_ticket=ticket)
    # Omit bulky SVG strings in terminal JSON output
    info["option_a_lan"].pop("qr_svg", None)
    info["option_b_tunnel"].pop("qr_svg", None)
    print(json.dumps(info, ensure_ascii=False, indent=2))
