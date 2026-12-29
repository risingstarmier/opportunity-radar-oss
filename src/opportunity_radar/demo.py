from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Opportunity, Source


def seed_demo_opportunities(db: Session) -> dict[str, Any]:
    """Idempotently seed a lightweight showcase set so fresh installs can explore the UI offline in 1 click."""
    src = db.execute(select(Source).where(Source.slug == "demo-showcase")).scalar_one_or_none()
    if src is None:
        src = Source(
            slug="demo-showcase",
            name="官方演示精选（离线体验，可随时删除）",
            platform="Demo Showcase",
            source_type="manual_clip",
            url="https://github.com/risingstarmier/opportunity-radar-oss",
            topic_tags=["demo", "global", "astronomy", "ai"],
            reliability_tier="tier1_official",
            difficulty_tier="foundation",
            config={"demo": True},
            lifecycle_status="ACTIVE",
            enabled=True,
            pack_name="demo",
        )
        db.add(src)
        db.flush()

    now = datetime.now(UTC)
    d_soon = (now + timedelta(days=9)).date().isoformat()
    d_mid = (now + timedelta(days=28)).date().isoformat()
    d_later = (now + timedelta(days=62)).date().isoformat()

    samples = [
        {
            "external_id": "demo-oist-intern",
            "title": "OIST Research Internship (Astrophysics & AI, Fully Funded)",
            "zh_title": "日本 OIST 全额资助科研实习（天体物理与 AI 方向 · 2–6 个月）",
            "url": "https://admissions.oist.jp/apply-research-internship",
            "category": "summer_intern",
            "institution": "Okinawa Institute of Science and Technology (OIST)",
            "location": "日本 · 冲绳",
            "funding": "全额资助（2,400 日元/天津贴 + 免费公寓 + 往返机票 + 签证）",
            "funding_tier": "full",
            "deadline": d_soon,
            "eligibility": "全球在读本科/硕士生与应届毕业生，全英文环境不要求日语",
            "zh_oneliner": "示例项目提供往返交通、住宿和每日津贴。",
            "evidence_quote": "OIST provides internship allowance, free furnished apartment, round-trip air ticket and visa support.",
            "stage_tags": ["undergrad", "master", "gap_bachelor"],
            "fit_label": "high",
            "fit_reason": "提供住宿与津贴",
            "action_checklist": ["选定 1–2 位 OIST 课题组导师", "准备 400 字英文研究陈述与成绩单", "提前联系 1 位推荐人上传推荐信"],
            "heat_score": 88,
            "heat_tier": "L3_hot",
            "signal_count": 2,
            "heat_reasons": ["14天内即将截止", "高匹配精选", "全额覆盖机票食宿"],
            "fit_score": 9.4,
        },
        {
            "external_id": "demo-nyuad-phd",
            "title": "NYU Abu Dhabi Global PhD Fellowship in Astrophysics",
            "zh_title": "纽约大学阿布扎比分校 NYUAD 天体物理全球全奖博士",
            "url": "https://nyuad.nyu.edu/en/academics/graduate.html",
            "category": "phd",
            "institution": "New York University Abu Dhabi (NYUAD)",
            "location": "阿联酋 · 阿布扎比",
            "funding": "顶级全奖（免学费 + 免税丰厚津贴 + 免费校内公寓 + 往返机票）",
            "funding_tier": "full",
            "deadline": d_mid,
            "eligibility": "物理/天文/计算科学本科或硕士毕业生均可直博，颁 NYU 纽约本部学位",
            "zh_oneliner": "示例项目包括纽约的课程和阿布扎比的研究工作。",
            "evidence_quote": "Global PhD Fellows receive full tuition waiver, generous stipend, housing, health insurance and annual travel.",
            "stage_tags": ["undergrad", "gap_bachelor", "master"],
            "fit_label": "high",
            "fit_reason": "博士项目提供资助",
            "action_checklist": ["查阅 NYUAD CASS 天体物理中心导师列表", "发简短套磁邮件附 CV 与研究兴趣", "准备托福/雅思与 3 封推荐信"],
            "heat_score": 84,
            "heat_tier": "L3_hot",
            "signal_count": 2,
            "heat_reasons": ["高热全奖旗舰", "跨地区稀缺优质项目"],
            "fit_score": 9.3,
        },
        {
            "external_id": "demo-kaust-vsrp",
            "title": "KAUST Visiting Student Research Program (VSRP)",
            "zh_title": "沙特 KAUST VSRP 全额资助访问科研实习（滚动开放）",
            "url": "https://vsrp.kaust.edu.sa/",
            "category": "summer_intern",
            "institution": "KAUST",
            "location": "沙特阿拉伯 · 图瓦勒",
            "funding": "全额资助（$1,000/月津贴 + 往返机票 + 独立宿舍 + 医疗保险）",
            "funding_tier": "full",
            "deadline": "滚动开放",
            "eligibility": "全球大三/大四本科生及在读硕士生，GPA ≥ 3.5 优先但看重科研潜力",
            "zh_oneliner": "滚动受理，研究方向包括计算物理、遥感和人工智能。",
            "evidence_quote": "Monthly stipend of $1,000, private bedroom/bathroom, visa and round-trip airfare included.",
            "stage_tags": ["undergrad", "master"],
            "fit_label": "high",
            "fit_reason": "滚动受理，提供津贴",
            "action_checklist": ["在 VSRP 官网按关键词筛选在招课题", "准备英文简历与 1 页 Statement of Purpose"],
            "heat_score": 76,
            "heat_tier": "L2_warm",
            "signal_count": 1,
            "heat_reasons": ["高匹配全年滚动"],
            "fit_score": 8.9,
        },
        {
            "external_id": "demo-anu-phd",
            "title": "ANU RSAA PhD Scholarship in Astronomy & Astrophysics",
            "zh_title": "澳大利亚国立大学 ANU 斯壮罗山天文台全奖博士",
            "url": "https://rsaa.anu.edu.au/study",
            "category": "phd",
            "institution": "Australian National University (RSAA)",
            "location": "澳大利亚 · 堪培拉",
            "funding": "全额奖学金（AGRTP 免学费 + 年免税津贴约 AUD 38,000）",
            "funding_tier": "full",
            "deadline": d_later,
            "eligibility": "国际生可申，要求硕士或本科荣誉学位 + 先获得导师接收意向",
            "zh_oneliner": "研究方向包括射电天文、星系、系外行星和宇宙学。",
            "evidence_quote": "International applicants are automatically considered for AGRTP full tuition and living stipend scholarships.",
            "stage_tags": ["master", "gap_bachelor"],
            "fit_label": "high",
            "fit_reason": "提供观测研究机会",
            "action_checklist": ["联系 ANU RSAA 目标方向导师确认招生名额", "在国际轮截止前提交奖学金申请"],
            "heat_score": 74,
            "heat_tier": "L2_warm",
            "signal_count": 1,
            "heat_reasons": ["澳洲顶配天文全奖"],
            "fit_score": 8.8,
        },
        {
            "external_id": "demo-anthropic-fellow",
            "title": "Anthropic AI Research Intern & Fellows Program",
            "zh_title": "Anthropic · AI 安全与大模型研究实习 / Fellows 项目",
            "url": "https://boards.greenhouse.io/anthropic",
            "category": "job",
            "institution": "Anthropic",
            "location": "美国 · 旧金山 / 英国 · 伦敦",
            "funding": "顶级带薪实习 / 研究津贴 + 签证支持",
            "funding_tier": "salary",
            "deadline": d_mid,
            "eligibility": "不唯学历看硬核代码与研究产出，适合 AI/ML/Agent 方向学生与独立研究者",
            "zh_oneliner": "通过公司招聘页面了解研究实习的申请条件。",
            "evidence_quote": "We welcome strong builders and researchers regardless of traditional academic credentials.",
            "stage_tags": ["undergrad", "master", "phd", "professional"],
            "fit_label": "medium",
            "fit_reason": "研究实习",
            "action_checklist": ["整理 GitHub 代表作或论文代码链接", "准备英文简历直投官方 Greenhouse 表单"],
            "heat_score": 82,
            "heat_tier": "L3_hot",
            "signal_count": 2,
            "heat_reasons": ["官方 ATS 直连", "前沿 AI 高热岗位"],
            "fit_score": 8.7,
        },
        {
            "external_id": "demo-ospp-china",
            "title": "开源之夏 OSPP · 中国科学院软件研究所带薪开源暑研",
            "zh_title": "开源之夏 OSPP · 国内带薪开源实习（AI / 系统 / 科学计算）",
            "url": "https://summer-ospp.ac.cn/",
            "category": "summer_intern",
            "institution": "中国科学院软件研究所 · 开源之夏",
            "location": "中国大陆 · 远程",
            "funding": "结项奖金 ¥8,000–¥12,000（税前）+ 官方证书",
            "funding_tier": "salary",
            "deadline": d_later,
            "eligibility": "全球高校在读本科/硕士/博士生，远程参与、看重 PR 与项目方案书",
            "zh_oneliner": "远程参与开源项目，按项目计划提交成果。",
            "evidence_quote": "结项通过即可获得税前 8000 至 12000 元奖金与中科院软件所官方结项证书。",
            "stage_tags": ["undergrad", "master", "phd"],
            "fit_label": "medium",
            "fit_reason": "支持远程实习",
            "action_checklist": ["浏览项目列表挑选 1–2 个匹配技术栈的开源社区", "提前提 1 个小 PR 与导师建立联系并撰写申请书"],
            "heat_score": 72,
            "heat_tier": "L2_warm",
            "signal_count": 1,
            "heat_reasons": ["国内高性价比带薪项目"],
            "fit_score": 8.5,
        },
    ]

    inserted = 0
    for s in samples:
        exists = db.execute(
            select(Opportunity).where(
                Opportunity.source_id == src.id,
                Opportunity.external_id == s["external_id"],
            )
        ).scalar_one_or_none()
        if exists is not None:
            continue
        db.add(
            Opportunity(
                source_id=src.id,
                external_id=s["external_id"],
                url=s["url"],
                canonical_url=s["url"],
                title=s["title"],
                summary=s["zh_oneliner"],
                platform="Demo Showcase",
                category=s["category"],
                institution=s["institution"],
                location=s["location"],
                funding=s["funding"],
                funding_tier=s["funding_tier"],
                deadline=s["deadline"],
                apply_url=s["url"],
                eligibility=s["eligibility"],
                zh_title="示例 · " + s["zh_title"],
                zh_oneliner=s["zh_oneliner"],
                evidence_quote=s["evidence_quote"],
                stage_tags=s["stage_tags"],
                fit_label=s["fit_label"],
                fit_reason=s["fit_reason"],
                action_checklist=s["action_checklist"],
                heat_score=s["heat_score"],
                heat_tier=s["heat_tier"],
                signal_count=s["signal_count"],
                heat_reasons=s["heat_reasons"],
                fit_score=s["fit_score"],
                enriched_at=now,
                published_at=now,
                tags=["demo", s["category"]],
                active=True,
                user_status="new",
            )
        )
        inserted += 1
    db.commit()
    return {
        "ok": True,
        "inserted": inserted,
        "total_demo": len(samples),
        "message": f"已加载 {inserted} 条演示机会（共 {len(samples)} 条离线体验样本，随时可在来源中删除）",
    }
