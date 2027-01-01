from types import SimpleNamespace

from opportunity_radar.card_facts import facts


def item(title, **values):
    fields = {
        "category": "phd",
        "institution": "Valencia, ES",
        "location": "Valencia, ES",
        "summary": "",
        "funding": "",
        "eligibility": "",
    }
    return SimpleNamespace(title=title, **(fields | values))


def test_joint_degree_and_directory():
    opp = item("KAUST Full Fellowship MS & PhD", summary="预置目录", funding="全奖")
    card = {"headline": "博士招生"}
    view = facts(opp, "research", {}, card)
    assert view["categories"] == ["master", "phd"]
    assert view["org"] == "" and view["place"] == "西班牙 · 瓦伦西亚"
    assert view["directory"] and not view["aid_label"]
    assert card["headline"] == "硕博项目"
    assert opp.category == "phd"


def test_postdoc_is_not_a_phd_studentship():
    opp = item("Postdoctoral fellow", funding="博士生津贴")
    view = facts(opp, "research", {}, {"headline": "博士生岗位"})
    assert view["categories"] == ["job"]
    assert view["stage"] == "博士后" and not view["aid"]


def test_preserve_job_terms_and_filter_unsubstantiated_pay():
    opp = item("Freelance translation", category="job")
    meta = {"kind": "project", "salary": "全球远程高薪"}
    view = facts(opp, "employment", meta, {"headline": "设计师"})
    assert view["stage"] == "自由职业" and not view["pay"]
    assert meta["kind"] == "project"
    meta["salary"] = "€65,000 / year"
    assert facts(opp, "employment", meta, {"headline": "设计师"})["pay"] == meta["salary"]


def test_specific_title_beats_legacy_category():
    opp = item("Master student in signal processing")
    assert facts(opp, "research", {}, {"headline": "信号处理"})["categories"] == ["master"]
    job = item("Research Engineer - Infrastructure", category="job")
    meta = {"kind": "venture"}
    facts(job, "employment", meta, {"headline": "研究工程师"})
    assert meta["kind"] == "recruitment"


def test_full_conditions_survive_the_card_preview():
    opp = item("Doctoral position", eligibility="须有硕士学位；非本国申请人须另交语言证明")
    assert facts(opp, "research", {}, {"headline": "博士"})["condition"] == opp.eligibility


def test_aggregator_is_not_the_employer_and_job_is_not_a_degree():
    opp = item("Reddit: Machine Learning Platform Engineer", institution="We Work Remotely · RSS")
    meta = {"salary": "海外远程薪资（详见原文）"}
    result = facts(opp, "employment", meta, {"headline": "机器学习工程师"})
    assert result["org"] == "Reddit"
    assert result["categories"] == ["job"]
    assert not result["pay"]
