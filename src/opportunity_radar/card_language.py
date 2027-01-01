"""Localize public display fields only. Keep the original for ranking and verification."""

import json
import re
from pathlib import Path

from .translation import chinese, subject

_TERMS = json.loads(Path(__file__).with_name("card_terms.json").read_text("utf8"))
_PHRASE = re.compile(
    r"(?<![a-z0-9])(?:"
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
