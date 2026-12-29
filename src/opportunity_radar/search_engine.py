"""Hybrid Bilingual Search + Spoken-Intent Parser + LLM Semantic Reranker.

Solves four core search failures:
1. Conversational / voice queries ("呃，帮我找一下法国的项目") failing literal substring search.
2. Greedy CJK regex slicing ("帮我找一下法" + "国的项目") splitting country/topic names in half.
3. Cross-lingual & geographic hierarchy gaps ("欧洲 全奖博士" -> France/Germany/Switzerland/UK + PhD + full funding).
4. Configured LLM API key not being leveraged for deep semantic query understanding & reranking.
"""

from __future__ import annotations

import hashlib
import logging
import re
from collections import OrderedDict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, contains_eager

from .advisor import _deadline_days, compute_profile_match
from .heat import compute_opportunity_heat
from .llm import LLMClient, extract_json_object
from .memory import get_memory
from .models import Opportunity, Source
from .normalization import infer_funding_tier, matches_region_policy
from .settings import get_effective_categories, get_llm_raw, get_profile

logger = logging.getLogger(__name__)

# Bounded LRU cache for LLM semantic search so repeat queries cost 0ms & 0 tokens
_SMART_CACHE: OrderedDict[str, dict[str, Any]] = OrderedDict()
_SMART_CACHE_MAX = 64

# ---------------------------------------------------------------------------
# 1. Comprehensive Bilingual Geographic + Academic + Career Synonym Graph
# ---------------------------------------------------------------------------

CONCEPT_SYNONYMS: dict[str, list[str]] = {
    # Continents & Macro-regions
    "欧洲": [
        "europe", "european", "uk", "united kingdom", "england", "scotland", "ireland",
        "germany", "switzerland", "france", "netherlands", "belgium", "sweden", "denmark",
        "norway", "finland", "iceland", "spain", "italy", "austria", "poland", "czech", "hungary", "portugal",
        "eso", "cern", "embl", "esa", "德国", "英国", "瑞士", "法国", "荷兰", "比利时",
        "瑞典", "丹麦", "挪威", "芬兰", "冰岛", "西班牙", "意大利", "奥地利", "波兰", "捷克", "匈牙利", "爱尔兰",
    ],
    "西欧": ["france", "netherlands", "belgium", "uk", "ireland", "法国", "荷兰", "比利时", "英国", "爱尔兰"],
    "北欧": ["sweden", "denmark", "norway", "finland", "iceland", "nordita", "瑞典", "丹麦", "挪威", "芬兰", "冰岛"],
    "中欧": ["germany", "switzerland", "austria", "poland", "czech", "德国", "瑞士", "奥地利", "波兰", "捷克"],
    "南欧": ["italy", "spain", "portugal", "greece", "意大利", "西班牙", "葡萄牙", "希腊"],
    "北美": ["usa", "united states", "canada", "北美", "美国", "加拿大"],
    "亚洲": ["asia", "japan", "korea", "singapore", "china", "hong kong", "taiwan", "日本", "韩国", "新加坡", "中国", "香港", "台湾"],
    "东亚": ["japan", "korea", "china", "hong kong", "taiwan", "日本", "韩国", "中国", "香港", "台湾"],
    "港澳台": ["hong kong", "macau", "macao", "taiwan", "taipei", "hku", "cuhk", "hkust", "sinica", "香港", "澳门", "台湾", "台北"],
    "国内": ["china", "chinese", "beijing", "shanghai", "shenzhen", "hangzhou", "nanjing", "hefei", "中国", "大陆", "内地", "北京", "上海", "深圳", "杭州", "南京", "合肥", "中科院", "清华", "北大"],
    "大陆": ["china", "beijing", "shanghai", "shenzhen", "hangzhou", "nanjing", "hefei", "中国大陆", "中国内地", "北京", "上海", "深圳", "中科院", "清华", "北大"],
    "海外": ["overseas", "international", "abroad", "usa", "europe", "uk", "germany", "japan", "australia", "singapore", "canada", "switzerland", "france"],
    "澳新": ["australia", "new zealand", "anu", "sydney", "melbourne", "auckland", "澳大利亚", "澳洲", "新西兰"],
    "中东": ["middle east", "abu dhabi", "nyuad", "mbzuai", "uae", "dubai", "saudi", "kaust", "qatar", "israel", "weizmann", "阿联酋", "阿布扎比", "迪拜", "沙特", "卡塔尔", "以色列"],
    "拉美": ["chile", "brazil", "argentina", "alma", "paranal", "noirlab", "智利", "巴西", "阿根廷"],
    "南美": ["chile", "brazil", "argentina", "alma", "paranal", "noirlab", "智利", "巴西", "阿根廷"],

    # Individual Countries, Regions & Flagship Labs
    "法国": [
        "法国", "france", "paris", "巴黎", "saclay", "巴黎萨克雷", "cnrs", "inria", "iap",
        "cea", "sorbonne", "索邦", "psl", "polytechnique", "grenoble", "格勒诺布尔",
        "lyon", "里昂", "marseille", "马赛", "toulouse", "图卢兹", "strasbourg",
        "斯特拉斯堡", "bordeaux", "波尔多", "nice, france", "côte d'azur", "尼斯", "mistral", "lapth", "annecy", "阿讷西",
    ],
    "瑞士": [
        "瑞士", "switzerland", "swiss", "zurich", "苏黎世", "geneva", "日内瓦",
        "lausanne", "洛桑", "bern", "伯尔尼", "basel", "巴塞尔", "eth", "ethz", "epfl", "cern", "psi",
    ],
    "德国": [
        "德国", "germany", "german", "munich", "慕尼黑", "garching", "加兴",
        "heidelberg", "海德堡", "bonn", "波恩", "berlin", "柏林", "hamburg", "汉堡",
        "potsdam", "波茨坦", "gottingen", "哥廷根", "max planck", "马普", "mpg",
        "mpia", "mpe", "mpa", "mpifr", "aei", "desy", "imprs", "daad", "aip", "kit", "tum", "lmu",
    ],
    "英国": [
        "英国", "uk", "united kingdom", "britain", "british", "england", "scotland",
        "london", "伦敦", "oxford", "牛津", "cambridge", "剑桥", "edinburgh", "爱丁堡",
        "imperial", "帝国理工", "ucl", "manchester", "曼彻斯特", "durham", "杜伦",
        "warwick", "bristol", "布里斯托", "southampton", "glasgow", "deepmind", "turing",
    ],
    "荷兰": [
        "荷兰", "netherlands", "dutch", "leiden", "莱顿", "amsterdam", "阿姆斯特丹",
        "delft", "代尔夫特", "tudelft", "utrecht", "乌得勒支", "groningen", "格罗宁根",
        "nijmegen", "qutech", "sron", "astron", "nikhef",
    ],
    "比利时": ["比利时", "belgium", "belgian", "brussels", "布鲁塞尔", "leuven", "鲁汶", "ghent", "根特"],
    "瑞典": ["瑞典", "sweden", "swedish", "stockholm", "斯德哥尔摩", "uppsala", "乌普萨拉", "lund", "隆德", "kth", "chalmers", "nordita"],
    "丹麦": ["丹麦", "denmark", "danish", "copenhagen", "哥本哈根", "aarhus", "奥胡斯", "nbi", "dawn", "dtu"],
    "挪威": ["挪威", "norway", "norwegian", "oslo", "奥斯陆", "bergen", "卑尔根", "ntnu"],
    "芬兰": ["芬兰", "finland", "finnish", "helsinki", "赫尔辛基", "aalto", "阿尔托", "turku"],
    "意大利": [
        "意大利", "italy", "italian", "rome", "罗马", "milan", "米兰", "padova", "padua",
        "帕多瓦", "bologna", "博洛尼亚", "trieste", "的里雅斯特", "florence", "佛罗伦萨",
        "pisa", "比萨", "sissa", "ictp", "inaf", "infn", "gran sasso",
    ],
    "西班牙": [
        "西班牙", "spain", "spanish", "madrid", "马德里", "barcelona", "巴塞罗那",
        "canary", "加那利", "tenerife", "iac", "icfo", "bsc", "ifae", "csic",
    ],
    "奥地利": ["奥地利", "austria", "austrian", "vienna", "维也纳", "ista", "innsbruck", "因斯布鲁克", "klosterneuburg"],
    "爱尔兰": ["爱尔兰", "ireland", "irish", "dublin", "都柏林", "dias", "trinity college"],
    "波兰": ["波兰", "poland", "polish", "warsaw", "华沙", "krakow", "克拉科夫"],
    "捷克": ["捷克", "czech", "prague", "布拉格"],
    "匈牙利": ["匈牙利", "hungary", "hungarian", "budapest", "布达佩斯", "elte"],
    "冰岛": ["冰岛", "iceland", "reykjavik", "雷克雅未克"],
    "葡萄牙": ["葡萄牙", "portugal", "lisbon", "里斯本", "porto"],
    "俄罗斯": ["俄罗斯", "russia", "russian", "moscow", "莫斯科", "skoltech", "mipt"],
    "美国": [
        "美国", "usa", "united states", "u.s.", "american", "boston", "波士顿",
        "cambridge, ma", "mit", "麻省理工", "harvard", "哈佛", "cfa", "caltech", "加州理工",
        "pasadena", "princeton", "普林斯顿", "stanford", "斯坦福", "berkeley", "伯克利",
        "stsci", "baltimore", "巴尔的摩", "chicago", "芝加哥", "fermilab", "slac", "noirlab",
        "nsf", "reu", "nasa", "cmu", "yale", "耶鲁", "columbia", "哥伦比亚大学", "nyu",
    ],
    "加拿大": [
        "加拿大", "canada", "canadian", "toronto", "多伦多", "vancouver", "温哥华",
        "montreal", "蒙特利尔", "waterloo", "滑铁卢", "mcgill", "麦吉尔", "ubc",
        "perimeter", "mila", "vector", "dunlap", "triumf",
    ],
    "日本": [
        "日本", "japan", "japanese", "tokyo", "东京", "kyoto", "京都", "osaka", "大阪",
        "okinawa", "冲绳", "sendai", "仙台", "nagoya", "名古屋", "tsukuba", "筑波",
        "oist", "naoj", "ipmu", "kavli ipmu", "utrip", "mext", "riken", "sokendai", "kek", "utokyo",
    ],
    "韩国": [
        "韩国", "korea", "korean", "seoul", "首尔", "daejeon", "大田", "pohang", "浦项",
        "kaist", "kasi", "ibs", "postech", "snu", "gks", "yonsei",
    ],
    "新加坡": ["新加坡", "singapore", "nus", "ntu", "a*star", "astar", "singa", "sutd"],
    "澳洲": [
        "澳洲", "澳大利亚", "australia", "australian", "canberra", "堪培拉", "sydney", "悉尼",
        "melbourne", "墨尔本", "perth", "珀斯", "anu", "csiro", "ozgrav", "swinburne", "icrar", "monash", "unsw",
    ],
    "澳大利亚": [
        "澳大利亚", "澳洲", "australia", "australian", "canberra", "堪培拉", "sydney", "悉尼",
        "melbourne", "墨尔本", "perth", "珀斯", "anu", "csiro", "ozgrav", "swinburne", "icrar", "monash", "unsw",
    ],
    "新西兰": ["新西兰", "new zealand", "auckland", "奥克兰", "wellington", "惠灵顿", "canterbury"],
    "智利": ["智利", "chile", "chilean", "santiago", "圣地亚哥", "alma", "paranal", "帕拉纳尔", "la silla", "atacama", "阿塔卡马"],
    "阿布扎比": ["阿布扎比", "abu dhabi", "nyuad", "mbzuai", "uae", "阿联酋"],
    "阿联酋": ["阿联酋", "uae", "united arab emirates", "abu dhabi", "阿布扎比", "dubai", "迪拜", "nyuad", "mbzuai"],
    "沙特": ["沙特", "saudi", "kaust", "vsrp", "thuwal", "riyadh"],
    "以色列": ["以色列", "israel", "weizmann", "technion", "tel aviv", "hebrew university"],
    "香港": ["香港", "hong kong", "hku", "港大", "cuhk", "港中文", "hkust", "港科大", "cityu", "城大", "polyu", "理大", "hkpfs"],
    "台湾": ["台湾", "taiwan", "taipei", "台北", "sinica", "中研院", "asiaa", "tigp", "ntu", "台大", "nthu"],
    "澳门": ["澳门", "macau", "macao", "must", "澳大"],

    # Opportunity Types & Stages
    "博士": ["博士", "博士生", "读博", "直博", "phd", "ph.d", "dphil", "doctoral", "doctorate", "studentship"],
    "博士生": ["博士", "博士生", "读博", "phd", "ph.d", "dphil", "doctoral", "studentship"],
    "读博": ["博士", "读博", "phd", "ph.d", "dphil", "doctoral", "doctorate", "studentship"],
    "硕士": ["硕士", "硕士生", "研究生", "读研", "master", "masters", "msc", "m.sc", "mphil", "m.a.", "m.s."],
    "硕士生": ["硕士", "硕士生", "读研", "master", "masters", "msc", "m.sc", "mphil"],
    "读研": ["硕士", "读研", "master", "masters", "msc", "m.sc", "graduate"],
    "本科生": ["本科", "本科生", "undergrad", "undergraduate", "bachelor", "reu", "utrip", "vsrp", "surf"],
    "本科": ["本科", "本科生", "undergrad", "undergraduate", "bachelor", "reu", "utrip", "vsrp", "surf"],
    "暑研": [
        "暑研", "暑期科研", "夏令营", "暑校", "暑期学校", "summer", "summer research",
        "summer school", "intern", "internship", "reu", "vsrp", "utrip", "sasp", "surf", "ospp", "gsoc",
    ],
    "暑期科研": ["暑研", "暑期科研", "summer", "summer research", "intern", "internship", "reu", "vsrp", "utrip", "surf"],
    "夏令营": ["夏令营", "暑校", "暑期学校", "暑研", "summer school", "summer camp", "summer"],
    "暑校": ["暑校", "暑期学校", "summer school", "workshop", "school"],
    "实习": ["实习", "intern", "internship", "summer", "trainee", "ospp", "gsoc", "lfx", "开源之夏", "暑研"],
    "校招": ["校招", "秋招", "春招", "应届", "campus", "graduate", "new grad", "entry level"],
    "博后": ["博后", "博士后", "postdoc", "postdoctoral", "post-doctoral", "research fellow", "fellowship", "research associate"],
    "博士后": ["博后", "博士后", "postdoc", "postdoctoral", "post-doctoral", "research fellow", "fellowship", "research associate"],
    "教职": ["教职", "faculty", "professor", "assistant professor", "tenure", "lecturer", "group leader", "pi"],
    "会议": ["会议", "学术会议", "国际会议", "研讨会", "conference", "workshop", "symposium", "summit", "colloquium", "school"],
    "竞赛": ["竞赛", "比赛", "黑客松", "competition", "challenge", "hackathon", "contest", "kaggle"],

    # Funding & Eligibility Concepts
    "全奖": ["全奖", "全额", "奖学金", "免学费", "公费", "full", "fully funded", "full funding", "fellowship", "scholarship", "tuition", "stipend"],
    "奖学金": ["奖学金", "全奖", "全额", "scholarship", "fellowship", "grant", "award", "stipend", "funded", "mext", "gks", "csc", "hkpfs", "singa"],
    "带薪": ["带薪", "薪资", "有薪", "津贴", "工资", "补助", "salary", "paid", "stipend", "allowance", "compensation"],
    "差旅": ["差旅", "包机票", "机票", "住宿", "食宿", "travel", "flight", "airfare", "accommodation", "housing", "lodging"],
    "包机票": ["包机票", "机票", "差旅", "往返机票", "flight", "airfare", "travel grant", "travel support"],
    "自费": ["自费", "无资助", "unfunded", "self-funded", "unpaid", "tuition fee"],
    "低gpa": ["gap", "postbac", "post-baccalaureate", "holistic", "gpa", "bridge"],
    "gap": ["gap", "postbac", "post-baccalaureate", "bridge", "毕业可申"],
    "免语言": ["无需雅思", "不需要雅思", "免托福", "免语言", "no toefl", "no ielts", "english proficiency"],
    "不需要日语": ["全英文", "无需日语", "不需要日语", "english", "oist", "utrip", "international"],
    "无需日语": ["全英文", "无需日语", "不需要日语", "english", "oist", "utrip", "international"],
    "全英文": ["全英文", "英文授课", "english", "international", "oist", "utrip"],

    # Research & Technical Domains
    "天文": [
        "天文", "天体", "天体物理", "宇宙学", "星系", "系外行星", "射电", "引力波", "黑洞", "望远镜",
        "astronomy", "astrophysics", "astro-ph", "cosmology", "galaxy", "galaxies", "exoplanet",
        "stellar", "radio", "gravitational wave", "black hole", "pulsar", "telescope", "eso", "alma", "stsci", "cfa", "naoj",
    ],
    "天体物理": ["天体物理", "天文", "宇宙学", "astrophysics", "astronomy", "astro-ph", "cosmology"],
    "宇宙学": ["宇宙学", "暴胀", "暗物质", "暗能量", "cosmology", "astro-ph.co", "dark matter", "dark energy", "cmb"],
    "引力波": ["引力波", "致密天体", "黑洞", "中子星", "多信使", "gravitational wave", "ligo", "virgo", "kagra", "ozgrav", "multi-messenger", "compact object", "pulsar"],
    "系外行星": ["系外行星", "行星科学", "exoplanet", "planetary", "astro-ph.ep", "habitable", "jwst"],
    "星系": ["星系", "活动星系核", "类星体", "galaxy", "galaxies", "agn", "quasar", "astro-ph.ga"],
    "物理": [
        "物理", "物理学", "量子", "高能", "粒子物理", "凝聚态", "光学", "核物理", "理论物理", "等离子体",
        "physics", "quantum", "particle", "hep", "high-energy", "condensed matter", "photonics", "optics", "nuclear", "plasma", "cern", "desy", "inspire",
    ],
    "量子": ["量子", "量子计算", "量子信息", "量子光学", "quantum", "quant-ph", "qubit", "qutech"],
    "高能": ["高能", "高能物理", "粒子物理", "hep", "high-energy", "particle", "collider", "neutrino", "中微子", "cern", "desy", "fermilab", "ihep"],
    "凝聚态": ["凝聚态", "超导", "拓扑", "材料", "condensed matter", "cond-mat", "superconduct", "material"],
    "人工智能": [
        "人工智能", "大模型", "机器学习", "深度学习", "自然语言处理", "计算机视觉", "强化学习", "具身智能", "智能体",
        "ai", "artificial intelligence", "llm", "large language model", "machine learning", "deep learning",
        "nlp", "computer vision", "reinforcement learning", "robotics", "agent", "multimodal", "cs.ai", "cs.lg", "cs.cl", "cs.cv",
    ],
    "大模型": ["大模型", "语言模型", "智能体", "llm", "foundation model", "language model", "agent", "rag", "multimodal", "nlp", "cs.cl"],
    "机器学习": ["机器学习", "深度学习", "人工智能", "machine learning", "deep learning", "cs.lg", "cs.ai", "neural"],
    "计算机": ["计算机", "软件", "算法", "开源", "系统", "computer science", "software", "algorithm", "open source", "systems", "ospp", "gsoc", "cs."],
    "开源": ["开源", "开源之夏", "open source", "opensource", "ospp", "gsoc", "lfx", "github", "summer of code"],
}

# Macro-regions expand downward ("欧洲" -> UK/France/Germany), never upward ("UK" -x-> France/Germany)
_MACRO_REGION_KEYS = frozenset(
    {
        "欧洲", "西欧", "北欧", "中欧", "南欧", "北美", "亚洲", "东亚",
        "港澳台", "海外", "澳新", "中东", "拉美", "南美",
    }
)

# Sort concept keys longest-first so "天体物理" matches before "天文" / "物理", "博士后" before "博士"
_SORTED_CONCEPT_KEYS: list[str] = sorted(CONCEPT_SYNONYMS.keys(), key=len, reverse=True)

_FILLER_PREFIX_RE = re.compile(
    r"^(?:[\s,，。！？!?、；;：:…~～\-—]+|"
    r"呃+|嗯+|啊+|噢+|哦+|诶+|唉+|那个|就是说?|请问一下|请问|麻烦你?|劳驾|你好|嗨|哈喽|"
    r"请?帮我|给我|替我|能不能|可不可以|可以帮我|麻烦帮我|"
    r"我想|我想要|我希望|我需要|我打算|我准备|正在|"
    r"找一下|搜一下|查一下|看一下|筛一下|筛选一下|盘点一下|整理一下|列一下|列出|"
    r"找一找|搜一搜|查一查|看一看|找找|搜搜|查查|看看|寻找|查找|搜索|查询|检索|筛选|"
    r"推荐一下|推荐几个|推荐一些|推荐点|介绍几个|介绍一些|"
    r"有没有什么|有没有|有啥|有什么|有哪些|哪里有|哪儿有|库里有|这里有|"
    r"关于|有关|针对|面向)+",
    re.IGNORECASE,
)

_FILLER_SUFFIX_RE = re.compile(
    r"(?:[\s,，。！？!?、；;：:…~～]+|"
    r"方面的(?:机会|项目|岗位|职位|招生|信息)|"
    r"相关的?(?:机会|项目|岗位|职位|招生|信息)|"
    r"有关的?(?:机会|项目|岗位|职位|招生|信息)|"
    r"这一类(?:的)?(?:机会|项目)?|"
    r"之类的?(?:机会|项目)?|"
    r"的(?:机会|项目|岗位|职位|工作|招生|申请|信息|列表|推荐|汇总)|"
    r"有哪些|有什么|有吗|好吗|可以吗|行吗|怎么样|如何|谢谢你?|多谢|"
    r"[呢吗吧呀啊哦噢哇啦哈呐])+?$",
    re.IGNORECASE,
)

_NEG_CLAUSE_RE = re.compile(
    r"(?:不含|不包括|排除|除去|除了|不看|不考虑|不要|非|without\s+|exclude\s+|not\s+|(?<=\s)-)"
    r"([a-zA-Z]{2,18}|[\u4e00-\u9fff]{1,8})",
    re.IGNORECASE,
)
# Do NOT treat "不要雅思/托福/日语/GRE/申请费" as excluding a country/opportunity!
_NEG_FALSE_POSITIVE_RE = re.compile(
    r"^(?:雅思|托福|语言|日语|法语|德语|韩语|英语|gre|gmat|toefl|ielts|申请费|版面费|推荐信|面试|套磁)",
    re.IGNORECASE,
)

_OPEN_ONLY_RE = re.compile(r"(?:未截止|未过期|没截止|没过期|还能申|可申请|正在招|开放中)")
_NATURAL_LANG_HINT_RE = re.compile(
    r"(?:帮我|我想|有没有|哪些|什么|怎么|如何|适合|不需要|无需|免|友好|推荐|或者|还是|比较|最|包机票|包住宿|低gpa)",
    re.IGNORECASE,
)
_CJK_PARTICLE_SPLIT_RE = re.compile(
    r"[\s,，。！？!?、；;：:/\\|()（）\[\]【】「」『』《》<>\"'“”‘’+＋&＆]+|"
    r"(?:不需要|无需|不用|不限|适合于?|面向|针对|友好|要求|条件|可以申|能申)+|"
    r"[的地得和与跟及或以及在去到里中内上下个条项类种些]+"
)
_LATIN_TOK_RE = re.compile(r"[a-zA-Z0-9+#.*-]{2,28}")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")

_STOP_TOKENS = frozenset(
    {
        "项目", "机会", "岗位", "职位", "信息", "申请", "方向", "相关", "有关", "方面",
        "一些", "几个", "所有", "全部", "目前", "现在", "最新", "今年", "明年", "帮忙",
        "一下", "看看", "找找", "推荐", "什么", "哪些", "有没有", "需要", "适合", "可以",
        "the", "and", "for", "with", "from", "in", "on", "at", "to", "of", "or",
        "program", "programs", "opportunity", "opportunities", "project", "projects",
    }
)


def normalize_spoken_query(raw_query: str) -> dict[str, Any]:
    """Clean spoken fillers, extract negative constraints & decompose into bilingual intent clauses."""
    raw = (raw_query or "").strip()
    if not raw:
        return {
            "raw": "",
            "cleaned": "",
            "clauses": [],
            "flat_tokens": [],
            "exclude_terms": [],
            "only_open": False,
            "is_natural_language": False,
        }

    is_nl = bool(_NATURAL_LANG_HINT_RE.search(raw)) or len(raw) >= 10
    only_open = bool(_OPEN_ONLY_RE.search(raw))

    # 1. Extract explicit exclusions ("不含美国", "不要自费", "排除英国") before stripping text
    exclude_terms: list[str] = []
    working = raw
    for m in list(_NEG_CLAUSE_RE.finditer(working)):
        neg_target = m.group(1).strip().lower()
        if not neg_target or _NEG_FALSE_POSITIVE_RE.search(neg_target):
            continue
        # Trim trailing particles like "的"
        neg_target = re.sub(r"[的呢吗吧呀啊]+$", "", neg_target)
        if not neg_target:
            continue
        if neg_target in CONCEPT_SYNONYMS:
            exclude_terms.extend([neg_target, *CONCEPT_SYNONYMS[neg_target][:8]])
        else:
            exclude_terms.append(neg_target)
        working = working.replace(m.group(0), " ")
    exclude_terms = list(dict.fromkeys(t.lower() for t in exclude_terms if t))

    if only_open:
        working = _OPEN_ONLY_RE.sub(" ", working)

    # 2. Strip conversational spoken prefixes & suffixes (up to 3 passes for nested phrasing)
    cleaned = working.strip()
    for _ in range(3):
        nxt = _FILLER_PREFIX_RE.sub("", cleaned).strip()
        nxt = _FILLER_SUFFIX_RE.sub("", nxt).strip()
        if nxt == cleaned:
            break
        cleaned = nxt

    # Fallback if query was purely "有哪些项目" -> cleaned became empty
    if not cleaned:
        cleaned = re.sub(r"^[\s,，。！？!?呃嗯啊噢哦]+|[\s,，。！？!?呢吗吧呀啊]+$", "", working).strip()

    low_clean = cleaned.lower()

    # 3. Concept-first extraction (longest-match covering so "博士后" doesn't also trigger "博士")
    clauses: list[dict[str, Any]] = []
    residual = low_clean
    seen_concepts: set[str] = set()

    for ckey in _SORTED_CONCEPT_KEYS:
        ck_low = ckey.lower()
        # Word-boundary guard for short ASCII keys like "ai", "gap"
        if ck_low.isascii():
            pat = re.compile(rf"(?<![a-z0-9]){re.escape(ck_low)}(?![a-z0-9])", re.IGNORECASE)
            if not pat.search(residual):
                continue
            residual = pat.sub(" ", residual)
        else:
            if ck_low not in residual:
                continue
            residual = residual.replace(ck_low, " ")

        if ckey not in seen_concepts:
            seen_concepts.add(ckey)
            aliases = list(dict.fromkeys([ck_low, *[s.lower() for s in CONCEPT_SYNONYMS[ckey]]]))
            clauses.append({"label": ckey, "aliases": aliases, "is_concept": True})

    # 4. Also check if raw English alias words (like "france", "cern", "oist", "astrophysics", "phd") were typed directly!
    for seg in _CJK_PARTICLE_SPLIT_RE.split(residual):
        seg = seg.strip()
        if not seg:
            continue
        for lat in _LATIN_TOK_RE.findall(seg):
            lat_l = lat.lower().strip(".-")
            if len(lat_l) < 2 or lat_l in _STOP_TOKENS:
                continue
            # Expand if it matches a primary English synonym (e.g. "france" -> "法国" synonyms),
            # without expanding a country upward into an entire continent ("uk" must not expand to "欧洲")
            matched_aliases = [lat_l]
            for ckey, syns in CONCEPT_SYNONYMS.items():
                syns_l = [s.lower() for s in syns]
                if (
                    lat_l == ckey.lower()
                    or (syns_l and lat_l == syns_l[0])
                    or (ckey not in _MACRO_REGION_KEYS and lat_l in syns_l[:4])
                ):
                    matched_aliases.extend([ckey.lower(), *syns_l])
            clauses.append(
                {
                    "label": lat,
                    "aliases": list(dict.fromkeys(matched_aliases)),
                    "is_concept": len(matched_aliases) > 1,
                }
            )

        # Remaining CJK runs not in CONCEPT_SYNONYMS (e.g. "西湖", "多信使", "脉冲星", "津贴")
        only_cjk = _LATIN_TOK_RE.sub(" ", seg)
        for cjk in _CJK_RUN_RE.findall(only_cjk):
            if cjk in _STOP_TOKENS or len(cjk) < 2:
                continue
            if len(cjk) <= 3:
                clauses.append({"label": cjk, "aliases": [cjk], "is_concept": False})
            else:
                # Keep full phrase + 2-char overlapping bigrams (excluding stop bigrams) so long CJK phrases never fail
                bigrams = [
                    cjk[i : i + 2]
                    for i in range(len(cjk) - 1)
                    if cjk[i : i + 2] not in _STOP_TOKENS
                ]
                clauses.append(
                    {
                        "label": cjk,
                        "aliases": list(dict.fromkeys([cjk, *bigrams])),
                        "is_concept": False,
                    }
                )

    # Deduplicate clauses preserving order
    unique_clauses: list[dict[str, Any]] = []
    seen_labels: set[str] = set()
    for cl in clauses:
        lbl = str(cl["label"]).lower()
        if lbl not in seen_labels:
            seen_labels.add(lbl)
            unique_clauses.append(cl)

    flat_tokens: list[str] = []
    for cl in unique_clauses:
        flat_tokens.extend(cl["aliases"])
    flat_tokens = list(dict.fromkeys(flat_tokens))

    return {
        "raw": raw,
        "cleaned": cleaned,
        "clauses": unique_clauses,
        "flat_tokens": flat_tokens,
        "exclude_terms": exclude_terms,
        "only_open": only_open,
        "is_natural_language": is_nl,
    }


def _alias_in_text(alias: str, text_low: str) -> bool:
    if not alias:
        return False
    if alias == "尼斯":
        # Guard against "突尼斯" (Tunisia) and "威尼斯" (Venice, Italy)
        return bool(re.search(r"(?<![突威])尼斯", text_low))
    # All ASCII words <= 8 chars ("paris", "rome", "bern", "uk", "ai", "cern", "ista") use word boundaries
    # so "paris" never matches "comparison", "rome" never matches "spectrometer", and "uk" never matches "tsukuba"!
    if alias.isascii() and not alias.endswith(".") and len(alias) <= 8:
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", text_low))
    return alias in text_low


def score_opportunity_against_parsed(
    opp: Opportunity,
    parsed: dict[str, Any],
    *,
    category_label: str = "",
) -> tuple[float, float, list[str]]:
    """Return (weighted_score, clause_coverage_0_to_1, matched_clause_labels).

    Returns (-1.0, 0.0, []) when excluded by negative constraints or expired under `only_open`.
    """
    if parsed.get("only_open"):
        days = _deadline_days(opp.deadline)
        if days is not None and days < 0:
            return (-1.0, 0.0, [])

    title_zone = f"{opp.zh_title or ''} {opp.title or ''}".lower()
    meta_zone = (
        f"{opp.location or ''} {opp.institution or ''} {opp.platform or ''} "
        f"{opp.category or ''} {category_label} {opp.subfield or ''} {opp.subfield_label or ''} "
        f"{opp.funding_tier or ''} {' '.join(opp.tags or [])}"
    ).lower()
    cond_zone = (
        f"{opp.funding or ''} {opp.eligibility or ''} {opp.zh_oneliner or ''} "
        f"{' '.join(opp.stage_tags or [])} {opp.user_note or ''}"
    ).lower()
    body_zone = f"{(opp.summary or '')[:900]} {(opp.detail_text or '')[:1000]} {opp.evidence_quote or ''}".lower()

    # Check negative constraints against primary zones
    primary_blob = f"{title_zone} {meta_zone} {opp.funding or ''}".lower()
    for neg in parsed.get("exclude_terms") or []:
        if _alias_in_text(neg, primary_blob):
            return (-1.0, 0.0, [])

    clauses: list[dict[str, Any]] = parsed.get("clauses") or []
    if not clauses:
        # Pure open-only or generic query ("有哪些未截止的项目")
        if parsed.get("only_open") or parsed.get("exclude_terms"):
            return (10.0, 1.0, ["符合筛选条件"])
        raw_low = str(parsed.get("cleaned") or parsed.get("raw") or "").lower()
        if raw_low and raw_low in f"{primary_blob} {cond_zone} {body_zone}":
            return (15.0, 1.0, [raw_low])
        return (0.0, 0.0, [])

    total_score = 0.0
    matched_labels: list[str] = []

    for cl in clauses:
        aliases: list[str] = cl["aliases"]
        clause_best = 0.0
        for idx, al in enumerate(aliases):
            # Primary concept label / top synonyms get slightly higher specificity than distant city aliases
            spec = 1.0 if idx < 3 else 0.85
            if _alias_in_text(al, title_zone):
                clause_best = max(clause_best, 68.0 * spec)
            if _alias_in_text(al, meta_zone):
                clause_best = max(clause_best, 62.0 * spec)
            if clause_best < 30.0 and _alias_in_text(al, cond_zone):
                clause_best = max(clause_best, 22.0 * spec)
            if clause_best < 16.0 and _alias_in_text(al, body_zone):
                clause_best = max(clause_best, 12.0 * spec)
        if clause_best > 0:
            total_score += clause_best
            matched_labels.append(str(cl["label"]))

    coverage = len(matched_labels) / len(clauses)
    # Strong bonus when every single intent clause in a multi-clause query is satisfied
    if len(clauses) >= 2 and coverage >= 0.999:
        total_score += 45.0 * len(clauses)

    return (round(total_score, 2), coverage, matched_labels)


def hybrid_search_opportunities(
    db: Session,
    *,
    query: str,
    respect_region_policy: bool = True,
    limit: int = 80,
) -> dict[str, Any]:
    """Fast deterministic bilingual search across all active opportunities (0ms LLM cost)."""
    parsed = normalize_spoken_query(query)
    profile = get_profile(db)
    memory = get_memory(db)
    cats = {c["key"]: c["label"] for c in get_effective_categories(db)}
    region_mode = str(profile.get("region_mode") or "global")
    exclude_regions = list(profile.get("exclude_regions") or [])

    rows = (
        db.execute(
            select(Opportunity)
            .options(contains_eager(Opportunity.source))
            .join(Source, Source.id == Opportunity.source_id)
            .where(
                Opportunity.active.is_(True),
                Opportunity.user_status != "hidden",
                Opportunity.fit_label != "irrelevant",
                Source.enabled.is_(True),
                Source.lifecycle_status.in_(["ACTIVE", "PROBATION"]),
            )
        )
        .scalars()
        .all()
    )

    full_hits: list[tuple[Opportunity, float, int, int, list[str]]] = []
    partial_hits: list[tuple[Opportunity, float, float, int, int, list[str]]] = []
    cross_region_hits: list[tuple[Opportunity, float, int, list[str]]] = []

    for opp in rows:
        blob = f"{opp.zh_title or ''} {opp.title or ''} {opp.institution or ''} {opp.location or ''} {(opp.summary or '')[:300]}"
        in_region = matches_region_policy(
            text_blob=blob,
            region_mode=region_mode,
            exclude_regions=exclude_regions,
        )
        cat_lbl = cats.get(opp.category, opp.category)
        lex_score, coverage, matched_lbls = score_opportunity_against_parsed(
            opp, parsed, category_label=cat_lbl
        )
        if lex_score <= 0:
            continue

        ms, _ = compute_profile_match(opp, profile, memory=memory)
        hs, _ht, _sc, _hr = compute_opportunity_heat(opp, match_score=ms)
        combined = lex_score + ms * 0.25 + hs * 0.1

        if respect_region_policy and not in_region:
            if coverage >= 0.999 or (len(parsed["clauses"]) <= 1 and coverage > 0):
                cross_region_hits.append((opp, combined, ms, matched_lbls))
            continue

        if coverage >= 0.999 or len(parsed["clauses"]) <= 1:
            full_hits.append((opp, combined, ms, hs, matched_lbls))
        elif coverage >= 0.5:
            partial_hits.append((opp, coverage, combined, ms, hs, matched_lbls))

    full_hits.sort(key=lambda x: (x[1], x[2], x[3], x[0].id), reverse=True)
    partial_hits.sort(key=lambda x: (x[1], x[2], x[3], x[0].id), reverse=True)
    cross_region_hits.sort(key=lambda x: (x[1], x[2], x[0].id), reverse=True)

    # Prefer strict AND matches; only blend partial matches when strict AND yields 0
    selected: list[dict[str, Any]] = []
    exact_mode = True
    if full_hits:
        for opp, sc, ms, hs, lbls in full_hits[:limit]:
            selected.append(
                {
                    "opp": opp,
                    "score": round(sc, 1),
                    "match_score": ms,
                    "heat_score": hs,
                    "highlights": lbls,
                    "exact": True,
                }
            )
    elif partial_hits:
        exact_mode = False
        for opp, _cov, sc, ms, hs, lbls in partial_hits[: min(limit, 15)]:
            selected.append(
                {
                    "opp": opp,
                    "score": round(sc, 1),
                    "match_score": ms,
                    "heat_score": hs,
                    "highlights": lbls,
                    "exact": False,
                }
            )

    return {
        "parsed": parsed,
        "results": selected,
        "exact_mode": exact_mode,
        "cross_region_count": len(cross_region_hits),
        "cross_region_samples": [x[0] for x in cross_region_hits[:5]],
        "total_pool": len(rows),
    }


def smart_search_opportunities(
    db: Session,
    *,
    query: str,
    use_llm: bool = True,
    limit: int = 40,
    client_override: LLMClient | None = None,
) -> dict[str, Any]:
    """Two-tier Smart Search: instant bilingual hybrid engine + LLM semantic understanding & reranking."""
    clean_q = (query or "").strip()
    if not clean_q:
        return {
            "ok": True,
            "mode": "empty",
            "query": "",
            "cleaned_query": "",
            "matched_ids": [],
            "reasons_by_id": {},
            "summary": "",
            "cross_region_count": 0,
            "suggest_discover_goal": "",
        }

    hybrid = hybrid_search_opportunities(db, query=clean_q, respect_region_policy=True, limit=max(limit, 48))
    parsed = hybrid["parsed"]
    local_results = hybrid["results"]
    cross_cnt = hybrid["cross_region_count"]
    cleaned_q = parsed["cleaned"] or clean_q

    matched_ids = [r["opp"].id for r in local_results[:limit]]
    reasons_by_id: dict[str, str] = {
        str(r["opp"].id): ("命中：" + " · ".join(r["highlights"][:3])) if r["highlights"] else "关键词相关"
        for r in local_results[:limit]
    }

    clause_str = " + ".join(c["label"] for c in parsed["clauses"]) or cleaned_q
    if local_results:
        if hybrid["exact_mode"]:
            local_summary = f"已为你检索「{clause_str}」，匹配到 {len(matched_ids)} 条相关机会。"
        else:
            local_summary = f"未找到同时满足全部条件的条目，已展示 {len(matched_ids)} 条部分匹配「{clause_str}」的机会。"
    else:
        local_summary = f"本地库暂未找到匹配「{clause_str}」的机会。"
    if cross_cnt > 0 and len(matched_ids) == 0:
        local_summary += f"（另有 {cross_cnt} 条匹配项目因当前地区范围设置被过滤，可在偏好设置切换为「全球」）"

    suggest_goal = cleaned_q if len(matched_ids) < 3 and len(cleaned_q) >= 2 else ""

    llm_cfg = get_llm_raw(db)
    client = client_override
    if client is None and use_llm and llm_cfg["has_api_key"]:
        client = LLMClient(
            base_url=llm_cfg["base_url"],
            api_key=llm_cfg["effective_api_key"],
            model=llm_cfg["model"],
            timeout=18.0,
        )

    if client is None:
        return {
            "ok": True,
            "mode": "hybrid_local",
            "query": clean_q,
            "cleaned_query": cleaned_q,
            "interpreted_tags": [c["label"] for c in parsed["clauses"]],
            "matched_ids": matched_ids,
            "reasons_by_id": reasons_by_id,
            "summary": local_summary,
            "cross_region_count": cross_cnt,
            "suggest_discover_goal": suggest_goal,
        }

    # Build candidate pool for LLM semantic reranking:
    # Include top local matches + top overall items (when local hits < 15) so pure semantic queries
    # like "不需要日语适合本科低GPA的亚洲项目" can still discover implicit matches!
    cand_opps: list[Opportunity] = [r["opp"] for r in local_results[:36]]
    seen_cids = {o.id for o in cand_opps}

    if len(cand_opps) < 28:
        profile = get_profile(db)
        region_mode = str(profile.get("region_mode") or "global")
        exclude_regions = list(profile.get("exclude_regions") or [])
        extra_rows = (
            db.execute(
                select(Opportunity)
                .join(Source, Source.id == Opportunity.source_id)
                .where(
                    Opportunity.active.is_(True),
                    Opportunity.user_status != "hidden",
                    Opportunity.fit_label != "irrelevant",
                    Source.enabled.is_(True),
                    Source.lifecycle_status.in_(["ACTIVE", "PROBATION"]),
                )
                .order_by(Opportunity.fit_score.desc(), Opportunity.id.desc())
                .limit(60)
            )
            .scalars()
            .all()
        )
        for eo in extra_rows:
            if eo.id in seen_cids:
                continue
            blob = f"{eo.zh_title or ''} {eo.title or ''} {eo.institution or ''} {eo.location or ''}"
            if not matches_region_policy(text_blob=blob, region_mode=region_mode, exclude_regions=exclude_regions):
                continue
            cand_opps.append(eo)
            seen_cids.add(eo.id)
            if len(cand_opps) >= 38:
                break

    if not cand_opps:
        return {
            "ok": True,
            "mode": "ai_semantic",
            "query": clean_q,
            "cleaned_query": cleaned_q,
            "interpreted_tags": [c["label"] for c in parsed["clauses"]],
            "matched_ids": [],
            "reasons_by_id": {},
            "summary": local_summary,
            "cross_region_count": cross_cnt,
            "suggest_discover_goal": cleaned_q,
        }

    # Check in-memory LRU cache
    fp_raw = "|".join(f"{o.id}:{o.content_hash[:8]}" for o in cand_opps)
    cache_key = hashlib.sha256(
        f"{clean_q.lower()}|{llm_cfg.get('model')}|{cross_cnt}|{fp_raw}".encode()
    ).hexdigest()[:32]
    if client_override is None and cache_key in _SMART_CACHE:
        _SMART_CACHE.move_to_end(cache_key)
        return dict(_SMART_CACHE[cache_key])

    cand_lines = []
    valid_id_set: set[int] = set()
    for o in cand_opps:
        valid_id_set.add(o.id)
        ft = o.funding_tier if o.funding_tier and o.funding_tier != "unknown" else infer_funding_tier(o.funding)
        cand_lines.append(
            f"id={o.id} | cat={o.category} | sf={o.subfield_label or o.subfield or ''} | "
            f"title={o.zh_title or o.title} | orig={o.title[:65]} | inst={o.institution[:45]} | "
            f"loc={o.location[:36]} | dl={o.deadline or '见官网'} | fund={ft}:{o.funding[:48]} | "
            f"elig={o.eligibility[:60]} | flags={o.red_flags} | note={(o.zh_oneliner or o.summary or '')[:80]}"
        )

    sys_prompt = (
        "你是「机会雷达」的 AI 语义检索引擎。用户可能输入自然语言或口语语音转写（如「呃帮我找一下法国的项目」「不需要日语包机票的亚洲暑研」）。\n"
        "请从 `<candidates>` 中精准挑出**真正符合用户真实意图**的机会 ID（按相关性从高到低排序，最多选前 24 条），严禁把不相关的国家或错位阶段凑数选入！\n"
        "规则：\n"
        "1. 严格核对国家/地区归属（如搜「法国」只选法国或明确含法国机构的欧洲联合项目；搜「欧洲」可选英国/德国/瑞士/法国/荷兰/北欧/南欧及 ESO/CERN）。\n"
        "2. 严格核对阶段、方向、资助与排除条件（如「不要自费」则剔除 self_funded；「不含英国」剔除英国项目；「未截止」剔除已过期项目）。\n"
        "3. `reasons` 仅需为排名前 8 的 ID 写极简命中点（≤12字），其余 ID 无需写进 `reasons` 以保持极速响应！\n"
        "4. 如果候选里确实没有符合条件的项目，`matched_ids` 返回 `[]`，并在 `discover_goal` 给出简短补源关键词（如 `法国 天体物理 全奖博士`）。\n"
        "5. 只输出严格合法 JSON：\n"
        '{"interpreted_tags": ["法国", "天体物理"], '
        '"matched_ids": [12, 8], '
        '"reasons": {"12": "≤12字命中理由"}, '
        '"summary": "1句干练中文总结筛出结果与分布(≤50字)", '
        '"discover_goal": "若结果少于3条给出补源方向词，否则留空"}'
    )

    try:
        resp = client.chat(
            [
                {"role": "system", "content": sys_prompt},
                {
                    "role": "user",
                    "content": (
                        f"用户原始搜索：「{clean_q}」（归一化意图：{clause_str}）\n"
                        "<candidates>\n" + "\n".join(cand_lines) + "\n</candidates>"
                    ),
                },
            ],
            json_mode=True,
            temperature=0.1,
            max_tokens=1400,
        )
        obj = extract_json_object(resp.content)
        ai_ids: list[int] = []
        for raw_id in obj.get("matched_ids") or []:
            try:
                oid = int(raw_id)
            except (TypeError, ValueError):
                continue
            if oid in valid_id_set and oid not in ai_ids:
                ai_ids.append(oid)

        raw_reasons = obj.get("reasons") if isinstance(obj.get("reasons"), dict) else {}
        ai_reasons: dict[str, str] = {}
        for oid in ai_ids:
            r_txt = str(raw_reasons.get(str(oid)) or raw_reasons.get(oid) or reasons_by_id.get(str(oid)) or "").strip()[:36]
            if r_txt:
                ai_reasons[str(oid)] = r_txt

        ai_tags = [str(t).strip()[:18] for t in (obj.get("interpreted_tags") or []) if str(t).strip()][:5]
        if not ai_tags:
            ai_tags = [c["label"] for c in parsed["clauses"]]

        ai_summary = str(obj.get("summary") or "").strip()[:140] or local_summary
        if cross_cnt > 0 and len(ai_ids) == 0 and "地区" not in ai_summary:
            ai_summary += f"（另有 {cross_cnt} 条匹配项目因当前地区范围设置被隐藏）"

        disc_goal = str(obj.get("discover_goal") or "").strip()[:80]
        if not disc_goal and len(ai_ids) < 3:
            disc_goal = " ".join(ai_tags) or cleaned_q

        out = {
            "ok": True,
            "mode": "ai_semantic",
            "query": clean_q,
            "cleaned_query": cleaned_q,
            "interpreted_tags": ai_tags,
            "matched_ids": ai_ids[:limit],
            "reasons_by_id": ai_reasons,
            "summary": ai_summary,
            "cross_region_count": cross_cnt,
            "suggest_discover_goal": disc_goal if len(ai_ids) < 3 else "",
        }
        if client_override is None:
            _SMART_CACHE[cache_key] = out
            while len(_SMART_CACHE) > _SMART_CACHE_MAX:
                _SMART_CACHE.popitem(last=False)
        return out
    except Exception as exc:  # noqa: BLE001
        logger.debug("smart_search llm fallback to hybrid_local: %s", exc)
        return {
            "ok": True,
            "mode": "hybrid_local",
            "query": clean_q,
            "cleaned_query": cleaned_q,
            "interpreted_tags": [c["label"] for c in parsed["clauses"]],
            "matched_ids": matched_ids,
            "reasons_by_id": reasons_by_id,
            "summary": local_summary,
            "cross_region_count": cross_cnt,
            "suggest_discover_goal": suggest_goal,
        }
