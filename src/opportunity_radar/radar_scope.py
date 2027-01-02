"""One scope per opportunity, independent of job kind and recommendation score."""

import re
from urllib.parse import urlsplit

from sqlalchemy import select

from .models import RadarChoice

ACADEMIC = re.compile(
    r"实验室|天文|物理|科研|暑研|学术|课题组|研究所|大学|博士后|博士生|研究助理|奖学金|天体|研究员|(?:^|\W)(?:research assistant|post[ -]?doc\w*|ph\.?d|observatory|astronom\w*|university|institute|astrophysic\w*|professor|laboratory|faculty|studentship|fellowship|pre-doc)(?:\W|$)",
    re.IGNORECASE,
)
CAREER = re.compile(
    r"开源|校招|社招|招聘会|创投|黑客松|创业|全职|应届|招聘平台|工程师|产品经理|\b(?:hackathon|gsoc|open.source|developer|designer|internship|engineer|manager|accountant|hiring|sales|startup|freelance|marketer|recruiter)\b",
    re.IGNORECASE,
)


def choices(db):
    return {x.opportunity_id: (x.url, x.track) for x in db.scalars(select(RadarChoice))}


def classify(opp, overrides=None):
    override = (overrides or {}).get(opp.id)
    if override and override[0] == opp.canonical_url:
        return override[1], "手动指定"
    source = opp.source
    config = source.config or {}
    if config.get("track") in ("employment", "research"):
        return config["track"], "信源设置"
    try:
        host = urlsplit(source.url or "").hostname or ""
    except ValueError:
        host = ""
    if source.slug == "media-hn-whoishiring-rss" and (
        "|" not in (opp.summary or "")
        or re.search(r"applications (?:are )?closed|are closed as of", opp.summary or "", re.IGNORECASE)
    ):
        return "pending", "招聘评论或已关闭，需确认岗位状态"
    # General articles often inherit a pack's legacy default degree or discipline.
    if source.slug in {
        "kaggle-competitions-blog",
        "media-mit-tech-review-rss",
        "media-bair-berkeley-rss",
    } and not re.search(
        r"招募|招聘|征集|申请|scholarship|apply now|call for|applications open|hiring",
        opp.title,
        re.IGNORECASE,
    ):
        return "pending", "报道或教程，未确认开放申请"
    if source.slug in {
        "huggingface-careers-watch",
        "yc-apply-venture-watch",
        "lfx-mentorship-watch",
        "kaggle-competitions-watch",
        "mlh-global-hackathons",
        "google-gsoc-watch",
    }:
        return "employment", "企业或开放项目"
    if source.source_type in {
        "inspire_jobs",
        "inspire_conf",
        "ajo_rss",
        "astro_web",
        "pi_watch",
    } or host in {
        "jobs.inria.fr",
        "careers.cern",
        "www.nature.com",
        "www.eso.org",
        "rsaa.anu.edu.au",
    }:
        return "research", "学术信源"
    if source.source_type in {"greenhouse", "ashby", "lever"} or host in {
        "weworkremotely.com",
        "mlh.io",
        "www.kaggle.com",
        "summerofcode.withgoogle.com",
        "news.ycombinator.com",
    }:
        return "employment", "招聘与项目平台"
    title = opp.title or ""
    if re.search(r"开源实习|开源之夏|gsoc|hackathon|open.source internship|招聘季", title, re.IGNORECASE):
        return "employment", "开源或招聘项目"
    if re.search(r"招聘|实习|internship", title, re.IGNORECASE) and re.search(
        r"企业|公司|科技有限公司", str(opp.institution)
    ):
        return "employment", "企业招聘"
    if opp.category in {"phd", "master", "conference"}:
        return "research", "学位或学术会议"
    if ACADEMIC.search(title) or (
        re.search(r"实习|intern", title, re.IGNORECASE)
        and ACADEMIC.search(f"{opp.institution} {source.name}")
    ):
        return "research", "学术职位或项目"
    if CAREER.search(title):
        return "employment", "岗位或实习"
    tags = {str(t).lower() for t in (opp.tags or [])}
    if ACADEMIC.search(f"{opp.institution} {source.name}") or tags & {
        "academic",
        "physics",
        "astronomy",
        "postdoc",
        "lab",
        "research",
    }:
        return "research", "机构或学术标签"
    if CAREER.search(source.name or "") or tags & {
        "jobs",
        "careers",
        "startup",
        "career",
        "employment",
    }:
        return "employment", "招聘信源"
    return "pending", "信息不足，请指定看板"
