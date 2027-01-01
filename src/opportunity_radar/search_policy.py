"""Structured search gates. Shared patterns live next to the Python package."""

import json
import re
from pathlib import Path

RULES = json.loads(Path(__file__).with_name("search_rules.json").read_text(encoding="utf8"))
ALIASES = RULES["aliases"]
CANONICAL = RULES["canonical"]
FACET = {label: key for key, labels in RULES["facets"].items() for label in labels}
PAT = {key: re.compile(pattern, re.IGNORECASE) for key, pattern in RULES["patterns"].items()}


def funding_kind(text: str) -> str:
    if PAT["self"].search(text):
        return "自费"
    if PAT["partial"].search(text):
        return "部分奖学金"
    if PAT["noFull"].search(text):
        return ""
    if PAT["full"].search(text) or (PAT["tuition"].search(text) and PAT["living"].search(text)):
        return "全奖"
    return ""


def work_kind(mode: str, context: str) -> str:
    if PAT["noRemote"].search(context + " " + mode):
        return "现场" if PAT["onsite"].search(context + " " + mode) else ""
    for evidence in (mode, context):
        for key, label in (("hybrid", "混合办公"), ("onsite", "现场"), ("remote", "远程")):
            if PAT[key].search(evidence):
                return label
    return ""


def stage_kind(title: str, category: str, kind: str) -> str:
    if PAT["postdoc"].search(title):
        return "博士后"
    if PAT["internship"].search(title):
        return "实习"
    if PAT["seniorAcademic"].search(title) and not PAT["degree"].search(title):
        return ""
    if PAT["regularJob"].search(title) and (
        category in {"job", "summer_intern"} or not PAT["degree"].search(title)
    ):
        return ""
    if category == "summer_intern" or kind == "internship":
        return "实习"
    if category in {"master", "phd"} and PAT["jointDegree"].search(title):
        return "博士"
    if PAT["masterProgram"].search(title) and not PAT["degree"].search(title):
        return "硕士"
    if category == "phd" or (
        category not in {"job", "conference", "master"} and PAT["degree"].search(title)
    ):
        return "博士"
    return ""


def grouped(clauses: list[dict]) -> list[dict]:
    """Alternative values of one facet are ORed. Different facets are ANDed."""
    groups: dict[str, dict] = {}
    result = []
    for clause in clauses:
        facet = FACET.get(clause["label"])
        if not facet:
            result.append(clause)
        elif facet in groups:
            group = groups[facet]
            group["label"] += "或" + clause["label"]
            group["choices"].append(clause["label"])
            group["aliases"].extend(clause["aliases"])
        else:
            group = dict(clause, facet=facet, choices=[clause["label"]])
            groups[facet] = group
            result.append(group)
    return result
