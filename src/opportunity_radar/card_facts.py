"""Facts used by the board, reader and application sheet. Never mutate ingestion records."""

import re

from .card_language import gloss
from .search_policy import PAT, funding_kind, stage_kind

_EVENT = re.compile(r"(?:时间|会期)[:：]\s*(\d{4}-\d\d-\d\d)\s*[~～至—]\s*(\d{4}-\d\d-\d\d)")
_PRICE = re.compile(r"[$€£¥￥]\s*\d|\d[\d,.]*\s*(?:万|元|USD|EUR|CNY|GBP)", re.IGNORECASE)
_DEPARTMENT = re.compile(r"部门[:：]\s*([^|\n]{1,65})(?:\||\n|$)")
_CITY = re.compile(r"^.{2,50},\s*[A-Z]{2}$")
_PLACE = {
    "Valencia, ES": "西班牙 · 瓦伦西亚",
    "Kyoto, JP": "日本 · 京都",
    "Madrid, ES": "西班牙 · 马德里",
    "Online": "线上",
    "Asia": "亚洲",
    "NYC": "纽约",
}


def facts(opp, track, employment, card):
    title = opp.title or ""
    category = opp.category
    summary = opp.summary or ""
    location = (opp.location or "").strip()
    org = (opp.institution or "").strip()
    if org.casefold() == location.casefold() or (not location and _CITY.fullmatch(org)):
        org = ""
    if org.startswith("We Work Remotely"):
        company = re.match(r"^([^:：\n]{1,64})[:：]\s+\S", title)
        org = company[1].strip() if company else "We Work Remotely"
    stage = stage_kind(title, category, employment.get("kind", ""))
    categories = [category]
    label = ""
    if stage == "博士后":
        categories = ["job"]
        label = "博士后"
        if PAT["jointPostdoc"].search(title):
            categories.append("phd")
            label = "博士 / 博士后"
    elif category in {"phd", "master"} and PAT["jointDegree"].search(title) and stage != "实习":
        categories = ["master", "phd"]
        label = "硕士 / 博士"
        card["headline"] = re.sub(r"博士生岗位|博士招生|硕士项目", "硕博项目", card["headline"])
    elif stage == "硕士" and category in {"master", "phd"}:
        categories = ["master"]
        label = "硕士"
    elif stage == "实习" and category in {"job", "phd", "master", "summer_intern"}:
        label = "实习" if track == "employment" else "暑研 / 实习"
        categories = ["summer_intern"]
    elif (
        stage == ""
        and category in {"master", "phd"}
        and (PAT["seniorAcademic"].search(title) or PAT["regularJob"].search(title))
    ):
        categories = ["job"]
    if track == "employment":
        if stage == "实习":
            employment["kind"] = "internship"
        elif employment.get("kind") in {"venture", "project"} and PAT["regularJob"].search(title):
            employment["kind"] = "recruitment"
        if re.search(r"\bfreelanc(?:e|er)\b|自由职业", title, re.IGNORECASE):
            label = "自由职业"
    if stage == "博士后" and "博士后" not in card["headline"]:
        card["headline"] = re.sub("博士生岗位|博士招生|硕士项目", "博士后", card["headline"])

    event = _EVENT.search(summary)
    dept = _DEPARTMENT.search(summary)
    salary = employment.get("salary") or ""
    funding = opp.funding or ""
    directory = "预置目录" in summary or bool(re.search("实时变动|招聘汇总|机会汇总|哨兵", title))
    eligibility = (opp.eligibility or "").strip()
    if re.search(r"^(?:官方 .*直招|详见|面向天文 / |见官网|待确认)", eligibility):
        eligibility = ""
    if stage == "博士后" and re.search("博士合同|博士生|实习", funding):
        funding = ""
    if track == "employment" and not _PRICE.search(funding):
        funding = ""
    if re.search("一线 AI 薪资|全球远程高薪|薪酬摘要|海外远程薪资（详见原文）", salary):
        salary = ""
    if salary and re.search(r"顶配|跳板|哨兵|顶级", salary):
        salary = ""
    slug = getattr(getattr(opp, "source", None), "slug", "")
    if slug == "huggingface-careers-watch" and re.fullmatch(
        r"https://apply\.workable\.com/huggingface/?", getattr(opp, "url", "") or ""
    ):
        directory = True
        card["headline"] = "Hugging Face · 开放岗位与实习"
        employment["kind"] = "recruitment"
        categories = ["job"]
        label = "招聘目录"
    elif slug == "mlh-global-hackathons":
        label = "黑客松"
        employment["kind"] = "project"
        categories = ["competition"]
        split_date = re.split(
            r"\s+(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)\s+\d{1,2}(?:\s*-\s*\d{1,2})?\s*",
            title,
            maxsplit=1,
        )
        raw_name = split_date[0].strip() or title
        after_date = split_date[1].strip() if len(split_date) > 1 else ""
        # MLH titles repeat "<City> , <State> <Event>" before the date and "<City>, <State>, <CC>" after it.
        loc_hint = [p.strip() for p in re.split(r"[,，]", after_date or location) if p.strip()]
        cleaned_mlh = raw_name
        if len(loc_hint) >= 2:
            prefix_re = re.compile(
                r"^" + re.escape(loc_hint[0]) + r"\s*,\s*" + re.escape(loc_hint[1]) + r"\s+",
                re.IGNORECASE,
            )
            cleaned_mlh = prefix_re.sub("", cleaned_mlh).strip()
        if cleaned_mlh == raw_name and " , " in raw_name:
            # Handle street-address prefixes like "Union , 1075 Morris Ave, Union, NJ 07083 KeanUHackThis"
            cleaned_mlh = re.sub(
                r"^[^,]{2,28}\s*,\s*(?:\d{1,5}\s+[^,]{3,40},\s*[^,]{2,24},\s*[A-Z]{2}\s+\d{5}\s+|[A-Za-z .'-]{2,20}\s+)",
                "",
                cleaned_mlh,
            ).strip()
        if cleaned_mlh and len(cleaned_mlh) >= 4:
            raw_name = cleaned_mlh
        card["headline"] = raw_name if re.search(r"黑客松|hack", raw_name, re.IGNORECASE) else f"{raw_name} · 黑客松"
        salary = ""
    elif slug == "kaggle-competitions-watch":
        label = "竞赛"
        categories = ["competition"]
        employment["kind"] = "project"
        salary = ""
    elif slug == "yc-apply-venture-watch":
        label = "创业"
        employment["kind"] = "venture"
    elif slug == "lfx-mentorship-watch":
        card["headline"] = "Linux Foundation · LFX 开源实习"
    elif slug == "media-hn-whoishiring-rss":
        parts = [x.strip() for x in summary.split("|")[:7]]
        # Feed defaults ("global remote") are not evidence for an individual post.
        location = ""
        employment["work_mode"] = ""
        salary = ""
        place = next(
            (
                s
                for s in parts[1:]
                if len(s) < 65
                and re.search(r"\b(?:remote|hybrid|onsite|on-site)\b", s, re.IGNORECASE)
                and "[" not in s
            ),
            "",
        )
        if place:
            location = place
        if len(parts) == 1:
            card["headline"] = summary[:80].strip() or title
            org = "Hacker News"
        if len(parts) > 1 and 1 < len(parts[0]) < 54 and not re.search("https?://", parts[0]):
            org = parts[0]
            role = next(
                (
                    s
                    for s in parts[1:]
                    if len(s) < 90
                    and (
                        PAT["regularJob"].search(s)
                        or re.search(r"\b(?:CTO|lead|specialist|co-founder)\b", s, re.IGNORECASE)
                    )
                ),
                None,
            )
            if role:
                from types import SimpleNamespace

                from .card_headlines import headline as extract_headline

                probe = SimpleNamespace(
                    title=role,
                    institution=org,
                    platform=getattr(opp, "platform", ""),
                    category=opp.category,
                    subfield_label="",
                )
                localized = extract_headline(probe, role, "原文", track="employment")
                card["headline"] = localized["headline"]
                card["headline_kind"] = localized["headline_kind"]
            else:
                card["headline"] = org + " · 招聘信息"
            pay = next((s for s in parts[1:] if len(s) < 70 and _PRICE.search(s)), None)
            if pay:
                salary = pay
    if re.search(r"未给出|未列|未透露|未披露|未明确|未提供|待确认|详见官网", salary):
        salary = ""
    term = funding_kind(funding)
    if not term and funding and re.search(r"带薪|津贴|stipend|salary", funding, re.IGNORECASE):
        term = "带薪 / 津贴"
    if directory:
        term = ""
        card["headline"] = re.sub(r"(哨兵|实时变动)$", "", card["headline"]).strip()
    return {
        "categories": categories,
        "stage": label,
        "org": org,
        "place": _PLACE.get(location, gloss(location)),
        "pay": salary.replace("Offers Equity", "提供股权"),
        "aid": funding,
        "aid_label": term,
        "condition": eligibility,
        "event": " 至 ".join(event.groups()) if event else "",
        "department": gloss(dept[1].strip()).replace(" & ", "与").replace("(N/A)", "").strip()
        if dept
        else "",
        "directory": directory,
    }
