"""Localize public display fields only. Keep the original for ranking and verification."""

import json
import re
from pathlib import Path

from .translation import chinese, subject

_TERMS = json.loads(Path(__file__).with_name("card_terms.json").read_text("utf8"))
_PHRASE = re.compile(
    r"(?<![a-z0-9.])(?:"
    + "|".join(map(re.escape, sorted(_TERMS, key=len, reverse=True)))
    + r")(?![a-z0-9])",
    re.IGNORECASE | re.ASCII,
)


def gloss(s):
    return _PHRASE.sub(lambda m: _TERMS[m[0].lower()], s or "")


def heading(title, machine):
    main = subject(title)
    if chinese(main):
        return title, "原文"
    # Convert only known expressions. Preserve seniority, acronyms and numbers.
    label = gloss(re.sub(r"SummerResearch(?=\d)", "SummerResearch ", main))
    label = re.sub(r"\b(?:in the|in|of|at|for|with|on)\b(?= [\u4e00-\u9fffA-Z])", "·", label)
    label = re.sub(r"(?<=博士招生)(?=[\u4e00-\u9fff])", " · ", label)
    label = label.replace(" · 与", "与").replace(" & ", "与")
    label = re.sub(r"([\u4e00-\u9fff]{4,}) +\1", r"\1", label)
    label = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", r"第\1届", label)
    label = re.sub(r"(?<=届) ", "", label)
    label = re.sub(r"(?<=[\u4e00-\u9fff]) (?:in|on|for|at|of|to) (?=[\u4e00-\u9fff])", " · ", label)
    label = re.sub(r"(?<=[\u4e00-\u9fff]) +(?=[\u4e00-\u9fff])", "", label)
    label = label.replace(", ", " · ").replace(" (", "（").replace(")", "）").replace("(", "（")
    known = len(re.findall(r"[\u4e00-\u9fff]", label)) >= 2
    if known and len(re.findall(r"[a-z]{3,}", label)) >= 3:
        # Keep a readable topic synopsis rather than interleaving sentence fragments.
        terms = list(
            dict.fromkeys(
                _TERMS[m[0].lower()]
                for m in _PHRASE.finditer(main)
                if len(_TERMS[m[0].lower()]) >= 2
            )
        )
        if len(terms) >= 2:
            return " · ".join(terms[:5]), "主题摘录"
    if known:
        return label, "术语对照"
    if machine and len(machine) >= 4 and not known and machine != main:
        return machine, "机器翻译"
    return title, "原文"


def digest(opp):
    lines = (opp.summary or "").splitlines()
    for line in lines:
        if (
            chinese(line)
            and "|" not in line
            and not re.match(r"^(?:公司|机构|部门|工作方式|地点|薪酬|地区|截止|时间)[:：]", line)
            and len(re.findall(r"[\u4e00-\u9fff]", line)) >= 6
        ):
            return line[:180]
    fields = []
    for k, v in re.findall(r"(部门|工作方式|时间|级别|类型)[:：]([^|\n]+)", opp.summary or ""):
        value = gloss(v.strip()).replace(" & ", "与")
        if value and len(value) < 65:
            fields.append(k + " · " + value)
    if (
        not fields
        and opp.eligibility
        and chinese(opp.eligibility)
        and "详见" not in opp.eligibility
    ):
        return gloss(opp.eligibility)[:140]
    if not fields:
        for key, attr in (("机构", "institution"), ("地区", "location")):
            value = getattr(opp, attr, "")
            if value and value not in {"待确认", "官方机构"}:
                fields.append(key + " · " + gloss(value)[:60])
    return "　".join(fields[:2])


def display(opp, cache):
    mt_title, mt_line = cache or ("", "")
    if chinese(opp.zh_title):
        title, kind = opp.zh_title, "中文标题"
    else:
        title, kind = heading(opp.title, mt_title)
        if kind == "原文" and not chinese(title) and opp.category == "conference":
            title, kind = "学术会议 · " + title, "主题摘录"
    if chinese(opp.zh_oneliner):
        intro = opp.zh_oneliner
    else:
        intro = digest(opp)
        if not intro and mt_line:
            intro, kind = mt_line, "机器翻译"
        if not intro:
            intro = opp.institution or opp.platform or ""
    return title, intro, kind, mt_line if mt_line != intro else ""


# Presentation-only layer. Keep display() unchanged: its legacy values are used
# by v2.0.0 client-side lexical search and recommendation. Never feed these
# presentation fields back into ranking or into the persisted source record.

_META_LINE = re.compile(r"^(?:公司|机构|部门|工作方式|地点|薪酬|地区|截止|时间|级别|类型|Company|Location|Department|Work mode|Salary|Deadline)\s*[:：·]", re.IGNORECASE)
_ROLE_LINE = re.compile(r"\b(?:you will|you'll|this (?:role|position)|responsible for|we (?:expect|seek|are looking)|experience (?:in|with)|applicants?|candidates?|project (?:aims|focuses)|research|discuss|develop|design|investigate|join)\b", re.IGNORECASE)
_BROKEN_MT = re.compile(r"([\u4e00-\u9fff]{2,5})\1|全速工程师|顶夸石|大赦国际|<unk>|�")
_TITLE_ENGLISH = re.compile(r"[A-Za-z]{2,}")
_SPECIAL_TITLES = {
    "elt deputy programme scientist": "ELT 项目副科学家",
    "elt deputy program scientist": "ELT 项目副科学家",
}


def _natural_title(title, opp, machine):
    from .translation import checked

    title = (title or "").strip()
    if not title or chinese(title):
        return title, "原文"
    # Remove a separator only if the suffix really identifies the hiring
    # institution. A dash may also separate the role and its specialization.
    pieces = title.rsplit(" — ", 1)
    org = (getattr(opp, "institution", "") or "").strip()
    main = pieces[0] if len(pieces) == 2 and ((org and pieces[1].casefold() == org.casefold()) or _ORG_SUFFIX.search(pieces[1])) else title
    lower = main.casefold()
    if lower in _SPECIAL_TITLES:
        return _SPECIAL_TITLES[lower], "术语对照"
    project = re.fullmatch(r"ESO Summer Research Program(?:me)?\s*[–—-]\s*Project\s+([A-Za-z0-9]+)", main, re.IGNORECASE)
    if project:
        return f"ESO 暑期研究项目 · 项目 {project.group(1)}", "术语对照"
    complete = _complete_gloss(main)
    if complete and (main == pieces[0] or len(pieces) == 1):
        return complete, "术语对照"
    literal, kind = heading(main, "")
    if kind == "术语对照" and chinese(literal):
        # Only acronyms/proper identifiers are allowed to remain; mixed
        # untranslated English phrases are less comprehensible than the original.
        words = _TITLE_ENGLISH.findall(literal)
        if (all(w.isupper() for w in words) and not _BROKEN_MT.search(literal)
                and (len(pieces) == 1 or main == pieces[0] or literal.find(" — ") >= 0)):
            return literal, "术语对照"
    value = checked(main, machine)
    if value and _term_faithful(main, value):
        important = {m[0] for m in re.finditer(r"\b[A-Z][A-Z0-9-]{1,}\b", main)}
        if all(w.casefold() in value.casefold() for w in important):
            # Require any recognizable role/specialization to survive. Never
            # silently accept an obviously different professional title.
            core = [w for w in ("fullstack", "full-stack", "full stack", "dubbing specialist", "top quark", "product engineer", "postdoctoral", "phd") if w in lower]
            if all(_TERMS.get(w, "") in value for w in core if w in _TERMS):
                return value, "本机机译"
    return title, "原文"


def _useful_source_excerpt(opp):
    from .translation import excerpt

    summary = (opp.summary or "").strip()
    best = excerpt(summary)
    if best:
        return best
    title = (opp.title or "").strip()
    for line in summary.splitlines():
        line = line.strip()
        if not line or _META_LINE.match(line):
            continue
        if title and line.casefold().startswith(title.casefold()):
            line = line[len(title):].strip(" ·—–:|-")
        if line and line != title and line.casefold() != (getattr(opp, "institution", "") or "").casefold():
            # Preserve source qualifiers/dates even when this is a compact
            # listing rather than a complete prose sentence.
            return line[:220]
    return ""


def present_card(opp, cache, *, track=""):
    """Readable display copy, with source-aware fallbacks; never alters ranking."""
    from .translation import checked, excerpt

    mt_title, mt_line = cache or ("", "")
    if chinese(opp.zh_title) and not _BROKEN_MT.search(opp.zh_title):
        title, title_kind = opp.zh_title.strip(), "中文标题"
    else:
        title, title_kind = _natural_title(opp.title, opp, mt_title)

    intro, intro_kind = "", ""
    existing = (opp.zh_oneliner or "").strip()
    if chinese(existing) and not _META_LINE.match(existing) and not _BROKEN_MT.search(existing):
        intro, intro_kind = existing, "中文摘要"
    else:
        original = _useful_source_excerpt(opp)
        # Old caches were produced using excerpt(summary). Only accept a
        # translation of that very excerpt, not a different fallback line.
        if original and original == excerpt(opp.summary or "") and _ROLE_LINE.search(original) and not chinese(original) and not _looks_company_only(opp, original):
            candidate = checked(original, mt_line)
            if candidate and _term_faithful(original, candidate) and not ("航运" in candidate and re.search(r"\b(ship|shipping)\b", original, re.IGNORECASE)):
                org = (getattr(opp, "institution", "") or "").strip()
                if not (org and not chinese(org) and org.casefold() in original.casefold() and org.casefold() not in candidate.casefold()):
                    intro, intro_kind = candidate, "本机机译"
        if not intro and _looks_company_only(opp, original):
            intro, intro_kind = "当前信源仅提供机构介绍，具体岗位职责与资格请查看原文。", "详情待核实"
        if not intro and original:
            qualifier = _present_gloss(original)
            if qualifier != original and ("无薪（Associate）" in qualifier or "国际职员" in qualifier):
                intro, intro_kind = qualifier, "来源摘要"
            else:
                intro = original
                intro_kind = "原文摘要" if not chinese(original) else "来源摘要"
        if not intro:
            eligibility = (getattr(opp, "eligibility", "") or "").strip()
            if eligibility and not re.fullmatch(r"(?:详见|见|待确认|请查看|以).{0,12}(?:官网|原文|官方说明|申请说明)?", eligibility):
                intro, intro_kind = eligibility[:180], "申请条件"
    if intro and intro.strip() in {title, opp.title, getattr(opp, "institution", ""), getattr(opp, "location", "")}:
        intro, intro_kind = "", ""
    from .card_headlines import headline
    return {"title": title, "intro": intro, "title_kind": title_kind, "intro_kind": intro_kind,
            **headline(opp, title, title_kind, track=track)}


# Explicit domain phrases improve readability without asking an unsafe small MT
# model to guess specialist vocabulary. This dictionary is presentation-only.
_PRESENT_TERMS = {
    **_TERMS,
    "tenure-track faculty positions": "长聘轨教职",
    "tenure-track faculty position": "长聘轨教职",
    "tenure-track": "长聘轨",
    "faculty positions": "教职",
    "faculty position": "教职",
    "theoretical and computational physics": "理论与计算物理",
    "high-energy particle and nuclear physics": "高能粒子与核物理",
    "theoretical and mathematical physics": "理论与数学物理",
    "theoretical particle physics": "理论粒子物理",
    "experimental particle and astroparticle physics": "实验粒子物理与粒子天体物理",
    "experimental particle physics": "实验粒子物理",
    "scattering amplitudes": "散射振幅",
    "geometry and combinatorics": "几何与组合数学",
    "holographic principle": "全息原理",
    "quantum information": "量子信息",
    "strongly correlated systems": "强关联体系",
    "quantum fields": "量子场",
    "geometry": "几何",
    "computational": "计算",
    "nanophotonics": "纳米光子学",
    "postdoctoral scholar": "博士后研究员",
    "postdoctoral positions": "博士后岗位",
    "postdoctoral position": "博士后岗位",
    "postdoctoral fellowship": "博士后研究资助",
    "postdoctoral": "博士后",
    "postdoc": "博士后",
    "staff scientist": "资深科学家",
    "master’s degree program": "硕士学位项目",
    "master's degree program": "硕士学位项目",
    "master’s": "硕士",
    "senior research fellow": "高级研究员",
    "research fellow": "研究员",
    "research associate": "研究助理",
    "project researcher": "项目研究员",
    "project assistant professor": "项目助理教授",
    "fixed-term project staff": "固定期限项目人员",
    "fixed-term positions": "固定期限岗位",
    "fixed-term": "固定期限",
    "phd positions": "博士生岗位",
    "ph.d. studentships": "博士生资助",
    "phd position": "博士生岗位",
    "dark energy": "暗能量",
    "dark matter": "暗物质",
    "strong-field": "强场",
    "leptonic cp violation": "轻子 CP 破坏",
    "hyper-kamiokande": "超神冈",
    "atmospheric neutrino": "大气中微子",
    "plasma acceleration": "等离子体加速",
    "deputy programme scientist": "项目副科学家",
    "unpaid associate": "无薪（Associate）",
    "international staff member": "国际职员",
    "garching": "加兴",
}
_PRESENT_PHRASE = re.compile(
    r"(?<![a-z0-9])(?:" + "|".join(map(re.escape, sorted(_PRESENT_TERMS, key=len, reverse=True))) + r")(?![a-z0-9])",
    re.IGNORECASE | re.ASCII,
)
_MORE_BROKEN = re.compile(r"后传博士|量子田|纳米肿瘤|量量信息|热液态|分层放大|强战区|阿斯托罗|阿斯罗本|黑暗能源|工作人员科学家|正直问题数据|增长的(?:小组中开展|的)|团结和团结|开放国际公司|超超伽|工程师谁|位置[:：]")
_ORG_SUFFIX = re.compile(r"(?<![A-Za-z])(?:U\.|Univ\.?|University|College|Inst\.?|Institute|Laboratory|Observatory|Ltd\.?|Inc\.?)(?![A-Za-z])",re.IGNORECASE)
_COMPANY_INTRO = re.compile(r"^\s*(?:ABOUT\s+|About (?:the company|us)|Our mission|We are (?:an?|the)\s|We are building)",re.IGNORECASE)


def _present_gloss(value):
    return _PRESENT_PHRASE.sub(lambda m: _PRESENT_TERMS[m[0].lower()], value)


def _term_faithful(source, target):
    # For specialized text, reject a translation rather than guess when
    # recognized scientific terminology disappeared or was mistranslated.
    if _BROKEN_MT.search(target) or _MORE_BROKEN.search(target):
        return False
    technical = ("tenure-track", "postdoctoral", "postdoc", "quantum fields", "nanophotonics",
                 "holographic principle", "scattering amplitudes", "strongly correlated systems",
                 "dark energy", "dark matter", "top quark", "strong-field", "leptonic cp violation",
                 "hyper-kamiokande", "plasma acceleration", "full-stack", "fullstack")
    lower = source.lower()
    return all(_PRESENT_TERMS[t] in target for t in technical if t in lower and t in _PRESENT_TERMS)


def _complete_gloss(main):
    role_topic = re.fullmatch(r"(.+?)\s+in\s+(.+)", main, re.IGNORECASE)
    if role_topic:
        role, topic = (_complete_gloss(part) for part in role_topic.groups())
        if role and topic:
            return f"{topic} · {role}"
    label = _present_gloss(main)
    label = re.sub(r"\b(?:in|of|at|for|with|on|the)\b", " ", label, flags=re.IGNORECASE)
    label = re.sub(r"\band\b", "与", label, flags=re.IGNORECASE)
    label = re.sub(r"\b(?:or)\b", "或", label, flags=re.IGNORECASE)
    label = re.sub(r"(?<=[\u4e00-\u9fff]) +(?=[\u4e00-\u9fff])", "", label)
    label = re.sub(r"\s+", " ", label).strip()
    label = label.replace("(", "（").replace(")", "）").replace(" （", "（")
    unknown = _TITLE_ENGLISH.findall(label)
    return label if chinese(label) and all(w.isupper() for w in unknown) else ""


def _looks_company_only(opp, original):
    if getattr(opp,"category","") != "job":
        return False
    lines = [s.strip() for s in (opp.summary or "").splitlines() if s.strip() and not _META_LINE.match(s.strip())]
    return bool(lines and _COMPANY_INTRO.match(lines[0]) and not re.search(r"\b(?:you will|you.ll|this (?:role|position)|responsible for|we (?:expect|seek|are looking)|applicants?|candidates?|your responsibilities|you have|you bring)\b", original or "", re.IGNORECASE))
