from types import SimpleNamespace

from opportunity_radar.card_headlines import headline


def item(title, **kw):
    return SimpleNamespace(**({"title":title, "institution":"OpenAI", "category":"job", "subfield_label":""}|kw))


def make(title, **kw):
    return headline(item(title, **kw),"机译文本","本机机译")


def test_title_is_keyword_headline_not_word_for_word_translation():
    assert make("Software Engineer, Collective Communication — OpenAI")["headline"]=="集合通信 · 软件工程师"
    assert make("Software Engineer, Observability — OpenAI")["headline"]=="可观测性 · 软件工程师"
    assert "智能体平台" in make("Forward Deployed Engineer, Agentic Platform Japan — Cohere",institution="Cohere")["headline"]
    assert make("Postdoctoral Positions in High Energy Particle/Nuclear Physics — CUHK, Shenzhen",institution="CUHK, Shenzhen")["headline"]=="高能粒子与核物理 · 博士后"
    assert make("PhD Position F/M AI Agents and Privacy — Planning and Decision-Making with a Minimum of Personal Data",category="phd")["headline"]=="AI智能体、隐私保护 · 博士生岗位"


def test_source_chinese_title_and_precise_gloss_are_retained():
    h=headline(item("鹏城实验室 · 大模型联合培养硕博"),"鹏城实验室 · 大模型联合培养硕博","原文")
    assert h["headline"]=="鹏城实验室 · 大模型联合培养硕博"
    h=headline(item("Full-Stack Engineer — ElevenLabs",institution="ElevenLabs"),"全栈工程师","术语对照")
    assert h["headline"]=="全栈工程师"
    assert h["headline_kind"]=="完整标题"


def test_no_invented_topic_and_mixed_source_title_gets_keywords():
    h=make("Unknown Opportunity at Some Company",institution="Some Company")
    assert h["headline"]=="岗位机会 · Some Company"
    assert not h["headline_keywords"] and h["headline_kind"]=="关键词提炼"
    h=make("ESO 会议：Probing the cosmos with white dwarf binaries",category="conference",institution="ESO")
    assert "白矮星双星" in h["headline"] and "会议" in h["headline"]
    assert "全奖" not in make("PhD position in quantum sensing",category="phd")["headline"]


def test_intern_degree_requirement_is_not_a_doctoral_admission():
    h=make("2027 Summer Intern, MS/PhD, Machine Learning, Planning/Prediction — Waymo",institution="Waymo")
    assert h["headline"]=="2027 机器学习、规划与预测 · 暑期实习"
    assert "博士生岗位" not in h["headline"]
    assert "客户经理" in make("Account Executive, Mid-Market (Berlin, Germany) — Figma",institution="Figma")["headline"]
    assert "中型市场" in make("Account Executive, Mid-Market (Berlin, Germany) — Figma",institution="Figma")["headline"]


def test_physics_terms_and_generic_strategist_role_are_not_mistranslated():
    assert make("Research Scientist, Dark Sector — Fermilab",institution="Fermilab")["headline"]=="暗区 · 研究科学家"
    assert make("FPGA Engineer — OpenAI")["headline"]=="FPGA · 工程师"
    assert make("Deal Operations Strategist — SomeCo",institution="SomeCo")["headline"]=="交易运营 · 策略师"


def test_employer_fallback_never_shows_platform_location_or_location_like_text():
    unknown="Unknown Opportunity at Some Company"
    # A known job board repeated in the institution field is not the employer.
    assert make(unknown,institution="Nature Careers",platform="Nature Careers")["headline"]=="岗位机会"
    # institution == platform is usually the employer's own ATS; keep it.
    assert make(unknown,institution="Some Company",platform="Some Company")["headline"]=="岗位机会 · Some Company"
    assert make(unknown,institution="Anthropic",platform="Anthropic")["headline"]=="岗位机会 · Anthropic"
    assert make("ICML 2027",institution="ICML",platform="ICML",category="conference")["headline"]=="学术会议 · ICML"
    # "City, ST[, Country]" scraped locations (including accented names) are not employers.
    assert make(unknown,institution="Greenboro, NC, US")["headline"]=="岗位机会"
    assert make(unknown,institution="São Paulo, BR")["headline"]=="岗位机会"
    # A real employer name is still kept.
    assert make(unknown,institution="Some Company")["headline"]=="岗位机会 · Some Company"
