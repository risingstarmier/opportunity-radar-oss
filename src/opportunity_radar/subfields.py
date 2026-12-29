from __future__ import annotations

import re
from typing import Any

# Universal research-direction taxonomy modeled on arXiv (astro-ph.* & cs.*)
SUBFIELD_DEFS: list[dict[str, Any]] = [
    # --- arXiv astro-ph 6 core subfields ---
    {
        "key": "astro-ph.CO",
        "code": "astro-ph.CO",
        "label": "宇宙学与河外",
        "domain": "astronomy",
        "desc": "宇宙学、暗物质、暗能量、CMB、大尺度结构、引力透镜与再电离",
        "patterns": [
            r"\bcosmol", r"\bcmb\b", r"cosmic microwave", r"dark matter", r"dark energy",
            r"gravitational lens", r"large[- ]scale structure", r"reionization", r"early universe",
            r"inflation", r"\bbao\b", r"hubble tension", r"extragalactic", r"primordial",
            r"宇宙学", r"暗物质", r"暗能量", r"引力透镜", r"大尺度结构", r"再电离", r"早期宇宙", r"河外",
        ],
    },
    {
        "key": "astro-ph.GA",
        "code": "astro-ph.GA",
        "label": "星系与星际介质",
        "domain": "astronomy",
        "desc": "星系形成与演化、银河系、活动星系核 AGN、星际介质 ISM、分子云与恒星形成",
        "patterns": [
            r"\bgalax", r"milky way", r"\bagn\b", r"active galactic", r"\bquasar",
            r"\bism\b", r"interstellar", r"circumgalactic", r"\bcgm\b", r"star formation",
            r"star-forming", r"molecular cloud", r"cosmic dust", r"nebula", r"dwarf galax",
            r"galaxy cluster", r"星系", r"银河系", r"星际介质", r"活动星系核", r"类星体", r"分子云", r"恒星形成", r"尘埃",
        ],
    },
    {
        "key": "astro-ph.HE",
        "code": "astro-ph.HE",
        "label": "高能天体与引力波",
        "domain": "astronomy",
        "desc": "黑洞、中子星、脉冲星、引力波、多信使、伽马暴、X 射线与天体粒子物理",
        "patterns": [
            r"black hole", r"neutron star", r"\bpulsar", r"gravitational wave", r"\bligo\b",
            r"\blisa\b", r"\bvirgo\b", r"gamma[- ]ray", r"\bgrb\b", r"x[- ]ray", r"cosmic ray",
            r"neutrino", r"multi[- ]messenger", r"\bfrb\b", r"fast radio burst", r"transient",
            r"compact object", r"magnetar", r"astroparticle", r"high[- ]energy astrophys",
            r"relativity", r"黑洞", r"中子星", r"脉冲星", r"引力波", r"多信使", r"高能天体", r"伽马暴", r"粒子天体", r"暂现源",
        ],
    },
    {
        "key": "astro-ph.SR",
        "code": "astro-ph.SR",
        "label": "恒星与太阳物理",
        "domain": "astronomy",
        "desc": "恒星演化、太阳物理、双星、白矮星、超新星、核合成与星震学",
        "patterns": [
            r"\bstellar\b", r"\bsolar\b", r"white dwarf", r"red giant", r"binary star", r"\bbinaries\b",
            r"asteroseism", r"helioseism", r"nucleosynthesis", r"supernova", r"supernovae", r"\bnova\b",
            r"cepheid", r"protostar", r"brown dwarf", r"variable star", r"coronal", r"space weather",
            r"恒星", r"太阳物理", r"白矮星", r"双星", r"超新星", r"核合成", r"星震学",
        ],
    },
    {
        "key": "astro-ph.EP",
        "code": "astro-ph.EP",
        "label": "系外行星与行星",
        "domain": "astronomy",
        "desc": "系外行星、原行星盘、行星形成、太阳系小天体与天体生物学",
        "patterns": [
            r"\bexoplanet", r"protoplanetary", r"planetary", r"planet formation", r"astrobiolog",
            r"solar system", r"asteroid", r"\bcomet\b", r"habitab", r"circumstellar disk",
            r"debris disk", r"系外行星", r"行星科学", r"原行星盘", r"天体生物", r"太阳系",
        ],
    },
    {
        "key": "astro-ph.IM",
        "code": "astro-ph.IM",
        "label": "仪器、观测与天文AI",
        "domain": "astronomy",
        "desc": "望远镜仪器、射电/干涉阵、巡天数据处理、计算天体物理与 Astro-AI",
        "patterns": [
            r"\btelescope", r"instrumentat", r"interferometr", r"\bska\b", r"\balma\b", r"\bjwst\b",
            r"\brubin\b", r"\blsst\b", r"\belt\b", r"\bvlt\b", r"\beht\b", r"radio astronom",
            r"adaptive optics", r"detector", r"spectrograph", r"coronagraph", r"astroai",
            r"computational astrophys", r"astroinformatics", r"survey", r"observatory", r"supercomputing",
            r"望远镜", r"天文仪器", r"射电天文", r"观测", r"巡天", r"天文ai", r"计算天体物理", r"超算", r"空间科学",
        ],
    },
    {
        "key": "astro-ph.GEN",
        "code": "astro-ph",
        "label": "综合天文 / 多方向",
        "domain": "astronomy",
        "desc": "院系级综合天体物理招生、跨方向暑研与全方向奖学金项目",
        "patterns": [
            r"\bastronom", r"\bastrophys", r"space science", r"天文", r"天体物理", r"空间物理",
        ],
    },
    # --- arXiv Physics subfields (Quantum / Cond-Mat / HEP / Computational & Plasma) ---
    {
        "key": "quant-ph",
        "code": "quant-ph",
        "label": "量子信息与量子物理",
        "domain": "physics",
        "desc": "量子计算、量子通信、量子光学、冷原子与量子纠缠",
        "patterns": [
            r"quantum comput", r"quantum info", r"quantum optic", r"quantum phys", r"quantum error",
            r"\bqubit", r"cold atom", r"ultracold", r"entanglement", r"quantum sensing", r"quantum simulation",
            r"量子计算", r"量子信息", r"量子物理", r"量子光学", r"冷原子", r"量子通信",
        ],
    },
    {
        "key": "cond-mat",
        "code": "cond-mat",
        "label": "凝聚态与材料物理",
        "domain": "physics",
        "desc": "超导、拓扑物态、二维材料、强关联电子与统计物理",
        "patterns": [
            r"condensed matter", r"superconduct", r"topological", r"graphene", r"2d material",
            r"strongly correlated", r"quantum material", r"spintronic", r"soft matter", r"statistical physics",
            r"semiconductor physics", r"magnetism", r"凝聚态", r"超导", r"拓扑", r"二维材料", r"强关联", r"统计物理",
        ],
    },
    {
        "key": "hep-ph",
        "code": "hep-ph",
        "label": "高能粒子与理论物理",
        "domain": "physics",
        "desc": "粒子物理、CERN/LHC、弦论、量子场论、核物理与对撞机实验",
        "patterns": [
            r"particle physics", r"high[- ]energy physics", r"\bcern\b", r"\blhc\b", r"\batlas\b",
            r"\bdesy\b", r"string theory", r"quantum field", r"\bqft\b", r"\bqcd\b", r"hadron",
            r"higgs", r"collider", r"theoretical physics", r"nuclear physics", r"perimeter", r"\bictp\b",
            r"粒子物理", r"高能物理", r"理论物理", r"量子场论", r"弦论", r"核物理", r"对撞机", r"高能所",
        ],
    },
    {
        "key": "physics.comp",
        "code": "physics.comp",
        "label": "计算物理与光学等离子体",
        "domain": "physics",
        "desc": "计算物理、核聚变与等离子体、激光光学、生物物理与流体力学",
        "patterns": [
            r"computational physics", r"\bplasma\b", r"fusion energy", r"tokamak", r"photonics",
            r"laser physics", r"biophysics", r"fluid dynamics", r"optics", r"acoustics",
            r"计算物理", r"等离子体", r"核聚变", r"光物理", r"光子学", r"激光", r"生物物理",
        ],
    },
    {
        "key": "physics.GEN",
        "code": "physics",
        "label": "综合物理 / 跨方向",
        "domain": "physics",
        "desc": "院系级综合物理招生、夏令营、科研助理与跨方向奖学金",
        "patterns": [r"\bphysics\b", r"物理系", r"物理学院", r"物理所", r"物理学"],
    },
    # --- arXiv cs.* subfields (for AI / CS opportunities) ---
    {
        "key": "cs.AI",
        "code": "cs.AI",
        "label": "大模型与智能体",
        "domain": "ai",
        "desc": "LLM、Agent、对齐安全、推理与自然语言处理",
        "patterns": [
            r"\bllm\b", r"\bagent\b", r"alignment", r"language model", r"\bnlp\b", r"reasoning",
            r"anthropic", r"openai", r"perplexity", r"cohere", r"大模型", r"智能体",
        ],
    },
    {
        "key": "cs.LG",
        "code": "cs.LG",
        "label": "机器学习与理论",
        "domain": "ai",
        "desc": "深度学习、强化学习、优化理论与基础模型",
        "patterns": [
            r"machine learning", r"deep learning", r"reinforcement learning", r"neurips", r"iclr", r"icml",
            r"机器学习", r"深度学习", r"强化学习",
        ],
    },
    {
        "key": "cs.CV",
        "code": "cs.CV",
        "label": "视觉与多模态",
        "domain": "ai",
        "desc": "计算机视觉、多模态理解、扩散模型与 3D 视觉",
        "patterns": [
            r"computer vision", r"multimodal", r"diffusion", r"video generation", r"计算机视觉", r"多模态",
        ],
    },
    {
        "key": "cs.RO",
        "code": "cs.RO",
        "label": "具身智能与机器人",
        "domain": "ai",
        "desc": "机器人学、具身智能与自动驾驶控制",
        "patterns": [r"\brobotic", r"embodied", r"autonomous driving", r"机器人", r"具身"],
    },
    {
        "key": "cs.SY",
        "code": "cs.SY",
        "label": "系统与开源基础",
        "domain": "ai",
        "desc": "开源生态、分布式系统、GPU/编译器与云原生",
        "patterns": [
            r"open source", r"gsoc", r"ospp", r"linux foundation", r"distributed system", r"compiler",
            r"kubernetes", r"hackathon", r"开源", r"黑客松", r"系统架构",
        ],
    },
    {
        "key": "cs.SI",
        "code": "cs.SI",
        "label": "AI for Science",
        "domain": "ai",
        "desc": "科学智能、物理/生物计算与跨学科交叉",
        "patterns": [r"ai for science", r"scientific computing", r"科学计算", r"科学智能"],
    },
    {
        "key": "general",
        "code": "general",
        "label": "综合 / 跨学科",
        "domain": "general",
        "desc": "全学科奖学金或跨领域综合机会",
        "patterns": [],
    },
]

SUBFIELD_BY_KEY: dict[str, dict[str, Any]] = {d["key"]: d for d in SUBFIELD_DEFS}
_COMPILED_PATTERNS: list[tuple[dict[str, Any], list[re.Pattern[str]]]] = [
    (d, [re.compile(p, re.IGNORECASE) for p in d["patterns"]]) for d in SUBFIELD_DEFS
]


def list_subfields(domain: str | None = None) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for d in SUBFIELD_DEFS:
        if domain and d["domain"] not in {domain, "general"}:
            continue
        out.append(
            {
                "key": d["key"],
                "code": d["code"],
                "label": d["label"],
                "domain": d["domain"],
                "desc": d["desc"],
            }
        )
    return out


def subfield_label_for(key: str | None) -> str:
    if not key:
        return "综合 / 跨学科"
    meta = SUBFIELD_BY_KEY.get(key)
    return str(meta["label"]) if meta else key


def classify_subfield(
    *,
    title: str = "",
    zh_title: str = "",
    summary: str = "",
    institution: str = "",
    tags: list[str] | None = None,
    detail_text: str = "",
    prefer_domain: str = "",
) -> tuple[str, str]:
    """Deterministically classify an opportunity into an arXiv-style subfield (0 tokens, instant)."""
    title_blob = f"{title} {zh_title} {' '.join(tags or [])}".lower()
    body_blob = f"{institution} {summary[:700]} {detail_text[:700]}".lower()

    best_key = ""
    best_score = 0

    for meta, pats in _COMPILED_PATTERNS:
        key = meta["key"]
        if key in {"astro-ph.GEN", "physics.GEN", "general"}:
            continue
        score = 0
        for pat in pats:
            if pat.search(title_blob):
                score += 4
            elif pat.search(body_blob):
                score += 2
        if score > 0 and prefer_domain and meta["domain"] == prefer_domain:
            score += 1
        if score > best_score:
            best_score = score
            best_key = key

    if best_key and best_score >= 2:
        return best_key, subfield_label_for(best_key)

    # Check if clearly general physics or general astronomy
    full_blob = f"{title_blob} {body_blob}"
    astro_gen_pats = next(p for m, p in _COMPILED_PATTERNS if m["key"] == "astro-ph.GEN")
    if (
        any(p.search(full_blob) for p in astro_gen_pats) or prefer_domain == "astronomy"
    ) and any(
        k in full_blob
        for k in (
            "astro", "eso", "cfa", "stsci", "naoj", "kasi", "ipmu", "alma", "noirlab",
            "oist", "kaust", "nyuad", "mext", "gks", "kaist", "naoc", "shao", "pmo", "kiaa",
            "天文", "天体", "宇宙",
        )
    ):
        return "astro-ph.GEN", subfield_label_for("astro-ph.GEN")

    phys_gen_pats = next(p for m, p in _COMPILED_PATTERNS if m["key"] == "physics.GEN")
    if (
        any(p.search(full_blob) for p in phys_gen_pats) or prefer_domain == "physics"
    ) and any(
        k in full_blob for k in ("physics", "cern", "perimeter", "ictp", "desy", "imprs", "物理", "高能所", "李政道")
    ):
        return "physics.GEN", subfield_label_for("physics.GEN")

    return "general", subfield_label_for("general")
