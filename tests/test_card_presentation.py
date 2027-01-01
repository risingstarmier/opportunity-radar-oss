from types import SimpleNamespace

from opportunity_radar.card_language import display, present_card


def record(**overrides):
    return SimpleNamespace(**({
        "title": "ELT Deputy Programme Scientist",
        "summary": "ELT Deputy Programme Scientist 19/01/2027 International Staff Member Garching",
        "zh_title": "", "zh_oneliner": "", "category": "job",
        "institution": "European Southern Observatory (ESO)", "location": "Garching",
        "eligibility": "", "platform": "ESO",
    } | overrides))


def test_cards_do_not_rewrite_rank_inputs():
    o = record()
    before = display(o, None)
    card = present_card(o, None)
    assert card["title"] == "ELT 项目副科学家"
    assert "19/01/2027" in card["intro"] and "国际职员" in card["intro"]
    assert card["intro_kind"] == "来源摘要"
    assert display(o, None) == before
    assert o.title == "ELT Deputy Programme Scientist" and o.zh_title == ""


def test_program_cards_preserve_distinct_titles_and_qualifier():
    cards = []
    for code in ("A", "B"):
        title = f"ESO Summer Research Programme – Project {code}"
        cards.append(present_card(record(
            title=title, summary=title + " 31/01/2027 Unpaid Associate Garching",
            category="intern", location="Garching",
        ), None))
    assert cards[0]["title"] != cards[1]["title"]
    assert cards[0]["title"].endswith("项目 A")
    assert all("无薪" in c["intro"] and "31/01/2027" in c["intro"] for c in cards)


def test_no_partial_title_or_metadata_only_summary():
    o = record(title="Unusual Research Scientist in Cryptography",
               summary="部门：Engineering\n工作方式：Remote")
    c = present_card(o, None)
    assert c["title"] == o.title
    assert c["intro"] == "" and c["intro_kind"] == ""
    assert present_card(record(title="Full-Stack Engineer — ElevenLabs", institution="ElevenLabs"), None)["title"] == "全栈工程师"
    assert present_card(record(title="Fullstack Engineer — Advanced Cryptography"), None)["title"] == "Fullstack Engineer — Advanced Cryptography"


def test_purposeful_translation_precedes_generic_company_metadata():
    sentence = "You will design and build interfaces with React."
    o = record(title="Product Engineer", summary="公司：Test\n工作方式：Remote\n" + sentence)
    good = present_card(o, ("产品研发工程师", "你将使用 React 设计和开发界面。"))
    assert good["title"] == "产品研发工程师"
    assert good["intro"] == "你将使用 React 设计和开发界面。"
    assert good["intro_kind"] == "本机机译"
    bad = present_card(o, ("全速工程师", "你将负责设计和开发界面。"))
    assert bad["intro"] == sentence and bad["intro_kind"] == "原文摘要"


def test_provider_summary_has_priority_and_fallback_keeps_original():
    o = record(zh_title="经人工核验的标题", zh_oneliner="研究高红移星系的辐射转移，需要光谱分析经验。")
    assert present_card(o, ("错误", "错误"))["intro"] == o.zh_oneliner
    assert present_card(record(title="Novel Scientific Role 2027"), ("新的工作", ""))["title"] == "Novel Scientific Role 2027"


def test_scientific_terms_and_company_boilerplate():
    o = record(title="Master’s degree program - Geometry and Quantum Fields — Lomonosov Moscow State U.",
               summary="ABOUT TEST Test is an AI research and product company transforming how we interact with technology.")
    c = present_card(o, ("硕士学位方案 -- -- 几何和量子田", "测试测试"))
    assert "量子场" in c["title"] and "量子田" not in c["title"]
    assert c["intro_kind"] == "详情待核实"
    assert "职责" in c["intro"]
    assert present_card(record(title="Postdoc in high-energy particle and nuclear physics — CUHK, Shenzhen",
                                institution="CUHK, Shenzhen"), ("高能粒子和核物理的后传博士", ""))["title"] == "高能粒子与核物理 · 博士后"