import type { BriefingArticle } from "../types";
import { formatDeadline } from "./opportunity";

/**
 * Instant 0ms client-side bilingual smart search + spoken-intent cleaner.
 * Works identically across ReadingDesk (Simple Mode), OpportunityBoard (Full Mode), and CommandPalette,
 * and seamlessly pairs with backend `POST /api/v1/search/smart` when an LLM API key is configured.
 */

const CONCEPT_SYNONYMS: Record<string, string[]> = {
  欧洲: [
    "europe", "uk", "united kingdom", "england", "scotland", "ireland", "germany", "switzerland",
    "france", "netherlands", "belgium", "sweden", "denmark", "norway", "finland", "iceland", "spain", "italy",
    "austria", "poland", "czech", "hungary", "portugal", "eso", "cern", "德国", "英国", "瑞士", "法国", "荷兰",
    "比利时", "瑞典", "丹麦", "挪威", "芬兰", "冰岛", "西班牙", "意大利", "奥地利", "波兰", "捷克", "匈牙利", "爱尔兰",
  ],
  西欧: ["france", "netherlands", "belgium", "uk", "ireland", "法国", "荷兰", "比利时", "英国", "爱尔兰"],
  北欧: ["sweden", "denmark", "norway", "finland", "iceland", "nordita", "瑞典", "丹麦", "挪威", "芬兰", "冰岛"],
  中欧: ["germany", "switzerland", "austria", "poland", "czech", "德国", "瑞士", "奥地利", "波兰", "捷克"],
  南欧: ["italy", "spain", "portugal", "greece", "意大利", "西班牙", "葡萄牙", "希腊"],
  北美: ["usa", "united states", "canada", "美国", "加拿大"],
  亚洲: ["asia", "japan", "korea", "singapore", "china", "hong kong", "taiwan", "日本", "韩国", "新加坡", "中国", "香港", "台湾"],
  港澳台: ["hong kong", "macau", "macao", "taiwan", "taipei", "hku", "cuhk", "hkust", "sinica", "香港", "澳门", "台湾", "台北"],
  国内: ["china", "chinese", "beijing", "shanghai", "shenzhen", "hangzhou", "nanjing", "hefei", "中国", "大陆", "内地", "北京", "上海", "深圳", "杭州", "南京", "中科院", "清华", "北大"],
  大陆: ["china", "beijing", "shanghai", "shenzhen", "hangzhou", "中国大陆", "中国内地", "北京", "上海", "深圳", "中科院", "清华", "北大"],
  澳新: ["australia", "new zealand", "anu", "sydney", "melbourne", "auckland", "澳大利亚", "澳洲", "新西兰"],
  中东: ["middle east", "abu dhabi", "nyuad", "mbzuai", "uae", "dubai", "saudi", "kaust", "qatar", "israel", "阿联酋", "阿布扎比", "迪拜", "沙特", "卡塔尔", "以色列"],
  拉美: ["chile", "brazil", "argentina", "alma", "paranal", "noirlab", "智利", "巴西", "阿根廷"],
  南美: ["chile", "brazil", "argentina", "alma", "paranal", "noirlab", "智利", "巴西", "阿根廷"],

  法国: ["法国", "france", "paris", "巴黎", "saclay", "巴黎萨克雷", "cnrs", "inria", "iap", "cea", "sorbonne", "psl", "polytechnique", "grenoble", "格勒诺布尔", "lyon", "里昂", "marseille", "马赛", "toulouse", "图卢兹", "nice, france", "尼斯", "mistral", "lapth", "annecy", "阿讷西"],
  瑞士: ["瑞士", "switzerland", "swiss", "zurich", "苏黎世", "geneva", "日内瓦", "lausanne", "洛桑", "bern", "伯尔尼", "basel", "eth", "ethz", "epfl", "cern"],
  德国: ["德国", "germany", "german", "munich", "慕尼黑", "garching", "加兴", "heidelberg", "海德堡", "bonn", "波恩", "berlin", "柏林", "hamburg", "汉堡", "potsdam", "波茨坦", "max planck", "马普", "mpg", "mpia", "mpe", "mpa", "mpifr", "desy", "imprs", "daad", "aip"],
  英国: ["英国", "uk", "united kingdom", "england", "scotland", "london", "伦敦", "oxford", "牛津", "cambridge", "剑桥", "edinburgh", "爱丁堡", "imperial", "帝国理工", "ucl", "manchester", "曼彻斯特", "durham", "杜伦", "warwick", "bristol", "deepmind"],
  荷兰: ["荷兰", "netherlands", "dutch", "leiden", "莱顿", "amsterdam", "阿姆斯特丹", "delft", "代尔夫特", "utrecht", "groningen", "格罗宁根", "qutech", "sron", "astron"],
  比利时: ["比利时", "belgium", "brussels", "布鲁塞尔", "leuven", "鲁汶", "ghent"],
  瑞典: ["瑞典", "sweden", "stockholm", "斯德哥尔摩", "uppsala", "乌普萨拉", "lund", "隆德", "kth", "nordita"],
  丹麦: ["丹麦", "denmark", "copenhagen", "哥本哈根", "aarhus", "奥胡斯", "nbi", "dawn"],
  挪威: ["挪威", "norway", "oslo", "奥斯陆", "bergen"],
  芬兰: ["芬兰", "finland", "helsinki", "赫尔辛基", "aalto", "阿尔托"],
  意大利: ["意大利", "italy", "rome", "罗马", "milan", "米兰", "padova", "帕多瓦", "bologna", "博洛尼亚", "trieste", "的里雅斯特", "sissa", "ictp", "inaf", "infn"],
  西班牙: ["西班牙", "spain", "madrid", "马德里", "barcelona", "巴塞罗那", "canary", "加那利", "iac", "icfo", "bsc"],
  奥地利: ["奥地利", "austria", "vienna", "维也纳", "ista", "innsbruck"],
  匈牙利: ["匈牙利", "hungary", "budapest", "布达佩斯", "elte"],
  冰岛: ["冰岛", "iceland", "reykjavik", "雷克雅未克"],
  爱尔兰: ["爱尔兰", "ireland", "dublin", "都柏林", "dias"],
  美国: ["美国", "usa", "united states", "boston", "波士顿", "mit", "麻省理工", "harvard", "哈佛", "cfa", "caltech", "加州理工", "princeton", "普林斯顿", "stanford", "斯坦福", "berkeley", "stsci", "baltimore", "fermilab", "noirlab", "nsf", "reu", "nasa", "cmu"],
  加拿大: ["加拿大", "canada", "toronto", "多伦多", "vancouver", "温哥华", "montreal", "蒙特利尔", "waterloo", "滑铁卢", "mcgill", "perimeter", "mila", "vector", "dunlap"],
  日本: ["日本", "japan", "tokyo", "东京", "kyoto", "京都", "osaka", "大阪", "okinawa", "冲绳", "sendai", "仙台", "nagoya", "oist", "naoj", "ipmu", "utrip", "mext", "riken", "sokendai", "kek"],
  韩国: ["韩国", "korea", "seoul", "首尔", "daejeon", "大田", "kaist", "kasi", "ibs", "postech", "snu", "gks"],
  新加坡: ["新加坡", "singapore", "nus", "ntu", "a*star", "singa"],
  澳洲: ["澳洲", "澳大利亚", "australia", "australian", "canberra", "堪培拉", "sydney", "悉尼", "melbourne", "墨尔本", "anu", "csiro", "ozgrav", "swinburne", "icrar", "monash"],
  澳大利亚: ["澳大利亚", "澳洲", "australia", "australian", "canberra", "sydney", "悉尼", "melbourne", "墨尔本", "anu", "csiro", "ozgrav", "swinburne", "icrar", "monash"],
  新西兰: ["新西兰", "new zealand", "auckland", "奥克兰", "wellington", "canterbury"],
  智利: ["智利", "chile", "santiago", "圣地亚哥", "alma", "paranal", "帕拉纳尔", "atacama"],
  阿布扎比: ["阿布扎比", "abu dhabi", "nyuad", "mbzuai", "uae", "阿联酋"],
  阿联酋: ["阿联酋", "uae", "abu dhabi", "阿布扎比", "dubai", "迪拜", "nyuad", "mbzuai"],
  沙特: ["沙特", "saudi", "kaust", "vsrp", "thuwal"],
  以色列: ["以色列", "israel", "weizmann", "technion", "tel aviv"],
  香港: ["香港", "hong kong", "hku", "港大", "cuhk", "港中文", "hkust", "港科大", "cityu", "polyu", "hkpfs"],
  台湾: ["台湾", "taiwan", "taipei", "台北", "sinica", "中研院", "asiaa", "tigp", "台大"],
  澳门: ["澳门", "macau", "macao", "must", "澳大"],

  博士: ["博士", "博士生", "读博", "直博", "phd", "ph.d", "dphil", "doctoral", "doctorate", "studentship"],
  博士生: ["博士", "博士生", "读博", "phd", "ph.d", "doctoral", "studentship"],
  读博: ["博士", "读博", "phd", "ph.d", "doctoral", "studentship"],
  硕士: ["硕士", "硕士生", "研究生", "读研", "master", "masters", "msc", "m.sc", "mphil"],
  硕士生: ["硕士", "硕士生", "读研", "master", "masters", "msc", "mphil"],
  读研: ["硕士", "读研", "master", "masters", "msc", "graduate"],
  本科生: ["本科", "本科生", "undergrad", "undergraduate", "bachelor", "reu", "utrip", "vsrp", "surf"],
  本科: ["本科", "本科生", "undergrad", "undergraduate", "bachelor", "reu", "utrip", "vsrp", "surf"],
  暑研: ["暑研", "暑期科研", "夏令营", "暑校", "暑期学校", "summer", "intern", "internship", "reu", "vsrp", "utrip", "sasp", "surf", "ospp", "gsoc"],
  暑期科研: ["暑研", "暑期科研", "summer", "intern", "internship", "reu", "vsrp", "utrip", "surf"],
  夏令营: ["夏令营", "暑校", "暑期学校", "暑研", "summer school", "summer camp", "summer"],
  暑校: ["暑校", "暑期学校", "summer school", "workshop", "school"],
  实习: ["实习", "intern", "internship", "summer", "trainee", "ospp", "gsoc", "lfx", "开源之夏", "暑研"],
  校招: ["校招", "秋招", "春招", "应届", "campus", "graduate", "new grad"],
  博后: ["博后", "博士后", "postdoc", "postdoctoral", "post-doctoral", "research fellow", "fellowship", "research associate"],
  博士后: ["博后", "博士后", "postdoc", "postdoctoral", "post-doctoral", "research fellow", "fellowship", "research associate"],
  教职: ["教职", "faculty", "professor", "tenure", "lecturer", "group leader"],
  会议: ["会议", "国际会议", "研讨会", "conference", "workshop", "symposium", "summit", "school"],
  竞赛: ["竞赛", "比赛", "黑客松", "competition", "challenge", "hackathon", "contest"],

  全奖: ["全奖", "全额", "奖学金", "免学费", "公费", "full", "fully funded", "fellowship", "scholarship", "tuition", "stipend"],
  奖学金: ["奖学金", "全奖", "全额", "scholarship", "fellowship", "grant", "award", "stipend", "funded", "mext", "gks", "hkpfs", "singa"],
  带薪: ["带薪", "薪资", "有薪", "津贴", "工资", "补助", "salary", "paid", "stipend", "allowance"],
  差旅: ["差旅", "包机票", "机票", "住宿", "食宿", "travel", "flight", "airfare", "accommodation", "housing"],
  包机票: ["包机票", "机票", "差旅", "flight", "airfare", "travel"],
  自费: ["自费", "无资助", "unfunded", "self-funded", "unpaid"],
  低gpa: ["gap", "postbac", "holistic", "gpa", "bridge"],
  gap: ["gap", "postbac", "post-baccalaureate", "毕业可申"],
  不需要日语: ["全英文", "无需日语", "不需要日语", "english", "oist", "utrip", "international"],
  无需日语: ["全英文", "无需日语", "不需要日语", "english", "oist", "utrip", "international"],
  全英文: ["全英文", "英文授课", "english", "international", "oist", "utrip"],

  天文: ["天文", "天体", "天体物理", "宇宙学", "星系", "系外行星", "射电", "引力波", "黑洞", "望远镜", "astronomy", "astrophysics", "astro-ph", "cosmology", "galaxy", "exoplanet", "radio", "gravitational", "black hole", "pulsar", "telescope", "eso", "alma", "stsci", "cfa", "naoj"],
  天体物理: ["天体物理", "天文", "宇宙学", "astrophysics", "astronomy", "astro-ph", "cosmology"],
  宇宙学: ["宇宙学", "暗物质", "暗能量", "cosmology", "astro-ph.co", "dark matter", "cmb"],
  引力波: ["引力波", "黑洞", "中子星", "多信使", "gravitational wave", "ligo", "virgo", "kagra", "ozgrav", "multi-messenger", "pulsar"],
  系外行星: ["系外行星", "行星", "exoplanet", "planetary", "astro-ph.ep", "jwst"],
  星系: ["星系", "类星体", "galaxy", "galaxies", "agn", "quasar", "astro-ph.ga"],
  物理: ["物理", "量子", "高能", "粒子物理", "凝聚态", "光学", "核物理", "physics", "quantum", "particle", "hep", "condensed matter", "photonics", "optics", "nuclear", "plasma", "cern", "desy", "inspire"],
  量子: ["量子", "量子计算", "quantum", "quant-ph", "qubit", "qutech"],
  高能: ["高能", "粒子物理", "hep", "high-energy", "particle", "collider", "neutrino", "中微子", "cern", "desy", "fermilab", "ihep"],
  凝聚态: ["凝聚态", "超导", "拓扑", "材料", "condensed matter", "cond-mat", "superconduct"],
  人工智能: ["人工智能", "大模型", "机器学习", "深度学习", "自然语言处理", "计算机视觉", "具身智能", "智能体", "ai", "artificial intelligence", "llm", "machine learning", "deep learning", "nlp", "computer vision", "robotics", "agent", "multimodal", "cs.ai", "cs.lg", "cs.cl", "cs.cv"],
  大模型: ["大模型", "语言模型", "智能体", "llm", "language model", "agent", "rag", "multimodal", "nlp", "cs.cl"],
  机器学习: ["机器学习", "深度学习", "人工智能", "machine learning", "deep learning", "cs.lg", "cs.ai"],
  计算机: ["计算机", "软件", "算法", "开源", "computer science", "software", "algorithm", "open source", "ospp", "gsoc", "cs."],
  开源: ["开源", "开源之夏", "open source", "opensource", "ospp", "gsoc", "lfx", "github", "summer of code"],
};

const MACRO_REGION_KEYS = new Set([
  "欧洲", "西欧", "北欧", "中欧", "南欧", "北美", "亚洲", "东亚",
  "港澳台", "澳新", "中东", "拉美", "南美",
]);

const SORTED_CONCEPT_KEYS = Object.keys(CONCEPT_SYNONYMS).sort((a, b) => b.length - a.length);

const FILLER_PREFIX_RE =
  /^(?:[\s,，。！？!?、；;：:…~～\-—]+|呃+|嗯+|啊+|噢+|哦+|诶+|唉+|那个|就是说?|请问一下|请问|麻烦你?|劳驾|你好|嗨|哈喽|请?帮我|给我|替我|能不能|可不可以|可以帮我|麻烦帮我|我想|我想要|我希望|我需要|我打算|我准备|正在|找一下|搜一下|查一下|看一下|筛一下|筛选一下|盘点一下|整理一下|列一下|列出|找一找|搜一搜|查一查|看一看|找找|搜搜|查查|看看|寻找|查找|搜索|查询|检索|筛选|推荐一下|推荐几个|推荐一些|推荐点|介绍几个|介绍一些|有没有什么|有没有|有啥|有什么|有哪些|哪里有|哪儿有|库里有|这里有|关于|有关|针对|面向)+/i;

const FILLER_SUFFIX_RE =
  /(?:[\s,，。！？!?、；;：:…~～]+|方面的(?:机会|项目|岗位|职位|招生|信息)|相关的?(?:机会|项目|岗位|职位|招生|信息)|有关的?(?:机会|项目|岗位|职位|招生|信息)|这一类(?:的)?(?:机会|项目)?|之类的?(?:机会|项目)?|的(?:机会|项目|岗位|职位|工作|招生|申请|信息|列表|推荐|汇总)|有哪些|有什么|有吗|好吗|可以吗|行吗|怎么样|如何|谢谢你?|多谢|[呢吗吧呀啊哦噢哇啦哈呐])+?$/i;

const NEG_CLAUSE_RE =
  /(?:不含|不包括|排除|除去|除了|不看|不考虑|不要|非|without\s+|exclude\s+|not\s+|(?<=\s)-)([a-zA-Z]{2,18}|[\u4e00-\u9fff]{1,8})/gi;

const NEG_FALSE_POSITIVE_RE = /^(?:雅思|托福|语言|日语|法语|德语|韩语|英语|gre|gmat|toefl|ielts|申请费|版面费|推荐信|面试|套磁)/i;
const OPEN_ONLY_RE = /(?:未截止|未过期|没截止|没过期|还能申|可申请|正在招|开放中)/;
const NATURAL_LANG_HINT_RE = /(?:帮我|我想|有没有|哪些|什么|怎么|如何|适合|不需要|无需|免|友好|推荐|或者|还是|比较|最|包机票|包住宿|低gpa)/i;
const SPLIT_RE = /[\s,，。！？!?、；;：:/\\|()（）[\]【】「」『』《》<>"'“”‘’+＋&＆]+|(?:不需要|无需|不用|不限|适合于?|面向|针对|友好|要求|条件|可以申|能申)+|[的地得和与跟及或以及在去到里中内上下个条项类种些]+/;
const LATIN_TOK_RE = /[a-zA-Z0-9+#.*-]{2,28}/g;
const CJK_RUN_RE = /[\u4e00-\u9fff]+/g;

const STOP_TOKENS = new Set([
  "项目", "机会", "岗位", "职位", "信息", "申请", "方向", "相关", "有关", "方面",
  "一些", "几个", "所有", "全部", "目前", "现在", "最新", "今年", "明年", "帮忙",
  "一下", "看看", "找找", "推荐", "什么", "哪些", "有没有", "需要", "适合", "可以",
  "the", "and", "for", "with", "from", "in", "on", "at", "to", "of", "or",
  "program", "programs", "opportunity", "opportunities", "project", "projects",
]);

export interface SearchClause {
  label: string;
  aliases: string[];
}

export interface ParsedSmartQuery {
  raw: string;
  cleaned: string;
  clauses: SearchClause[];
  excludeTerms: string[];
  onlyOpen: boolean;
  isNaturalLanguage: boolean;
}

export function cleanSpokenSearchInput(raw: string): string {
  const parsed = parseSmartQuery(raw);
  return parsed.cleaned || raw.trim();
}

export function parseSmartQuery(rawQuery: string): ParsedSmartQuery {
  const raw = (rawQuery || "").trim();
  if (!raw) {
    return { raw: "", cleaned: "", clauses: [], excludeTerms: [], onlyOpen: false, isNaturalLanguage: false };
  }

  const isNaturalLanguage = NATURAL_LANG_HINT_RE.test(raw) || raw.length >= 9 || /\s/.test(raw.trim());
  const onlyOpen = OPEN_ONLY_RE.test(raw);
  const excludeTerms: string[] = [];

  let working = raw;
  for (const m of working.matchAll(NEG_CLAUSE_RE)) {
    let target = (m[1] || "").trim().toLowerCase().replace(/[的呢吗吧呀啊]+$/, "");
    if (!target || NEG_FALSE_POSITIVE_RE.test(target)) continue;
    if (CONCEPT_SYNONYMS[target]) {
      excludeTerms.push(target, ...CONCEPT_SYNONYMS[target].slice(0, 8).map((s) => s.toLowerCase()));
    } else {
      excludeTerms.push(target);
    }
    working = working.replace(m[0], " ");
  }

  if (onlyOpen) {
    working = working.replace(OPEN_ONLY_RE, " ");
  }

  let cleaned = working.trim();
  for (let i = 0; i < 3; i++) {
    const next = cleaned.replace(FILLER_PREFIX_RE, "").trim().replace(FILLER_SUFFIX_RE, "").trim();
    if (next === cleaned) break;
    cleaned = next;
  }
  if (!cleaned) {
    cleaned = working.replace(/^[\s,，。！？!?呃嗯啊噢哦]+|[\s,，。！？!?呢吗吧呀啊]+$/g, "").trim();
  }

  let residual = cleaned.toLowerCase();
  const clauses: SearchClause[] = [];
  const seenLabels = new Set<string>();

  const pushClause = (label: string, aliases: string[]) => {
    const key = label.toLowerCase();
    if (seenLabels.has(key)) return;
    seenLabels.add(key);
    clauses.push({ label, aliases: [...new Set(aliases.map((a) => a.toLowerCase()))] });
  };

  for (const ckey of SORTED_CONCEPT_KEYS) {
    const ckLow = ckey.toLowerCase();
    if (/^[a-z0-9.+-]+$/i.test(ckLow)) {
      const esc = ckLow.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const re = new RegExp(`(?<![a-z0-9])${esc}(?![a-z0-9])`, "gi");
      if (!re.test(residual)) continue;
      residual = residual.replace(re, " ");
    } else {
      if (!residual.includes(ckLow)) continue;
      residual = residual.split(ckLow).join(" ");
    }
    pushClause(ckey, [ckLow, ...CONCEPT_SYNONYMS[ckey]]);
  }

  for (const seg of residual.split(SPLIT_RE)) {
    const trimmed = seg.trim();
    if (!trimmed) continue;
    const latMatches = trimmed.match(LATIN_TOK_RE) || [];
    for (const lat of latMatches) {
      const latLow = lat.toLowerCase().replace(/^[.-]+|[.-]+$/g, "");
      if (latLow.length < 2 || STOP_TOKENS.has(latLow)) continue;
      const aliases = [latLow];
      for (const [ckey, syns] of Object.entries(CONCEPT_SYNONYMS)) {
        const synsLow = syns.map((s) => s.toLowerCase());
        if (latLow === ckey.toLowerCase() || (synsLow.length > 0 && latLow === synsLow[0])) {
          aliases.push(ckey.toLowerCase(), ...synsLow);
        } else if (!MACRO_REGION_KEYS.has(ckey) && synsLow.slice(0, 4).includes(latLow)) {
          aliases.push(ckey.toLowerCase(), ...synsLow);
        }
      }
      pushClause(lat, aliases);
    }

    const onlyCjk = trimmed.replace(LATIN_TOK_RE, " ");
    const cjkRuns = onlyCjk.match(CJK_RUN_RE) || [];
    for (const cjk of cjkRuns) {
      if (cjk.length < 2 || STOP_TOKENS.has(cjk)) continue;
      if (cjk.length <= 3) {
        pushClause(cjk, [cjk]);
      } else {
        const bigrams: string[] = [];
        for (let i = 0; i < cjk.length - 1; i++) {
          const bg = cjk.slice(i, i + 2);
          if (!STOP_TOKENS.has(bg)) bigrams.push(bg);
        }
        pushClause(cjk, [cjk, ...bigrams]);
      }
    }
  }

  return {
    raw,
    cleaned,
    clauses,
    excludeTerms: [...new Set(excludeTerms)],
    onlyOpen,
    isNaturalLanguage,
  };
}

function aliasInText(alias: string, textLow: string): boolean {
  if (!alias) return false;
  if (alias === "尼斯") {
    return /(?<![突威])尼斯/.test(textLow);
  }
  if (/^[a-z0-9 *+-]{1,8}$/i.test(alias) && !alias.endsWith(".")) {
    const esc = alias.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const re = new RegExp(`(?<![a-z0-9])${esc}(?![a-z0-9])`);
    return re.test(textLow);
  }
  return textLow.includes(alias);
}

export function smartFilterAndRankArticles(
  items: BriefingArticle[],
  rawQuery: string,
): { items: BriefingArticle[]; parsed: ParsedSmartQuery; exactMode: boolean } {
  const parsed = parseSmartQuery(rawQuery);
  if (!parsed.raw) {
    return { items, parsed, exactMode: true };
  }

  const fullHits: Array<{ item: BriefingArticle; score: number }> = [];
  const partialHits: Array<{ item: BriefingArticle; coverage: number; score: number }> = [];

  for (const item of items) {
    const opp = item.opportunity;
    if (parsed.onlyOpen) {
      const days = formatDeadline(opp?.deadline).days;
      if (days !== null && days < 0) continue;
    }

    const titleZone = `${item.zh_title || ""} ${opp?.zh_title || ""} ${item.title || ""}`.toLowerCase();
    const metaZone = `${opp?.location || ""} ${opp?.institution || ""} ${item.platform || ""} ${opp?.platform || ""} ${opp?.category || ""} ${opp?.category_label || ""} ${item.subfield || ""} ${item.subfield_label || ""} ${opp?.subfield_label || ""} ${opp?.funding_tier || ""} ${(item.tags || []).join(" ")}`.toLowerCase();
    const condZone = `${opp?.funding || ""} ${opp?.eligibility || ""} ${opp?.zh_oneliner || ""} ${item.zh_oneliner || ""} ${(opp?.stage_tags || []).join(" ")} ${opp?.user_note || ""} ${item.user_note || ""}`.toLowerCase();
    const bodyZone = `${(item.summary || "").slice(0, 700)} ${opp?.evidence_quote || ""}`.toLowerCase();

    const primaryBlob = `${titleZone} ${metaZone} ${(opp?.funding || "").toLowerCase()}`;
    if (parsed.excludeTerms.some((neg) => aliasInText(neg, primaryBlob))) {
      continue;
    }

    if (parsed.clauses.length === 0) {
      if (parsed.onlyOpen || parsed.excludeTerms.length > 0) {
        fullHits.push({ item, score: 10 + (item.match_score ?? 50) * 0.2 });
      } else {
        const qLow = (parsed.cleaned || parsed.raw).toLowerCase();
        if (`${primaryBlob} ${condZone} ${bodyZone}`.includes(qLow)) {
          fullHits.push({ item, score: 15 + (item.match_score ?? 50) * 0.2 });
        }
      }
      continue;
    }

    let score = 0;
    let matchedCount = 0;
    for (const cl of parsed.clauses) {
      let best = 0;
      for (let idx = 0; idx < cl.aliases.length; idx++) {
        const al = cl.aliases[idx];
        const spec = idx < 3 ? 1.0 : 0.85;
        if (aliasInText(al, titleZone)) best = Math.max(best, 68 * spec);
        if (aliasInText(al, metaZone)) best = Math.max(best, 62 * spec);
        if (best < 30 && aliasInText(al, condZone)) best = Math.max(best, 22 * spec);
        if (best < 16 && aliasInText(al, bodyZone)) best = Math.max(best, 12 * spec);
      }
      if (best > 0) {
        score += best;
        matchedCount += 1;
      }
    }

    if (matchedCount === 0) continue;
    const coverage = matchedCount / parsed.clauses.length;
    const tieBreak = (item.match_score ?? 50) * 0.22 + (item.heat_score ?? 50) * 0.08;

    if (coverage >= 0.999 || parsed.clauses.length <= 1) {
      fullHits.push({ item, score: score + 40 * parsed.clauses.length + tieBreak });
    } else if (coverage >= 0.5) {
      partialHits.push({ item, coverage, score: score + tieBreak });
    }
  }

  if (fullHits.length > 0) {
    fullHits.sort((a, b) => b.score - a.score);
    return { items: fullHits.map((x) => x.item), parsed, exactMode: true };
  }
  partialHits.sort((a, b) => b.coverage - a.coverage || b.score - a.score);
  return { items: partialHits.slice(0, 15).map((x) => x.item), parsed, exactMode: false };
}
