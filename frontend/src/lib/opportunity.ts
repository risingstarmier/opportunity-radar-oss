import { fundingKind } from "./searchPolicy";
import type { BriefingArticle } from "../types";

export type CatFilter = "all" | string;
export type FundingKey = "full" | "partial" | "salary" | "travel" | "self_funded" | "unknown";
export type DeadlineTone = "urgent" | "soon" | "later" | "rolling" | "unknown" | "expired";
export type RegionGroup = "cn" | "na" | "eu" | "uk" | "apac" | "latam" | "mea" | "other";

export const CAT_META: Record<string, { label: string; cls: string }> = {
  phd: { label: "博士", cls: "opp-cat phd" },
  master: { label: "硕士", cls: "opp-cat master" },
  summer_intern: { label: "暑研 / 实习", cls: "opp-cat summer" },
  job: { label: "科研岗位", cls: "opp-cat job" },
  conference: { label: "国际会议", cls: "opp-cat conf" },
  grant: { label: "基金 / 资助", cls: "opp-cat master" },
  competition: { label: "竞赛 / 黑客松", cls: "opp-cat summer" },
};

export function categoryMetaFor(
  key: string,
  categories?: Array<{ key: string; label: string }>,
): { label: string; cls: string } {
  const fromList = categories?.find((c) => c.key === key);
  const preset = CAT_META[key];
  if (preset) {
    return { label: fromList?.label || preset.label, cls: preset.cls };
  }
  return { label: fromList?.label || key, cls: "opp-cat job" };
}

export const STAGE_LABELS: Record<string, string> = {
  undergrad: "本科在读",
  gap_bachelor: "本科毕业/Gap",
  master: "硕士",
  phd: "博士",
  postdoc: "博士后",
  professional: "社招/全职",
};

export const FUNDING_META: Record<
  FundingKey,
  { label: string; short: string; cls: string; color: string }
> = {
  partial: { label: "部分资助", short: "部分资助", cls: "funding-travel", color: "#b45309" },
  full: { label: "奖学金与学费资助", short: "奖学金", cls: "funding-full", color: "#0f766e" },
  salary: { label: "带薪 / 津贴", short: "带薪", cls: "funding-salary", color: "#0369a1" },
  travel: { label: "差旅 / 住宿支持", short: "差旅", cls: "funding-travel", color: "#b45309" },
  self_funded: { label: "自费 / 无资助", short: "自费", cls: "funding-self", color: "#b91c1c" },
  unknown: { label: "以官网为准", short: "见官网", cls: "funding-unknown", color: "#78716c" },
};

export const FUNDING_ORDER: FundingKey[] = ["full", "partial", "salary", "travel", "self_funded", "unknown"];

export interface PlaceDef {
  key: string;
  label: string;
  lat: number | null;
  lon: number | null;
  country: RegExp;
  city?: RegExp;
}

export const PLACE_DEFS: PlaceDef[] = [
  { key: "HK", label: "中国香港", lat: 22.3, lon: 114.2, country: /香港|Hong Kong|\bHK\b/i, city: /港大|港中文|港科大|理大|城大|CUHK|HKU|HKUST|PolyU|CityU|HKPFS|HKSTP/i },
  { key: "MO", label: "中国澳门", lat: 22.2, lon: 113.5, country: /澳门|Macau|Macao/i, city: /澳大|澳门大学|MUST/i },
  { key: "TW", label: "中国台湾", lat: 23.7, lon: 121.0, country: /台湾|Taiwan/i, city: /台北|新竹|台中|高雄|中研院|台大|清大|交大|Academia Sinica|ASIAA|TIGP/i },
  { key: "CN", label: "中国大陆", lat: 35.0, lon: 105.0, country: /中国大陆|中国内地|(?<!发展)中国|China|PRC/i, city: /北京|上海|深圳|广州|杭州|南京|合肥|武汉|成都|西安|苏州|厦门|天津|重庆|珠海|清华|(?<![东西南华东])北大|复旦|浙大|上交|中科院|中科大|智源|西湖大学/i },
  { key: "US", label: "美国", lat: 39, lon: -98, country: /美国|United States|\bU\.?S\.?A?\.?\b/i, city: /麻省|马萨诸塞|巴尔的摩|帕萨迪纳|图森|波士顿|纽约|芝加哥|西雅图|普林斯顿|安娜堡|华盛顿|加州|得州|田纳西|夏威夷|密歇根|亚利桑那|马里兰|威斯康星|明尼苏达|科罗拉多|弗吉尼亚|北卡|新泽西|康涅狄格|麻省理工|哈佛|史密松|约翰霍普金斯|耶鲁|匹兹堡|Caltech|MIT|STScI|CfA|CMU|Fermilab/i },
  { key: "CA", label: "加拿大", lat: 56, lon: -106, country: /加拿大|Canada/i, city: /多伦多|温哥华|蒙特利尔|滑铁卢|约克|里贾纳|圭尔夫|女王大学|麦吉尔|阿尔伯塔|卡尔加里|维多利亚|Perimeter|Mila|Vector|Dunlap/i },
  { key: "GB", label: "英国", lat: 55.2, lon: -3.2, country: /英国|United Kingdom|\bUK\b|England|Scotland/i, city: /伦敦|剑桥|牛津|爱丁堡|曼彻斯特|南安普顿|格拉斯哥|伯明翰|卡迪夫|杜伦|布里斯托|谢菲尔德|利兹|埃克塞特|帝国理工|DeepMind|Turing/i },
  { key: "IE", label: "爱尔兰", lat: 53.3, lon: -7.7, country: /爱尔兰|Ireland/i, city: /都柏林|Dublin|DIAS|Trinity College Dublin/i },
  { key: "DE", label: "德国", lat: 52.8, lon: 12.2, country: /德国|Germany/i, city: /加兴|慕尼黑|海德堡|波恩|柏林|汉堡|科隆|美因茨|波茨坦|马普|法兰克福|斯图加特|德累斯顿|哥廷根|维尔茨堡|DESY|IMPRS|AIP/i },
  { key: "CH", label: "瑞士", lat: 46.2, lon: 8.6, country: /瑞士|Switzerland/i, city: /苏黎世|日内瓦|伯尔尼|洛桑|巴塞尔|卢加诺|CERN|ETH|EPFL/i },
  { key: "AT", label: "奥地利", lat: 47.6, lon: 16.5, country: /奥地利|Austria/i, city: /维也纳|因斯布鲁克|格拉茨|ISTA|Klosterneuburg/i },
  { key: "FR", label: "法国", lat: 46.8, lon: 0.4, country: /法国|France/i, city: /巴黎|格勒诺布尔|马赛|里昂|图卢兹|斯特拉斯堡|波尔多|尼斯|CNRS|Inria|Mistral|Saclay/i },
  { key: "NL", label: "荷兰", lat: 53.6, lon: 4.8, country: /荷兰|Netherlands/i, city: /莱顿|阿姆斯特丹|乌得勒支|格罗宁根|代尔夫特|奈梅亨|Leiden|QuTech|SRON/i },
  { key: "BE", label: "比利时", lat: 50.8, lon: 4.4, country: /比利时|Belgium/i, city: /布鲁塞尔|鲁汶|根特|Leuven|Brussels/i },
  { key: "ES", label: "西班牙", lat: 39.8, lon: -4.2, country: /西班牙|Spain/i, city: /巴塞罗那|马德里|加那利|拉古纳|巴伦西亚|萨拉曼卡|IAC|ICFO|BSC/i },
  { key: "IT", label: "意大利", lat: 41.8, lon: 14.2, country: /意大利|Italy/i, city: /罗马|米兰|帕多瓦|博洛尼亚|佛罗伦萨|的里雅斯特|那不勒斯|都灵|比萨|ICTP|SISSA|INAF/i },
  { key: "PT", label: "葡萄牙", lat: 39.4, lon: -8.2, country: /葡萄牙|Portugal/i, city: /里斯本|波尔图|科英布拉/i },
  { key: "GR", label: "希腊", lat: 39.1, lon: 21.8, country: /希腊|Greece/i, city: /雅典|伊拉克利翁|塞萨洛尼基/i },
  { key: "SE", label: "瑞典", lat: 62.0, lon: 17.8, country: /瑞典|Sweden/i, city: /斯德哥尔摩|乌普萨拉|隆德|哥德堡|Nordita|KTH/i },
  { key: "DK", label: "丹麦", lat: 57.2, lon: 10.2, country: /丹麦|Denmark/i, city: /哥本哈根|奥胡斯|NBI|DAWN/i },
  { key: "NO", label: "挪威", lat: 62.5, lon: 7.5, country: /挪威|Norway/i, city: /奥斯陆|卑尔根|特罗姆瑟/i },
  { key: "FI", label: "芬兰", lat: 63.0, lon: 26.8, country: /芬兰|Finland/i, city: /赫尔辛基|图尔库|阿尔托|Aalto/i },
  { key: "IS", label: "冰岛", lat: 64.9, lon: -19, country: /冰岛|Iceland/i },
  { key: "PL", label: "波兰", lat: 51.9, lon: 19.1, country: /波兰|Poland/i, city: /华沙|克拉科夫|托伦/i },
  { key: "CZ", label: "捷克", lat: 49.8, lon: 15.5, country: /捷克|Czech/i, city: /布拉格|布尔诺/i },
  { key: "HU", label: "匈牙利", lat: 47.5, lon: 19.0, country: /匈牙利|Hungary/i, city: /布达佩斯|Budapest|ELTE/i },
  { key: "RU", label: "俄罗斯", lat: 55.8, lon: 37.6, country: /俄罗斯|Russia/i, city: /莫斯科|圣彼得堡|新西伯利亚|Skoltech|MIPT|Moscow/i },
  { key: "JP", label: "日本", lat: 36.2, lon: 138.2, country: /日本|Japan/i, city: /东京|京都|大阪|仙台|名古屋|三鹰|筑波|冲绳|柏市|OIST|IPMU|NAOJ|UTRIP|SOKENDAI|RIKEN/i },
  { key: "KR", label: "韩国", lat: 36.5, lon: 127.8, country: /韩国|Korea/i, city: /首尔|大田|釜山|浦项|光州|KASI|KAIST|POSTECH|IBS/i },
  { key: "SG", label: "新加坡", lat: 1.35, lon: 103.8, country: /新加坡|Singapore/i, city: /NUS|NTU|A\*STAR|SINGA/i },
  { key: "AU", label: "澳大利亚", lat: -25.3, lon: 133.8, country: /澳大利亚|澳洲|Australia/i, city: /悉尼|墨尔本|珀斯|堪培拉|昆士兰|阿德莱德|麦考瑞|新南威尔士|ANU|RSAA|CSIRO|Swinburne|Monash|ICRAR/i },
  { key: "NZ", label: "新西兰", lat: -41, lon: 174, country: /新西兰|New Zealand/i, city: /奥克兰|惠灵顿|基督城|坎特伯雷|Auckland|Canterbury/i },
  { key: "CL", label: "智利", lat: -33.4, lon: -70.6, country: /智利|Chile/i, city: /圣地亚哥|帕拉纳尔|拉塞雷纳|阿塔卡马|ALMA|NOIRLab|Paranal|La Silla/i },
  { key: "BR", label: "巴西", lat: -14.2, lon: -51.9, country: /巴西|Brazil/i, city: /圣保罗|里约|SAIFR|USP/i },
  { key: "AR", label: "阿根廷", lat: -34.6, lon: -58.4, country: /阿根廷|Argentina/i, city: /布宜诺斯艾利斯/i },
  { key: "IN", label: "印度", lat: 20.6, lon: 79, country: /印度|India/i },
  { key: "AE", label: "阿联酋", lat: 24.45, lon: 54.37, country: /阿联酋|阿拉伯联合酋长国|UAE|United Arab Emirates/i, city: /阿布扎比|迪拜|沙迦|Abu Dhabi|Dubai|NYUAD|MBZUAI|TII/i },
  { key: "SA", label: "沙特阿拉伯", lat: 22.3, lon: 39.1, country: /沙特|Saudi/i, city: /图瓦勒|吉达|利雅得|KAUST|Thuwal/i },
  { key: "IL", label: "以色列", lat: 31, lon: 34.8, country: /以色列|Israel/i, city: /特拉维夫|耶路撒冷|海法|Weizmann|Technion/i },
  { key: "QA", label: "卡塔尔", lat: 25.3, lon: 51.5, country: /卡塔尔|Qatar/i, city: /多哈|Doha|QCRI/i },
  { key: "ZA", label: "南非", lat: -30.5, lon: 22.9, country: /南非|South Africa/i, city: /开普敦|Cape Town|SKA|SAAO/i },
  { key: "MX", label: "墨西哥", lat: 23.6, lon: -102.5, country: /墨西哥|Mexico/i, city: /墨西哥城|UNAM/i },
  { key: "OTHER", label: "其他 / 线上", lat: null, lon: null, country: /./ },
];

export const WORLD_LANDS: Array<Array<[number, number]>> = [
  [[-168, 65], [-140, 70], [-120, 72], [-95, 72], [-80, 65], [-60, 55], [-55, 40], [-70, 30], [-85, 22], [-105, 20], [-115, 30], [-125, 42], [-135, 58], [-160, 60]],
  [[-45, 60], [-20, 70], [-25, 82], [-55, 80], [-60, 70]],
  [[-81, 12], [-70, 10], [-60, 5], [-50, 0], [-35, -8], [-40, -25], [-55, -40], [-70, -55], [-75, -35], [-80, -10]],
  [[-10, 36], [0, 44], [10, 37], [20, 40], [30, 45], [40, 55], [30, 70], [10, 70], [-5, 60], [-10, 50]],
  [[-17, 35], [10, 37], [35, 30], [50, 12], [40, -10], [32, -35], [18, -35], [10, -5], [-10, 5], [-17, 15]],
  [[30, 45], [40, 55], [60, 70], [100, 75], [140, 70], [170, 65], [160, 55], [145, 45], [140, 35], [122, 30], [110, 10], [100, 0], [95, 10], [80, 8], [70, 25], [55, 25], [45, 15], [35, 30]],
  [[113, -22], [120, -12], [135, -12], [145, -15], [153, -27], [145, -38], [130, -35], [115, -34]],
];

export const MAP_W = 720;
export const MAP_H = 320;

export function project(lat: number, lon: number): { x: number; y: number } {
  return { x: ((lon + 180) / 360) * MAP_W, y: ((90 - lat) / 180) * MAP_H };
}

export function resolvePlace(location: string | undefined): PlaceDef {
  const text = String(location || "").trim();
  if (text) {
    for (const place of PLACE_DEFS) {
      if (place.key !== "OTHER" && place.country.test(text)) return place;
    }
    for (const place of PLACE_DEFS) {
      if (place.key !== "OTHER" && place.city?.test(text)) return place;
    }
  }
  return PLACE_DEFS[PLACE_DEFS.length - 1];
}

export function regionGroup(key: string): RegionGroup {
  if (key === "CN" || key === "HK" || key === "MO" || key === "TW") return "cn";
  if (key === "US" || key === "CA") return "na";
  if (key === "GB" || key === "IE") return "uk";
  if (["DE", "CH", "FR", "ES", "IT", "NL", "BE", "SE", "DK", "NO", "FI", "AT", "PT", "GR", "PL", "CZ", "HU", "IS"].includes(key)) return "eu";
  if (["RU", "JP", "KR", "SG", "AU", "NZ", "IN"].includes(key)) return "apac";
  if (key === "CL" || key === "BR" || key === "AR" || key === "MX") return "latam";
  if (key === "IL" || key === "AE" || key === "SA" || key === "QA" || key === "ZA") return "mea";
  return "other";
}

export function fundingKey(funding: string | undefined, tierHint?: string): FundingKey {
  const kind = fundingKind(funding || "");
  if (kind === "自费" || tierHint === "self_funded" || /unpaid/i.test(funding || "")) return "self_funded";
  if (kind === "部分奖学金") return "partial";
  if (/未明确|待确认|待核实|以官网为准|不保证|未说明|未披露|无奖学金|not guaranteed/i.test(funding || "")) return "unknown";
  if (tierHint && ["full", "partial", "salary", "travel", "self_funded", "unknown"].includes(tierHint)) {
    if (tierHint !== "unknown") return tierHint as FundingKey;
  }
  const text = String(funding || "").toLowerCase();
  if (/全奖|全额|奖学金|奖助学金|fellowship|tuition waiver|免学费|学费全免/.test(text)) return "full";
  if (/带薪|薪资|工资|salary|stipend|月薪|年薪|津贴|补助|生活津贴/.test(text)) return "salary";
  if (/差旅|住宿|travel|机票|visa support/.test(text)) return "travel";
  if (/自费|无资助|unfunded|unpaid/.test(text)) return "self_funded";
  return "unknown";
}

export interface DeadlineInfo {
  text: string;
  urgent: boolean;
  tone: DeadlineTone;
  tagText: string;
  days: number | null;
  isoDate: string | null;
}

export function safeExternalHref(raw: string | undefined | null): string {
  const clean = String(raw || "").trim();
  return /^https?:\/\//i.test(clean) ? clean : "#";
}

export function formatDeadline(dl: string | undefined): DeadlineInfo {
  const raw = dl?.trim() || "";
  const unknown: DeadlineInfo = {
    text: raw && raw !== "见官网" ? "日期待核实 · " + raw : "截止日期待核实",
    tone: "unknown", urgent: false, tagText: "日期待核实", days: null, isoDate: null,
  };
  if (/^(滚动(申请|录取|招生|开放|招募)?|rolling( admissions?| basis)?)$/i.test(raw)) {
    return { ...unknown, tone: "rolling", text: "滚动申请", tagText: "滚动申请" };
  }
  const m = raw.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!m) return unknown;
  const y = Number(m[1]);
  const mo = Number(m[2]);
  const d = Number(m[3]);
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (
    Number.isNaN(dt.getTime()) ||
    dt.getUTCFullYear() !== y ||
    dt.getUTCMonth() !== mo - 1 ||
    dt.getUTCDate() !== d
  ) {
    return unknown;
  }
  const isoDate = `${m[1]}-${m[2]}-${m[3]}`;
  const now = new Date();
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  const days = (dt.getTime() - today) / 86400000;
  if (days === 0) {
    return { text: "今天截止 · " + isoDate, urgent: true, tone: "urgent", tagText: "今天截止", days, isoDate };
  }
  if (days < 0) {
    return { text: `${isoDate} (已截止)`, urgent: false, tone: "expired", tagText: "已截止", days, isoDate };
  }
  if (days <= 14) {
    return { text: `截止 ${isoDate} · 剩 ${days} 天`, urgent: true, tone: "urgent", tagText: `剩 ${days} 天`, days, isoDate };
  }
  if (days <= 45) {
    return { text: `截止 ${isoDate} · 剩 ${days} 天`, urgent: false, tone: "soon", tagText: `剩 ${days} 天`, days, isoDate };
  }
  return { text: `截止 ${isoDate} · 剩 ${days} 天`, urgent: false, tone: "later", tagText: `${m[2]}-${m[3]}`, days, isoDate };
}

export function platformOf(art: BriefingArticle): string {
  return art.platform || art.opportunity?.platform || art.source || "其他平台";
}

export function seeded(n: number): number {
  const x = Math.sin(n * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
}
