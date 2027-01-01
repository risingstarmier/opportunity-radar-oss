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