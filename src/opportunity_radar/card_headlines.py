"""Chinese scanning headlines for public opportunity cards, separate from ranking.

Extract verifiable roles and topics from the source title. A keyword headline
is not a translation; its complete original is always visible below it.
"""
from __future__ import annotations

import re

# Specialist phrases that should never be mechanically translated word-for-word.
_TOPICS = {
    "high energy particle/nuclear physics": "高能粒子与核物理",
    "high-energy particle and nuclear physics": "高能粒子与核物理",
    "high-energy nuclear physics": "高能核物理",
    "theoretical astrophysics and particle phenomenology": "理论天体物理与粒子唯象学",
    "theoretical particle physics": "理论粒子物理",
    "theoretical and computational physics": "理论与计算物理",
    "theoretical and mathematical physics": "理论与数学物理",
    "experimental particle and astroparticle physics": "实验粒子物理与粒子天体物理",
    "experimental particle physics": "实验粒子物理",
    "experimental hadron physics": "实验强子物理",
    "particle phenomenology": "粒子唯象学",
    "bsm phenomenology": "超标准模型唯象学",
    "high-energy astrophysics": "高能天体物理",
    "astroparticle and underground physics": "粒子天体物理与地下实验",
    "top quark physics": "顶夸克物理",
    "top quark": "顶夸克",
    "lattice field theory": "格点场论",
    "quantum field theory": "量子场论",
    "quantum fields": "量子场",
    "holographic principle": "全息原理",
    "holography": "全息理论",
    "quantum information": "量子信息",
    "strongly correlated systems": "强关联体系",
    "scattering amplitudes": "散射振幅",
    "geometry and combinatorics": "几何与组合数学",
    "geometry": "几何",
    "quantum sensing": "量子传感",
    "quantum gravity": "量子引力",
    "quantum optics": "量子光学",
    "strong-field": "强场",
    "condensed matter": "凝聚态物理",
    "neutrino physics": "中微子物理",
    "nucleon decay": "核子衰变",
    "nuclear physics": "核物理",
    "particle physics": "粒子物理",
    "hadron physics": "强子物理",
    "leptonic cp violation": "轻子 CP 破坏",
    "hyper-kamiokande": "超神冈实验",
    "atmospheric neutrino": "大气中微子",
    "neutrino": "中微子",
    "plasma acceleration": "等离子体加速",
    "nanophotonics": "纳米光子学",
    "dark sector": "暗区",
    "dark matter": "暗物质",
    "dark energy": "暗能量",
    "large-scale structure": "宇宙大尺度结构",
    "galaxy formation": "星系形成",
    "galaxy evolution": "星系演化",
    "high redshift": "高红移",
    "white dwarf binaries": "白矮星双星",
    "cosmic web": "宇宙网",
    "stellar substructure": "恒星子结构",
    "milky way": "银河系",
    "galaxies": "星系",
    "multi-messenger astrophysics": "多信使天体物理",
    "multi-messenger": "多信使",
    "gravitational-wave": "引力波",
    "gravitational wave": "引力波",
    "solar physics": "太阳物理",
    "pulsar timing": "脉冲星计时",
    "black holes": "黑洞",
    "astrophysics": "天体物理",
    "astronomy": "天文学",
    "cosmology": "宇宙学",
    "cryogenic microwave engineering": "低温微波工程",
    "x-ray and gamma-ray": "X射线与伽马射线",
    "levitated superconductors": "悬浮超导体",
    "superconducting magnets": "超导磁体",
    "magnetic measurements": "磁场测量",
    "qcd": "量子色动力学（QCD）",
    "entropy": "熵",
    "axions": "轴子",
    "neutral-atom": "中性原子",
    "physics": "物理学",
    "chemistry": "化学",
    "biomedical engineering": "生物医学工程",
    "visualization of the plausibility and bias": "可信度与偏差可视化",
    "geographic digital twin": "地理数字孪生",
    "digital twin": "数字孪生",
    "data visualization": "数据可视化",
    "visualizations of molecules": "分子可视化",
    "video processing": "视频处理",
    "brain-computer interfaces": "脑机接口",
    "neuroimaging": "神经影像",
    "signal processing": "信号处理",
    "fault-tolerance": "容错技术",
    "reliability assessment": "可靠性评估",
    "fpga": "FPGA",
    "ocean dynamics": "海洋动力学",
    "stochastic models": "随机模型",
    "inverse problems": "反问题",
    "visual compression": "视觉压缩",
    "reinforcement learning": "强化学习",
    "machine learning": "机器学习",
    "model evaluation": "模型评估",
    "agentic platform": "智能体平台",
    "ai agents": "AI智能体",
    "agentic analytics": "智能体分析",
    "agent": "智能体",
    "privacy": "隐私保护",
    "language model": "语言模型",
    "large language model": "大语言模型",
    "llm": "大语言模型",
    "ai safety": "AI安全",
    "ai automation": "AI自动化",
    "ai design systems": "AI设计系统",
    "collective communication": "集合通信",
    "observability": "可观测性",
    "scaled abuse": "规模化滥用治理",
    "training performance": "训练性能优化",
    "training infra": "训练基础设施",
    "inference": "推理",
    "compute infra": "计算基础设施",
    "eval data infra": "评测数据基础设施",
    "infrastructure & security": "基础设施与安全",
    "cybersecurity products": "网络安全产品",
    "autonomous systems security": "自主系统安全",
    "customer platform": "客户平台",
    "customer support": "客户支持",
    "commerce platform": "商业平台",
    "platform teams": "平台团队",
    "product teams": "产品团队",
    "search quality": "搜索质量",
    "search": "搜索",
    "backend leaning": "偏后端",
    "backend": "后端",
    "frontend": "前端",
    "full-stack": "全栈",
    "fullstack": "全栈",
    "distributed systems": "分布式系统",
    "site reliability": "站点可靠性",
    "data annotation": "数据标注",
    "data infrastructure": "数据基础设施",
    "data storage": "数据存储",
    "data science": "数据科学",
    "data analytics": "数据分析",
    "data": "数据",
    "perception": "感知",
    "planning/prediction": "规划与预测",
    "sensor performance": "传感器性能",
    "autonomous driving": "自动驾驶",
    "multimodal": "多模态",
    "life sciences": "生命科学",
    "global education": "全球教育",
    "global & public health": "全球与公共卫生",
    "audio engineering": "音频工程",
    "dubbing": "配音",
    "subtitling": "字幕制作",
    "transcription": "语音转录",
    "product marketing": "产品营销",
    "product design": "产品设计",
    "financial engineering": "金融工程",
    "finance": "财务",
    "tax": "税务",
    "enterprise sales": "企业销售",
    "risk & compliance": "风险与合规",
    "legal operations": "法务运营",
    "intellectual property": "知识产权",
    "business systems": "业务系统",
    "hardware": "硬件",
    "robotics": "机器人",
    "computer vision": "计算机视觉",
    "software": "软件",
    "security": "安全",
    "infrastructure": "基础设施",
    "platform": "平台",
}
# Ordered for specificity: multi-word roles precede broad nouns.
_ROLES = (
    ("tenure-track faculty positions", "长聘轨教职"), ("tenure-track faculty position", "长聘轨教职"),
    ("tenure-track", "长聘轨教职"), ("project assistant professor", "项目助理教授"),
    ("assistant professor", "助理教授"), ("faculty positions", "教职"), ("faculty position", "教职"),
    ("faculty recruitment", "教职招聘"), ("professor", "教授"),
    ("postdoctoral fellowship", "博士后研究资助"), ("postdoctoral fellow", "博士后研究员"),
    ("postdoctoral", "博士后"), ("post-doctoral", "博士后"), ("postdoc", "博士后"),
    ("doctoral supervision", "博士导师招生"), ("ph.d.", "博士生岗位"),
    ("phd", "博士生岗位"), ("doctoral", "博士生岗位"), ("master’s", "硕士项目"),
    ("master's", "硕士项目"), ("master student", "硕士生科研机会"),
    ("master", "硕士项目"), ("summer school", "暑期学校"),
    ("summer research programme", "暑期科研项目"), ("summer research program", "暑期科研项目"),
    ("summer student programme", "暑期学生计划"), ("summer program", "暑期项目"),
    ("summer intern", "暑期实习"), ("undergraduates", "本科生科研机会"),
    ("internship", "实习"), ("intern", "实习"), ("studentship", "学生项目"),
    ("international workshop", "国际研讨会"), ("international conference", "国际会议"),
    ("workshop", "研讨会"), ("conference", "学术会议"), ("scientific program", "科研研讨项目"),
    ("deputy programme scientist", "项目副科学家"), ("deputy program scientist", "项目副科学家"),
    ("senior research fellow", "高级研究员"), ("research fellow", "研究员"),
    ("research associate", "研究助理"), ("research scientist", "研究科学家"), ("project researcher", "项目研究员"),
    ("dubbing specialist", "配音专员"), ("transcription / subtitling specialist", "语音转录与字幕专员"),
    ("forward deployed engineer", "现场交付工程师（FDE）"), ("training performance engineer", "训练性能工程师"),
    ("product development engineer", "产品研发工程师"), ("product engineer", "产品研发工程师"),
    ("full-stack engineer", "全栈工程师"), ("fullstack engineer", "全栈工程师"), ("full stack engineer", "全栈工程师"),
    ("software engineer", "软件工程师"), ("devops engineer", "DevOps工程师"),
    ("security engineer", "安全工程师"), ("research engineer", "研究工程师"),
    ("data engineer", "数据工程师"), ("data scientist", "数据科学家"), ("applied scientist", "应用科学家"),
    ("audio engineering", "音频工程"), ("engineering manager", "工程经理"),
    ("product manager", "产品经理"), ("product designer", "产品设计师"),
    ("product marketing manager", "产品营销经理"), ("marketing manager", "市场营销经理"),
    ("search quality analyst", "搜索质量分析师"), ("business systems analyst", "业务系统分析师"),
    ("enterprise sales director", "企业销售总监"), ("tax lead", "税务负责人"),
    ("member of technical staff", "技术团队岗位"), ("engineer", "工程师"),
    ("scientist", "科学家"), ("researcher", "研究员"),
    ("director", "总监"), ("manager", "经理"), ("specialist", "专员"),
    ("analyst", "分析师"), ("designer", "设计师"), ("counsel", "法律顾问"),
    ("account executive", "客户经理"), ("fellowship", "研究资助"), ("scholarship", "奖学金"),
)
_CATEGORY = {"phd":"博士生机会","master":"硕士机会","summer_intern":"暑研／实习","conference":"学术会议",
             "postdoc":"博士后机会","research_job":"科研岗位","job":"岗位机会","internship":"实习机会","competition":"竞赛机会"}
_GENERIC_SUBFIELD = re.compile(r"综合|跨方向|其他|通用|多方向|未知|未分类|待确认")
_CJK = re.compile(r"[\u4e00-\u9fff]")
_LONG_WORDS = re.compile(r"[a-z]{3,}", re.IGNORECASE)
_ORG_SUFFIX = re.compile(r"(?<![A-Za-z])(?:U\.|Univ\.?|University|College|Inst\.?|Institute|Laboratory|Observatory|Ltd\.?|Inc\.?)(?![A-Za-z])",re.IGNORECASE)
# "City, ST" or "City, ST, Country" — scraped locations, never an institution name.
_LOCATION_LIKE = re.compile(r"^[^\W\d_][\w .'-]*,\s*[A-Z]{2}(?:,\s*[A-Z]{2})?$")
# institution == platform is usually the employer's own ATS (OpenAI on
# OpenAI, Anthropic on Anthropic). Only treat it as a leaked job board when
# the name is a known listing platform or carries an obvious board word.
_JOB_BOARDS = {
    "nature careers", "linkedin", "indeed", "glassdoor", "handshake",
    "wellfound", "jobs.ac.uk", "academic positions", "academicpositions",
    "euraxess", "science careers", "sciencecareers", "higheredjobs",
    "researchgate", "ziprecruiter", "monster", "seek", "boss直聘",
    "智联招聘", "前程无忧", "猎聘", "拉勾", "实习僧", "牛客", "应届生求职网",
}
_JOB_BOARD_WORD = re.compile(r"\b(?:careers?|jobs?|recruiting|recruitment|hiring)\b|招聘|求职|人才网", re.IGNORECASE)
_TOPIC_RE = re.compile(r"(?<![a-z0-9])(?:"+"|".join(map(re.escape, sorted(_TOPICS,key=len,reverse=True)))+r")(?![a-z0-9])",re.IGNORECASE|re.ASCII)
_BAD_PRIMARY = re.compile(r"后传博士|量子田|纳米肿瘤|量量信息|热液态|分层放大|强战区|化学平台|集体通信|大规模滥用|工作人员科学家|黑暗能源|全速|顶夸石|大赦国际|沼泽地|位置[:：]")


def _has(text, phrase):
    return bool(re.search(r"(?<![a-z0-9])"+re.escape(phrase)+r"(?![a-z0-9])",text,re.IGNORECASE|re.ASCII))


def _native(text):
    chinese = len(_CJK.findall(text))
    # A caption such as "ESO 会议：" preceding a long English title does
    # not make it a Chinese headline. Retain Chinese/English technical names.
    return chinese >= 4 and (chinese >= 10 or chinese >= len(_LONG_WORDS.findall(text))*3)


def _short_org(opp):
    org=(getattr(opp,"institution","") or "").strip()
    if not org or org in {"待确认","官方机构"}:
        return ""
    platform=(getattr(opp,"platform","") or "").strip()
    # The institution field is scraped; do not present a job board or a
    # location as the employer. Fall back to the generic role label instead.
    if org.casefold() in _JOB_BOARDS:
        return ""
    if platform and org.casefold()==platform.casefold() and _JOB_BOARD_WORD.search(org):
        return ""
    if _LOCATION_LIKE.match(org):
        return ""
    if len(org)<=30:
        return org
    acronyms=re.findall(r"\(([A-Z][A-Z0-9-]{1,12})\)",org)
    return acronyms[0] if acronyms else ""


def headline(opp, title, title_kind, *, track=""):
    original=(opp.title or "").strip()
    if not original:
        return {"headline":title,"headline_kind":"完整标题","headline_keywords":[]}
    if title_kind=="中文标题" and _native(title) and not _BAD_PRIMARY.search(title):
        return {"headline":title,"headline_kind":"完整标题","headline_keywords":[]}
    if _native(original):
        return {"headline":original,"headline_kind":"完整标题","headline_keywords":[]}
    # Complete, readable dictionary title is ideal, unlike a machine-rendered
    # sentence. Do not promote a half-translated string.
    explicit_intern = bool(re.search(r"\b(?:summer\s+intern(?:ship)?|internship|intern)\b",original,re.IGNORECASE))
    if title_kind=="术语对照" and _native(title) and len(title)<=52 and not _BAD_PRIMARY.search(title) and not explicit_intern:
        return {"headline":title,"headline_kind":"完整标题","headline_keywords":[]}

    body=original
    parts=original.rsplit(" — ",1)
    org=(getattr(opp,"institution","") or "").strip()
    if len(parts)==2 and (parts[1].casefold()==org.casefold() or _ORG_SUFFIX.search(parts[1])):
        body=parts[0]
    role=next((label for phrase,label in _ROLES if _has(body,phrase)),"")
    # Prefer a more informative engineering position over a wrapper label.
    if role=="技术团队岗位":
        role=next((label for phrase,label in _ROLES if label!="技术团队岗位" and _has(body,phrase)),role)
    if explicit_intern:
        # Education requirements in an internship title (BS/MS/PhD) are
        # qualifications, not evidence that this is a doctoral admission.
        role="暑期实习" if re.search(r"\bsummer\s+intern",body,re.IGNORECASE) else "实习"
    if not role:
        cat=getattr(opp,"category","")
        role=("科研岗位" if track=="research" and cat=="job" else _CATEGORY.get(cat,"机会"))
    if role not in {"实习","暑期实习","暑期科研项目","暑期学生计划","学生项目","本科生科研机会","博士生岗位","硕士项目"}:
        if _has(body,"internship") or _has(body,"summer intern"):
            role+="（实习）"
        elif _has(body,"freelance"):
            role+="（自由职业）"
        elif _has(body,"senior") and "高级" not in role and "博士后" not in role:
            role="高级"+role
        elif _has(body,"staff") and role not in {"技术团队岗位","项目副科学家"} and "资深" not in role and "博士后" not in role:
            role="资深"+role
    keywords=[]
    for match in _TOPIC_RE.finditer(body):
        value=_TOPICS[match[0].lower()]
        if value in role or any(value in k for k in keywords):
            continue
        keywords=[k for k in keywords if k not in value]
        keywords.append(value)
    # Prefer specific keywords: "软件", "物理学", "平台" should not
    # compete with a more descriptive phrase.
    if len(keywords)>1:
        meaningful=[k for k in keywords if k not in {"软件","物理学","数据","平台","安全","基础设施"}]
        if meaningful:
            keywords=meaningful
    if not keywords:
        sub=(getattr(opp,"subfield_label","") or "").strip()
        if sub and not _GENERIC_SUBFIELD.search(sub) and _CJK.search(sub) and sub not in role:
            keywords=[sub]
    keywords=keywords[:3]
    h="、".join(keywords)+" · "+role if keywords else role
    if explicit_intern and re.search(r"\b(?:20\d{2})\b",body):
        year=re.search(r"\b(?:20\d{2})\b",body).group()
        h=year+" "+h
    if not keywords and role in {"机会","岗位机会","科研岗位","学术会议","博士生机会","硕士机会","暑研／实习","实习","暑期实习"}:
        institution=_short_org(opp)
        if institution:
            h=f"{institution} · {role}" if role in {"实习","暑期实习","暑研／实习"} else f"{role} · {institution}"
        elif re.fullmatch(r"[A-Z][A-Z0-9-]{2,14}", body):
            h=f"{body} · {role}"
        # A broad label must not pretend to be a complete Chinese translation.
    return {"headline":h,"headline_kind":"关键词提炼","headline_keywords":keywords}


# Common specialization and qualification cues observed in the actual public
# research/employment snapshots. These are labels, not inferred job duties.
_TOPICS.update({
    "self-adaptation in cloud computing": "云计算自适应",
    "cloud computing": "云计算",
    "cryo-electron microscopy": "冷冻电子显微镜",
    "particle picking and identification": "粒子拾取与识别",
    "cryogenic microwave": "低温微波",
    "modelling and coupling": "建模与耦合",
    "simulators": "仿真器",
    "science communication": "科学传播",
    "writing and communicating your science": "科学写作与交流",
    "observing school": "天文观测培训",
    "vlti": "VLTI干涉观测",
    "gravity at vlti": "GRAVITY干涉仪",
    "nonlinearities in strong gravity": "强引力非线性",
    "perturbation theory": "微扰理论",
    "astronomical research": "天文科研",
    "astrophysical research": "天体物理研究",
    "infectious disease": "传染病研究",
    "mathematical science": "数学科学",
    "physical science and technology": "物理科学与技术",
    "creativity and art": "创意与艺术",
    "interdisciplinary studies": "跨学科研究",
    "physician-scientist": "医学科研",
    "conflict behavior": "冲突行为",
    "semantics": "语义理解",
    "perception foundation models": "感知基础模型",
    "driver refinement foundations": "驾驶系统优化",
    "internal tools": "内部开发工具",
    "ai leverage": "AI应用",
    "ai development": "AI开发",
    "creative strategy": "创意策略",
    "performance creative strategy": "效果广告创意策略",
    "developer experience": "开发者体验",
    "developer relations": "开发者关系",
    "network services": "网络服务",
    "bots & fraud": "机器人与欺诈防护",
    "application security": "应用安全",
    "mobile consumer": "移动端产品",
    "visuals / video": "视觉与视频",
    "visuals": "视觉",
    "video": "视频",
    "recommendations": "推荐系统",
    "recommendation": "推荐",
    "ios": "iOS开发",
    "android": "Android开发",
    "ui": "用户界面",
    "paid social media": "付费社交媒体营销",
    "paid social": "付费社交营销",
    "paid media": "付费媒体",
    "performance marketing": "效果营销",
    "lifecycle marketing": "用户生命周期营销",
    "growth": "增长",
    "website growth": "网站增长",
    "live experiences": "现场体验",
    "artists & creators": "艺术家与创作者",
    "audiobook": "有声书",
    "publishing partnerships": "出版合作",
    "strategic sourcing": "战略采购",
    "procurement": "采购",
    "regulatory": "监管合规",
    "regulated industries": "受监管行业",
    "public sector": "公共部门",
    "central government": "中央政府",
    "state & local": "州和地方政府",
    "financial services": "金融服务",
    "bfsi": "银行金融与保险",
    "mid-market": "中型市场",
    "mid market": "中型市场",
    "emerging enterprise": "成长型企业",
    "digital natives": "数字原生企业",
    "startups": "初创企业",
    "start ups": "初创企业",
    "commercial": "商业客户",
    "strategic": "战略客户",
    "enterprise": "企业业务",
    "new business": "新业务",
    "customer activation": "客户激活",
    "customer success": "客户成功",
    "communications": "传播",
    "policies": "政策",
    "policy": "政策",
    "order to cash": "订单到回款",
    "professional services": "专业服务",
    "security observability": "安全可观测性",
    "artificial intelligence": "人工智能",
    "ai": "人工智能",
    "deal operations": "交易运营",
    "materials science": "材料科学",
    "microsoft research": "微软研究院（MSR）",
    "ml ops": "MLOps",
    "mlops": "MLOps",
    "offensive security": "攻防安全",
    "red team": "红队安全",
    "ot cybersecurity": "工控网络安全",
    "cybersecurity": "网络安全",
    "ai writing": "AI 写作",
    "systems": "系统架构",
    "marketplace": "电商平台",
    "erp": "ERP 系统",
    "ai projects": "AI 项目",
})
_TOPIC_RE = re.compile(r"(?<![a-z0-9])(?:"+"|".join(map(re.escape, sorted(_TOPICS,key=len,reverse=True)))+r")(?![a-z0-9])",re.IGNORECASE|re.ASCII)
# Role refinements have precedence over broad single-word roles.
_ROLES = (
    ("research experience for undergraduates","本科生科研项目"),
    ("reu student","本科生科研项目"),
    ("open pi positions","课题组负责人（PI）岗位"),
    ("pi positions","课题组负责人（PI）岗位"),
    ("principal investigator","课题组负责人（PI）"),
    ("co-founder & cto","联合创始人与 CTO"),
    ("co-founder","联合创始人"),
    ("founding software architect","创始软件架构师"),
    ("software architect","软件架构师"),
    ("tech lead","技术负责人"),
    ("customer success lead","客户成功负责人"),
    ("platform engineer","平台工程师"),
    ("infrastructure engineer","基础设施工程师"),
    ("backend engineer","后端工程师"),
    ("systems engineer","系统工程师"),
    ("data analyst","数据分析师"),
    ("writing specialist","内容写作专员"),
    ("design fellow","设计研究员"),
    ("cto","CTO"),
    ("scholarships","奖学金"),("scholarship","奖学金"),
    ("summerresearch","暑期科研项目"),
    ("audiobook specialists","有声书制作专员"),
    ("ai engineer","AI工程师"),("ui engineer","UI工程师"),
    ("business development representative","业务拓展代表"),
    ("business development","业务拓展"),
    ("sales development","销售拓展"),
    ("engagement manager","客户项目经理"),
    ("creative advisor","创意顾问"),
    ("creative director","创意总监"),
    ("creative strategist","创意策划"),
    ("deployment strategist","部署策略师"),
    ("development strategist","发展策略师"),
    ("strategist","策略师"),
    ("executive assistant","行政助理"),
    ("enterprise lead","企业业务负责人"),
    ("public sector partnerships lead","公共部门合作负责人"),
    ("customer success manager","客户成功经理"),
    ("customer activation manager","客户激活经理"),
    ("customer engineering specialist","客户工程专员"),
    ("customer engineering manager","客户工程经理"),
    ("customer engineer","客户工程师"),
    ("field engineer","现场工程师"),
    ("forward deployed product manager","现场交付产品经理（FDE）"),
    ("forward deployed software engineer","现场交付软件工程师（FDE）"),
    ("enterprise systems developer","企业系统开发工程师"),
    ("technical program manager","技术项目经理"),
    ("analyst relations director","分析师关系总监"),
    ("communications manager","传播经理"),
    ("sem manager","搜索营销经理"),
    ("paid social manager","社交媒体广告经理"),
    ("developer experience engineer","开发者体验工程师"),
    ("enterprise solutions engineer","企业解决方案工程师"),
    ("it engineer","IT工程师"),
) + _ROLES
