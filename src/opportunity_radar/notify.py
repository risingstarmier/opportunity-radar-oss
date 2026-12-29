from __future__ import annotations

import re
import smtplib
import ssl
from datetime import UTC, datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from html import escape as html_escape
from typing import Any
from urllib.parse import quote, urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

_EMAIL_RE = re.compile(r"^[^@\s\r\n<>]+@[^@\s\r\n<>]+\.[^@\s\r\n<>]+$")
_TG_TOKEN_RE = re.compile(r"^[0-9A-Za-z_:-]{15,120}$")


def _clean_header_value(raw: str, max_len: int = 160) -> str:
    return re.sub(r"[\r\n\x00]+", " ", (raw or "")).strip()[:max_len]


def _validate_email_addr(raw: str, field_name: str) -> str:
    val = (raw or "").strip()
    if not val:
        return ""
    if any(ch in val for ch in ("\r", "\n", "\x00")) or not _EMAIL_RE.match(val):
        raise ValueError(f"{field_name} 格式不合法，请输入标准邮箱地址")
    return val[:160]

from .advisor import compute_profile_match
from .heat import compute_opportunity_heat
from .http import validate_public_url, validate_url_syntax_and_host
from .memory import get_memory
from .models import AppSetting, Opportunity, Source
from .normalization import matches_region_policy
from .settings import get_profile, mask_api_key

NOTIFY_CHANNELS: dict[str, dict[str, str]] = {
    "none": {
        "label": "暂不启用",
        "group": "off",
        "desc": "仅在本地网页、RSS 与日历查看，不主动对外推送",
    },
    "email": {
        "label": "邮件日报 (Email / SMTP)",
        "group": "universal",
        "desc": "全球 100% 通用：Gmail / Outlook / QQ / 163 / iCloud 精美 HTML 每日简报",
    },
    "ntfy": {
        "label": "ntfy.sh（零注册手机推送）",
        "group": "universal",
        "desc": "iOS/Android/桌面装 ntfy App 填一个主题 URL，无需账号与 Token 3 秒连通",
    },
    "bark": {
        "label": "Bark（iPhone 极速推送）",
        "group": "universal",
        "desc": "填入 https://api.day.app/你的Key，秒推苹果手机通知栏（支持自建）",
    },
    "discord": {
        "label": "Discord Webhook",
        "group": "global",
        "desc": "频道设置 → 整合 → Webhook，发送精美富文本卡片",
    },
    "slack": {
        "label": "Slack Webhook",
        "group": "global",
        "desc": "Slack App → Incoming Webhooks，推送结构化 Markdown 简报",
    },
    "telegram": {
        "label": "Telegram Bot",
        "group": "global",
        "desc": "通过 @BotFather 获取 Bot Token，并填写你的 Chat ID",
    },
    "feishu": {
        "label": "飞书群机器人",
        "group": "china",
        "desc": "飞书群设置 → 群机器人 → 自定义机器人 Webhook（互动卡片）",
    },
    "dingtalk": {
        "label": "钉钉群机器人",
        "group": "china",
        "desc": "钉钉群设置 → 智能群助手 → 自定义机器人（安全关键词建议加「机会雷达」）",
    },
    "wecom": {
        "label": "企业微信群机器人",
        "group": "china",
        "desc": "企业微信群 → 群机器人 → 添加机器人，复制 Webhook 地址",
    },
    "webhook": {
        "label": "通用 Webhook (JSON)",
        "group": "dev",
        "desc": "无缝对接 n8n、Zapier、Make、Server酱、PushPlus 或自建服务",
    },
}

WEBHOOK_CHANNELS = frozenset({"feishu", "dingtalk", "wecom", "discord", "slack", "ntfy", "bark", "webhook"})

DEFAULT_NOTIFY: dict[str, Any] = {
    "channel": "none",
    "webhook_url": "",
    "telegram_bot_token": "",
    "telegram_chat_id": "",
    "smtp_host": "",
    "smtp_port": 465,
    "smtp_user": "",
    "smtp_password": "",
    "email_to": "",
    "urgent_days": 14,
    "min_match_score": 70,
    "include_hot_only": False,
    "autopilot_enabled": False,
    "autopilot_time": "08:00",
    "autopilot_sync": True,
    "autopilot_enrich": True,
    "autopilot_push": True,
    "last_autopilot_date": "",
    "last_attempt_date": "",
    "last_autopilot_summary": "",
    "last_sent_at": "",
    "last_status": "",
}


def _mask_url(url: str) -> str:
    clean = (url or "").strip()
    if not clean:
        return ""
    sp = urlsplit(clean)
    tail = (sp.path + (f"?{sp.query}" if sp.query else "")).strip()
    if len(tail) <= 12:
        return f"{sp.scheme}://{sp.netloc}/••••"
    return f"{sp.scheme}://{sp.netloc}{tail[:10]}••••{tail[-4:]}"


def _valid_hhmm(raw: str) -> str:
    s = (raw or "").strip()
    if len(s) == 5 and s[2] == ":" and s[:2].isdigit() and s[3:].isdigit():
        hh, mm = int(s[:2]), int(s[3:])
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return f"{hh:02d}:{mm:02d}"
    return "08:00"


def _read_notify(db: Session) -> dict[str, Any]:
    row = db.get(AppSetting, "notify")
    stored = dict(row.value) if row is not None and isinstance(row.value, dict) else {}
    merged = {**DEFAULT_NOTIFY, **stored}
    if merged["channel"] not in NOTIFY_CHANNELS:
        merged["channel"] = "none"
    try:
        merged["urgent_days"] = max(1, min(60, int(merged.get("urgent_days", 14))))
    except (TypeError, ValueError):
        merged["urgent_days"] = 14
    try:
        merged["min_match_score"] = max(0, min(100, int(merged.get("min_match_score", 70))))
    except (TypeError, ValueError):
        merged["min_match_score"] = 70
    try:
        merged["smtp_port"] = max(1, min(65535, int(merged.get("smtp_port", 465))))
    except (TypeError, ValueError):
        merged["smtp_port"] = 465
    merged["include_hot_only"] = bool(merged.get("include_hot_only", False))
    merged["autopilot_enabled"] = bool(merged.get("autopilot_enabled", False))
    merged["autopilot_time"] = _valid_hhmm(str(merged.get("autopilot_time") or "08:00"))
    merged["autopilot_sync"] = bool(merged.get("autopilot_sync", True))
    merged["autopilot_enrich"] = bool(merged.get("autopilot_enrich", True))
    merged["autopilot_push"] = bool(merged.get("autopilot_push", True))
    return merged


def _write_notify(db: Session, data: dict[str, Any]) -> dict[str, Any]:
    row = db.get(AppSetting, "notify")
    if row is None:
        row = AppSetting(key="notify", value=dict(data), updated_at=datetime.now(UTC))
        db.add(row)
    else:
        row.value = dict(data)
        row.updated_at = datetime.now(UTC)
    db.commit()
    return dict(row.value)


def get_notify_public(db: Session) -> dict[str, Any]:
    raw = _read_notify(db)
    has_webhook = bool(raw.get("webhook_url"))
    has_tg = bool(raw.get("telegram_bot_token") and raw.get("telegram_chat_id"))
    has_email = bool(raw.get("smtp_host") and raw.get("smtp_user") and raw.get("smtp_password") and raw.get("email_to"))
    configured = (
        (raw["channel"] in WEBHOOK_CHANNELS and has_webhook)
        or (raw["channel"] == "telegram" and has_tg)
        or (raw["channel"] == "email" and has_email)
    )
    return {
        "channel": raw["channel"],
        "configured": configured,
        "webhook_url_masked": _mask_url(str(raw.get("webhook_url") or "")),
        "has_webhook_url": has_webhook,
        "telegram_token_masked": mask_api_key(str(raw.get("telegram_bot_token") or "")),
        "has_telegram_token": bool(raw.get("telegram_bot_token")),
        "telegram_chat_id": str(raw.get("telegram_chat_id") or ""),
        "smtp_host": str(raw.get("smtp_host") or ""),
        "smtp_port": int(raw.get("smtp_port") or 465),
        "smtp_user": str(raw.get("smtp_user") or ""),
        "smtp_password_masked": mask_api_key(str(raw.get("smtp_password") or "")),
        "has_smtp_password": bool(raw.get("smtp_password")),
        "email_to": str(raw.get("email_to") or ""),
        "urgent_days": raw["urgent_days"],
        "min_match_score": raw["min_match_score"],
        "include_hot_only": raw["include_hot_only"],
        "autopilot_enabled": raw["autopilot_enabled"],
        "autopilot_time": raw["autopilot_time"],
        "autopilot_sync": raw["autopilot_sync"],
        "autopilot_enrich": raw["autopilot_enrich"],
        "autopilot_push": raw["autopilot_push"],
        "last_attempt_date": str(raw.get("last_attempt_date") or ""),
        "last_autopilot_date": str(raw.get("last_autopilot_date") or ""),
        "last_autopilot_summary": str(raw.get("last_autopilot_summary") or ""),
        "last_sent_at": str(raw.get("last_sent_at") or ""),
        "last_status": str(raw.get("last_status") or ""),
        "channels": NOTIFY_CHANNELS,
    }


def update_notify_settings(db: Session, patch: dict[str, Any]) -> dict[str, Any]:
    current = _read_notify(db)
    old_channel = current["channel"]
    old_mail = (current["smtp_host"], current["smtp_user"])
    if "channel" in patch and patch["channel"] is not None:
        ch = str(patch["channel"]).strip().lower()
        if ch not in NOTIFY_CHANNELS:
            raise ValueError(f"不支持的推送通道：{ch}")
        current["channel"] = ch
        if ch != old_channel and not patch.get("webhook_url") and ch in WEBHOOK_CHANNELS:
            current["webhook_url"] = ""
    if patch.get("clear_secret"):
        current["webhook_url"] = ""
        current["telegram_bot_token"] = ""
        current["smtp_password"] = ""
    if "webhook_url" in patch and patch["webhook_url"] is not None:
        wu = str(patch["webhook_url"]).strip()
        if wu and "••••" not in wu:
            validate_url_syntax_and_host(wu, allow_local=False)
            current["webhook_url"] = wu
        elif not wu:
            current["webhook_url"] = ""
    if "telegram_bot_token" in patch and patch["telegram_bot_token"] is not None:
        tok = str(patch["telegram_bot_token"]).strip()
        if tok and "••••" not in tok:
            if not _TG_TOKEN_RE.match(tok):
                raise ValueError("Telegram Bot Token 格式不合法（请直接粘贴 @BotFather 给出的 Token）")
            current["telegram_bot_token"] = tok
        elif not tok:
            current["telegram_bot_token"] = ""
    if "telegram_chat_id" in patch and patch["telegram_chat_id"] is not None:
        current["telegram_chat_id"] = _clean_header_value(str(patch["telegram_chat_id"]), 80)
    if "smtp_host" in patch and patch["smtp_host"] is not None:
        host = str(patch["smtp_host"]).strip()[:120]
        if host:
            validate_url_syntax_and_host(f"https://{host}", allow_local=False)
        current["smtp_host"] = host
    if "smtp_port" in patch and patch["smtp_port"] is not None:
        current["smtp_port"] = max(1, min(65535, int(patch["smtp_port"])))
    if "smtp_user" in patch and patch["smtp_user"] is not None:
        current["smtp_user"] = _validate_email_addr(str(patch["smtp_user"]), "发件人邮箱")
    if old_mail != (current["smtp_host"], current["smtp_user"]):
        current["smtp_password"] = ""
    if "smtp_password" in patch and patch["smtp_password"] is not None:
        pw = str(patch["smtp_password"]).strip()
        if pw and "••••" not in pw:
            current["smtp_password"] = pw
        elif not pw:
            current["smtp_password"] = ""
    if "email_to" in patch and patch["email_to"] is not None:
        current["email_to"] = _validate_email_addr(str(patch["email_to"]), "收件邮箱")
    if "urgent_days" in patch and patch["urgent_days"] is not None:
        current["urgent_days"] = max(1, min(60, int(patch["urgent_days"])))
    if "min_match_score" in patch and patch["min_match_score"] is not None:
        current["min_match_score"] = max(0, min(100, int(patch["min_match_score"])))
    if "include_hot_only" in patch and patch["include_hot_only"] is not None:
        current["include_hot_only"] = bool(patch["include_hot_only"])
    if "autopilot_enabled" in patch and patch["autopilot_enabled"] is not None:
        current["autopilot_enabled"] = bool(patch["autopilot_enabled"])
    if "autopilot_time" in patch and patch["autopilot_time"] is not None:
        current["autopilot_time"] = _valid_hhmm(str(patch["autopilot_time"]))
    for bf in ("autopilot_sync", "autopilot_enrich", "autopilot_push"):
        if bf in patch and patch[bf] is not None:
            current[bf] = bool(patch[bf])
    _write_notify(db, current)
    return get_notify_public(db)


def build_digest_payload(db: Session, *, urgent_days: int | None = None) -> dict[str, Any]:
    profile = get_profile(db)
    memory = get_memory(db)
    cfg = _read_notify(db)
    udays = urgent_days if urgent_days is not None else int(cfg["urgent_days"])
    min_score = int(cfg["min_match_score"])
    hot_only = bool(cfg["include_hot_only"])

    rows = db.execute(
        select(Opportunity)
        .join(Source, Source.id == Opportunity.source_id)
        .where(
            Opportunity.active.is_(True),
            Opportunity.user_status != "hidden",
            Opportunity.fit_label != "irrelevant",
            Source.enabled.is_(True),
            Source.lifecycle_status.in_(["ACTIVE", "PROBATION"]),
        )
    ).scalars().all()

    region_mode = str(profile.get("region_mode") or "global")
    exclude_regions = list(profile.get("exclude_regions") or [])
    now_date = datetime.now(UTC).date()

    scored: list[dict[str, Any]] = []
    urgent_items: list[dict[str, Any]] = []
    hot_count = 0

    for opp in rows:
        blob = f"{opp.zh_title or ''} {opp.title or ''} {opp.institution or ''} {opp.location or ''}"
        if not matches_region_policy(text_blob=blob, region_mode=region_mode, exclude_regions=exclude_regions):
            continue
        ms, _ = compute_profile_match(opp, profile, memory=memory)
        hs, ht, _sc, _hr = compute_opportunity_heat(opp, match_score=ms)
        if ht == "L3_hot":
            hot_count += 1
        days_left: int | None = None
        if opp.deadline and len(opp.deadline) >= 10:
            try:
                d_obj = datetime.strptime(opp.deadline[:10], "%Y-%m-%d").date()
                days_left = (d_obj - now_date).days
            except ValueError:
                days_left = None
        item = {
            "id": opp.id,
            "title": (opp.zh_title or opp.title or "")[:120],
            "institution": opp.institution or "官方机构",
            "location": opp.location or "待确认",
            "subfield_label": opp.subfield_label or "",
            "funding": (opp.funding or "见官网")[:60],
            "deadline": opp.deadline or "见官网",
            "days_left": days_left,
            "match_score": ms,
            "heat_score": hs,
            "heat_tier": ht,
            "url": opp.apply_url or opp.url,
        }
        if days_left is not None and 0 <= days_left <= udays:
            urgent_items.append(item)
        if hot_only and ht != "L3_hot":
            continue
        if ms >= min_score or ht == "L3_hot":
            scored.append(item)

    scored.sort(key=lambda x: (x["match_score"], x["heat_score"]), reverse=True)
    urgent_items.sort(key=lambda x: (x["days_left"] if x["days_left"] is not None else 999, -x["match_score"]))

    top_items = scored[:5]
    if not top_items and rows:
        fallback: list[dict[str, Any]] = []
        for opp in rows[:30]:
            ms, _ = compute_profile_match(opp, profile, memory=memory)
            fallback.append(
                {
                    "id": opp.id,
                    "title": (opp.zh_title or opp.title or "")[:120],
                    "institution": opp.institution or "官方机构",
                    "location": opp.location or "待确认",
                    "subfield_label": opp.subfield_label or "",
                    "funding": (opp.funding or "见官网")[:60],
                    "deadline": opp.deadline or "见官网",
                    "days_left": None,
                    "match_score": ms,
                    "heat_score": int(opp.heat_score or 50),
                    "heat_tier": opp.heat_tier or "L1_cold",
                    "url": opp.apply_url or opp.url,
                }
            )
        fallback.sort(key=lambda x: x["match_score"], reverse=True)
        top_items = fallback[:3]

    radar_name = profile.get("radar_name") or "机会雷达"
    title = f"【机会雷达 · {radar_name}】精选简报与截止提醒"
    md_lines = [
        f"**{title}**",
        f"当前有效机会 {len(rows)} 条 · 高热核信号 {hot_count} 条 · {udays} 天内紧迫截止 {len(urgent_items)} 条",
        "",
    ]
    if urgent_items:
        md_lines.append(f"**即将截止（≤{udays} 天）**")
        for u in urgent_items[:5]:
            md_lines.append(
                f"- **剩 {u['days_left']} 天**｜{u['title']}（{u['institution']} · {u['location']}）— [官网直达]({u['url']})"
            )
        md_lines.append("")

    if top_items:
        md_lines.append("**为你精选高匹配机会**")
        for idx, it in enumerate(top_items, 1):
            hot_badge = "🔥 " if it["heat_tier"] == "L3_hot" else ""
            sf = f" · {it['subfield_label']}" if it.get("subfield_label") else ""
            md_lines.append(
                f"{idx}. {hot_badge}**{it['title']}**（匹配 {it['match_score']}%{sf} · {it['location']} · 资助：{it['funding']} · 截止：{it['deadline']}）— [查看]({it['url']})"
            )
    else:
        md_lines.append("当前库内暂无符合条件的机会，请打开本地雷达点击「刷新信源」。")

    return {
        "title": title,
        "markdown": "\n".join(md_lines),
        "urgent_count": len(urgent_items),
        "hot_count": hot_count,
        "top_items": top_items,
        "urgent_items": urgent_items[:5],
        "generated_at": datetime.now(UTC).isoformat(),
    }


def _markdown_to_apple_email_html(title: str, markdown: str) -> str:
    """Render clean Apple-newsletter HTML email from Markdown digest (zero external deps)."""
    lines_html: list[str] = []
    for raw_ln in (markdown or "").splitlines():
        ln = html_escape(raw_ln.strip())
        if not ln:
            lines_html.append("<div style='height:8px'></div>")
            continue
        if ln.startswith(("### ", "## ")):
            lines_html.append(
                f"<h3 style='margin:14px 0 6px;font-size:15px;color:#1d1d1f'>{ln.lstrip('# ').strip()}</h3>"
            )
            continue
        # Basic bold **text** -> <strong>
        import re as _re

        ln = _re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", ln)
        ln = _re.sub(
            r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
            r"<a href='\2' style='color:#0071e3;text-decoration:none;font-weight:600'>\1</a>",
            ln,
        )
        if ln.startswith("- "):
            lines_html.append(f"<div style='margin:4px 0 4px 10px;line-height:1.6'>• {ln[2:]}</div>")
        else:
            lines_html.append(f"<div style='margin:4px 0;line-height:1.65'>{ln}</div>")

    return (
        "<!doctype html><html><body style='margin:0;padding:24px;background:#f5f5f7;"
        "font-family:-apple-system,BlinkMacSystemFont,Segoe UI,PingFang SC,sans-serif;color:#1d1d1f'>"
        "<div style='max-width:640px;margin:0 auto;background:#ffffff;border-radius:18px;"
        "padding:26px 28px;border:1px solid #e5e5ea'>"
        f"<div style='font-size:11px;font-weight:700;letter-spacing:0.06em;color:#0071e3;margin-bottom:6px'>OPPORTUNITY RADAR · DAILY INTELLIGENCE</div>"
        f"<h2 style='margin:0 0 14px;font-size:20px;line-height:1.35'>{html_escape(title)}</h2>"
        f"<div style='font-size:14px;color:#3a3a3c'>{''.join(lines_html)}</div>"
        "<hr style='border:none;border-top:1px solid #e5e5ea;margin:18px 0 12px'/>"
        "<div style='font-size:12px;color:#86868b'>由本地 Opportunity Radar 机会雷达自动生成与推送（所有密钥均仅存本地）。</div>"
        "</div></body></html>"
    )


def _dispatch_email(
    *,
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_password: str,
    email_to: str,
    title: str,
    markdown: str,
) -> tuple[bool, str]:
    if not (smtp_host and smtp_user and smtp_password and email_to):
        raise ValueError("请填写完整的 SMTP 服务器、发件账号、授权码/密码与收件邮箱")
    validate_public_url(f"https://{smtp_host}")
    safe_user = _validate_email_addr(smtp_user, "发件人邮箱")
    safe_to = _validate_email_addr(email_to, "收件邮箱")
    safe_subject = _clean_header_value(title, 140)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = safe_subject
    msg["From"] = safe_user
    msg["To"] = safe_to
    msg.attach(MIMEText(markdown, "plain", "utf-8"))
    msg.attach(MIMEText(_markdown_to_apple_email_html(safe_subject, markdown), "html", "utf-8"))

    ctx = ssl.create_default_context()
    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15, context=ctx) as server:
            server.login(safe_user, smtp_password)
            server.sendmail(safe_user, [safe_to], msg.as_string())
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.ehlo()
            server.starttls(context=ctx)
            server.login(safe_user, smtp_password)
            server.sendmail(safe_user, [safe_to], msg.as_string())
    return True, f"已成功发送邮件日报至 {safe_to}"


def _dispatch_to_channel(
    *,
    channel: str,
    webhook_url: str = "",
    telegram_bot_token: str = "",
    telegram_chat_id: str = "",
    smtp_host: str = "",
    smtp_port: int = 465,
    smtp_user: str = "",
    smtp_password: str = "",
    email_to: str = "",
    title: str,
    markdown: str,
    extra_json: dict[str, Any] | None = None,
) -> tuple[bool, str]:
    if channel == "none":
        raise ValueError("尚未选择推送通道，请先选择邮件 / ntfy / Bark / Discord / Slack / Telegram / 飞书 / 钉钉 / 企业微信 / Webhook")

    if channel == "email":
        return _dispatch_email(
            smtp_host=smtp_host,
            smtp_port=smtp_port,
            smtp_user=smtp_user,
            smtp_password=smtp_password,
            email_to=email_to,
            title=title,
            markdown=markdown,
        )

    if channel == "ntfy":
        if not webhook_url:
            raise ValueError("请填写 ntfy 主题 URL（例如 https://ntfy.sh/你的专属随机主题名）")
        validate_public_url(webhook_url)
        with httpx.Client(timeout=12.0, follow_redirects=False) as client:
            resp = client.post(
                webhook_url,
                content=markdown[:3500].encode("utf-8"),
                headers={
                    "Title": quote(title[:100], safe=" -_:.,/()"),
                    "Markdown": "yes",
                    "Tags": "satellite,sparkles",
                },
            )
        if resp.status_code >= 400:
            raise RuntimeError(f"ntfy 返回 HTTP {resp.status_code}：{resp.text[:160]}")
        return True, f"已成功推送到 ntfy 手机/桌面通知（HTTP {resp.status_code}）"

    if channel == "bark":
        if not webhook_url:
            raise ValueError("请填写 Bark 推送地址（例如 https://api.day.app/你的DeviceKey）")
        validate_public_url(webhook_url)
        body = {
            "title": title[:100],
            "body": markdown.replace("**", "")[:2400],
            "group": "OpportunityRadar",
        }
        with httpx.Client(timeout=12.0, follow_redirects=False) as client:
            resp = client.post(webhook_url, json=body)
        if resp.status_code >= 400:
            raise RuntimeError(f"Bark 返回 HTTP {resp.status_code}：{resp.text[:160]}")
        return True, f"已成功推送到 Bark iOS 通知（HTTP {resp.status_code}）"

    if channel in WEBHOOK_CHANNELS:
        if not webhook_url:
            raise ValueError("请先填写 Webhook 地址")
        validate_public_url(webhook_url)

        if channel == "feishu":
            body = {
                "msg_type": "interactive",
                "card": {
                    "header": {
                        "title": {"tag": "plain_text", "content": title[:100]},
                        "template": "blue",
                    },
                    "elements": [{"tag": "markdown", "content": markdown[:3500]}],
                },
            }
        elif channel == "dingtalk":
            body = {
                "msg_type": "markdown",
                "markdown": {"title": title[:100], "text": markdown[:3500]},
            }
        elif channel == "wecom":
            body = {
                "msg_type": "markdown",
                "markdown": {"content": f"### {title[:90]}\n{markdown[:3400]}"},
            }
        elif channel == "discord":
            body = {
                "username": "Opportunity Radar",
                "embeds": [
                    {
                        "title": title[:240],
                        "description": markdown[:3800],
                        "color": 0x0071E3,
                    }
                ],
            }
        elif channel == "slack":
            body = {
                "text": title[:140],
                "blocks": [
                    {"type": "header", "text": {"type": "plain_text", "text": title[:140]}},
                    {"type": "section", "text": {"type": "mrkdwn", "text": markdown[:2900]}},
                ],
            }
        else:
            body = {
                "title": title,
                "markdown": markdown,
                **(extra_json or {}),
            }

        with httpx.Client(timeout=12.0, follow_redirects=False) as client:
            resp = client.post(webhook_url, json=body)
        if resp.status_code >= 400:
            raise RuntimeError(f"推送接口返回 HTTP {resp.status_code}：{resp.text[:160]}")
        return True, f"已成功推送到 {NOTIFY_CHANNELS[channel]['label']}（HTTP {resp.status_code}）"

    if channel == "telegram":
        if not telegram_bot_token or not telegram_chat_id:
            raise ValueError("请先填写 Telegram Bot Token 和 Chat ID")
        if not _TG_TOKEN_RE.match(telegram_bot_token):
            raise ValueError("Telegram Bot Token 格式不合法")
        tg_url = f"https://api.telegram.org/bot{telegram_bot_token}/sendMessage"
        safe_html = f"<b>{html_escape(title)}</b>\n\n{html_escape(markdown[:3600])}"
        with httpx.Client(timeout=12.0, follow_redirects=False) as client:
            resp = client.post(
                tg_url,
                json={
                    "chat_id": telegram_chat_id,
                    "text": safe_html,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
            )
        if resp.status_code >= 400:
            raise RuntimeError(f"Telegram API 返回 HTTP {resp.status_code}：{resp.text[:160]}")
        return True, "已成功推送到 Telegram Bot"

    raise ValueError(f"未知通道：{channel}")


def send_custom_markdown(
    db: Session,
    *,
    title: str,
    markdown: str,
    extra_json: dict[str, Any] | None = None,
) -> dict[str, Any]:
    saved = _read_notify(db)
    ok, msg = _dispatch_to_channel(
        channel=str(saved["channel"]),
        webhook_url=str(saved["webhook_url"]),
        telegram_bot_token=str(saved["telegram_bot_token"]),
        telegram_chat_id=str(saved["telegram_chat_id"]),
        smtp_host=str(saved["smtp_host"]),
        smtp_port=int(saved["smtp_port"]),
        smtp_user=str(saved["smtp_user"]),
        smtp_password=str(saved["smtp_password"]),
        email_to=str(saved["email_to"]),
        title=title,
        markdown=markdown,
        extra_json=extra_json,
    )
    saved["last_sent_at"] = datetime.now(UTC).isoformat()
    saved["last_status"] = msg
    _write_notify(db, saved)
    return {"ok": ok, "message": msg}


def send_test_notification(db: Session, override: dict[str, Any] | None = None) -> dict[str, Any]:
    saved = _read_notify(db)
    ov = override or {}
    channel = str(ov.get("channel") or saved["channel"]).strip().lower()
    same_ch = channel == saved["channel"]
    raw_wu = str(ov.get("webhook_url") or "").strip()
    webhook_url = raw_wu if (raw_wu and "••••" not in raw_wu) else (str(saved["webhook_url"]) if same_ch else "")
    raw_tok = str(ov.get("telegram_bot_token") or "").strip()
    tg_token = raw_tok if (raw_tok and "••••" not in raw_tok) else (str(saved["telegram_bot_token"]) if same_ch else "")
    tg_chat = str(ov.get("telegram_chat_id") or saved["telegram_chat_id"]).strip()
    smtp_host = str(ov.get("smtp_host") or saved["smtp_host"]).strip()
    smtp_port = int(ov.get("smtp_port") or saved["smtp_port"] or 465)
    smtp_user = str(ov.get("smtp_user") or saved["smtp_user"]).strip()
    raw_pw = str(ov.get("smtp_password") or "").strip()
    same_mail = (smtp_host, smtp_user) == (saved["smtp_host"], saved["smtp_user"])
    smtp_pw = raw_pw if (raw_pw and "••••" not in raw_pw) else (str(saved["smtp_password"]) if same_mail else "")
    email_to = str(ov.get("email_to") or saved["email_to"]).strip()

    title = "机会雷达 · 测试消息"
    md = "收到此消息说明可以连接当前渠道。请回到设置页保存接收方式和早报时间。"

    ok, msg = _dispatch_to_channel(
        channel=channel,
        webhook_url=webhook_url,
        telegram_bot_token=tg_token,
        telegram_chat_id=tg_chat,
        smtp_host=smtp_host,
        smtp_port=smtp_port,
        smtp_user=smtp_user,
        smtp_password=smtp_pw,
        email_to=email_to,
        title=title,
        markdown=md,
    )
    saved["last_sent_at"] = datetime.now(UTC).isoformat()
    saved["last_status"] = msg
    _write_notify(db, saved)
    return {"ok": ok, "message": msg}


def send_digest_notification(db: Session) -> dict[str, Any]:
    digest = build_digest_payload(db)
    res = send_custom_markdown(
        db,
        title=digest["title"],
        markdown=digest["markdown"],
        extra_json={
            "urgent_count": digest["urgent_count"],
            "hot_count": digest["hot_count"],
            "top_items": digest["top_items"],
            "generated_at": digest["generated_at"],
        },
    )
    return {
        "ok": res["ok"],
        "message": res["message"],
        "urgent_count": digest["urgent_count"],
        "pushed_count": len(digest["top_items"]),
    }
