// Equal-size tiles for comparing regional totals. No geographic boundaries.
export const CHINA_MAP_W = 640;
export const CHINA_MAP_H = 460;

export interface ChinaProvinceShape {
  name: string;
  short: string;
  adcode: string;
  /** Province label anchor in viewBox units */
  label: [number, number];
  /** Tile center in viewBox units (used for dots when exact city is unknown) */
  center: [number, number];
  paths: string[];
}

export const CHINA_PROVINCES: ChinaProvinceShape[] = [
  { name: "北京市", short: "北京", adcode: "110000", label: [390, 125], center: [390, 125], paths: ["M366 103h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "天津市", short: "天津", adcode: "120000", label: [460, 125], center: [460, 125], paths: ["M436 103h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "河北省", short: "河北", adcode: "130000", label: [390, 175], center: [390, 175], paths: ["M366 153h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "山西省", short: "山西", adcode: "140000", label: [320, 175], center: [320, 175], paths: ["M296 153h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "内蒙古自治区", short: "内蒙古", adcode: "150000", label: [390, 75], center: [390, 75], paths: ["M366 53h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "辽宁省", short: "辽宁", adcode: "210000", label: [600, 125], center: [600, 125], paths: ["M576 103h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "吉林省", short: "吉林", adcode: "220000", label: [600, 75], center: [600, 75], paths: ["M576 53h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "黑龙江省", short: "黑龙江", adcode: "230000", label: [600, 25], center: [600, 25], paths: ["M576 3h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "上海市", short: "上海", adcode: "310000", label: [530, 225], center: [530, 225], paths: ["M506 203h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "江苏省", short: "江苏", adcode: "320000", label: [460, 225], center: [460, 225], paths: ["M436 203h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "浙江省", short: "浙江", adcode: "330000", label: [390, 275], center: [390, 275], paths: ["M366 253h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "安徽省", short: "安徽", adcode: "340000", label: [390, 225], center: [390, 225], paths: ["M366 203h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "福建省", short: "福建", adcode: "350000", label: [320, 325], center: [320, 325], paths: ["M296 303h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "江西省", short: "江西", adcode: "360000", label: [320, 275], center: [320, 275], paths: ["M296 253h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "山东省", short: "山东", adcode: "370000", label: [460, 175], center: [460, 175], paths: ["M436 153h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "河南省", short: "河南", adcode: "410000", label: [320, 225], center: [320, 225], paths: ["M296 203h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "湖北省", short: "湖北", adcode: "420000", label: [250, 275], center: [250, 275], paths: ["M226 253h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "湖南省", short: "湖南", adcode: "430000", label: [250, 325], center: [250, 325], paths: ["M226 303h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "广东省", short: "广东", adcode: "440000", label: [250, 375], center: [250, 375], paths: ["M226 353h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "广西壮族自治区", short: "广西", adcode: "450000", label: [180, 375], center: [180, 375], paths: ["M156 353h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "海南省", short: "海南", adcode: "460000", label: [250, 425], center: [250, 425], paths: ["M226 403h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "重庆市", short: "重庆", adcode: "500000", label: [180, 275], center: [180, 275], paths: ["M156 253h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "四川省", short: "四川", adcode: "510000", label: [180, 225], center: [180, 225], paths: ["M156 203h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "贵州省", short: "贵州", adcode: "520000", label: [180, 325], center: [180, 325], paths: ["M156 303h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "云南省", short: "云南", adcode: "530000", label: [110, 275], center: [110, 275], paths: ["M86 253h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "西藏自治区", short: "西藏", adcode: "540000", label: [40, 225], center: [40, 225], paths: ["M16 203h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "陕西省", short: "陕西", adcode: "610000", label: [250, 225], center: [250, 225], paths: ["M226 203h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "甘肃省", short: "甘肃", adcode: "620000", label: [180, 125], center: [180, 125], paths: ["M156 103h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "青海省", short: "青海", adcode: "630000", label: [110, 175], center: [110, 175], paths: ["M86 153h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "宁夏回族自治区", short: "宁夏", adcode: "640000", label: [250, 175], center: [250, 175], paths: ["M226 153h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "新疆维吾尔自治区", short: "新疆", adcode: "650000", label: [40, 125], center: [40, 125], paths: ["M16 103h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "台湾省", short: "台湾", adcode: "710000", label: [460, 325], center: [460, 325], paths: ["M436 303h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "香港特别行政区", short: "香港", adcode: "810000", label: [320, 375], center: [320, 375], paths: ["M296 353h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
  { name: "澳门特别行政区", short: "澳门", adcode: "820000", label: [390, 375], center: [390, 375], paths: ["M366 353h48q8 0 8 8v28q0 8 -8 8h-48q-8 0 -8 -8v-28q0 -8 8 -8Z"] },
];

export const CHINA_PROVINCE_BY_SHORT: Record<string, ChinaProvinceShape> = Object.fromEntries(
  CHINA_PROVINCES.map((p) => [p.short, p]),
);

// City / English aliases that should resolve to a province-level region.
const PROVINCE_ALIASES: Array<[string, string]> = [
  ["北京", "北京"], ["北京市", "北京"], ["beijing", "北京"], ["中关村", "北京"],
  ["天津", "天津"], ["天津市", "天津"], ["tianjin", "天津"],
  ["上海", "上海"], ["上海市", "上海"], ["shanghai", "上海"], ["张江", "上海"],
  ["重庆", "重庆"], ["重庆市", "重庆"], ["chongqing", "重庆"],
  ["河北", "河北"], ["河北省", "河北"], ["石家庄", "河北"], ["保定", "河北"], ["唐山", "河北"], ["廊坊", "河北"], ["雄安", "河北"], ["秦皇岛", "河北"], ["hebei", "河北"], ["shijiazhuang", "河北"], ["baoding", "河北"], ["xiongan", "河北"],
  ["山西", "山西"], ["山西省", "山西"], ["太原", "山西"], ["大同", "山西"], ["长治", "山西"], ["shanxi", "山西"], ["taiyuan", "山西"],
  ["内蒙古", "内蒙古"], ["内蒙古自治区", "内蒙古"], ["呼和浩特", "内蒙古"], ["包头", "内蒙古"], ["鄂尔多斯", "内蒙古"], ["赤峰", "内蒙古"], ["呼伦贝尔", "内蒙古"], ["inner mongolia", "内蒙古"], ["hohhot", "内蒙古"],
  ["辽宁", "辽宁"], ["辽宁省", "辽宁"], ["沈阳", "辽宁"], ["大连", "辽宁"], ["鞍山", "辽宁"], ["锦州", "辽宁"], ["liaoning", "辽宁"], ["shenyang", "辽宁"], ["dalian", "辽宁"],
  ["吉林", "吉林"], ["吉林省", "吉林"], ["长春", "吉林"], ["延边", "吉林"], ["jilin", "吉林"], ["changchun", "吉林"],
  ["黑龙江", "黑龙江"], ["黑龙江省", "黑龙江"], ["哈尔滨", "黑龙江"], ["大庆", "黑龙江"], ["齐齐哈尔", "黑龙江"], ["heilongjiang", "黑龙江"], ["harbin", "黑龙江"],
  ["江苏", "江苏"], ["江苏省", "江苏"], ["南京", "江苏"], ["苏州", "江苏"], ["无锡", "江苏"], ["常州", "江苏"], ["南通", "江苏"], ["扬州", "江苏"], ["镇江", "江苏"], ["泰州", "江苏"], ["盐城", "江苏"], ["淮安", "江苏"], ["连云港", "江苏"], ["宿迁", "江苏"], ["徐州", "江苏"], ["jiangsu", "江苏"], ["nanjing", "江苏"], ["suzhou", "江苏"], ["wuxi", "江苏"],
  ["浙江", "浙江"], ["浙江省", "浙江"], ["杭州", "浙江"], ["宁波", "浙江"], ["温州", "浙江"], ["嘉兴", "浙江"], ["湖州", "浙江"], ["绍兴", "浙江"], ["金华", "浙江"], ["衢州", "浙江"], ["舟山", "浙江"], ["台州", "浙江"], ["丽水", "浙江"], ["zhejiang", "浙江"], ["hangzhou", "浙江"], ["ningbo", "浙江"], ["wenzhou", "浙江"],
  ["安徽", "安徽"], ["安徽省", "安徽"], ["合肥", "安徽"], ["芜湖", "安徽"], ["蚌埠", "安徽"], ["马鞍山", "安徽"], ["安庆", "安徽"], ["黄山", "安徽"], ["anhui", "安徽"], ["hefei", "安徽"],
  ["福建", "福建"], ["福建省", "福建"], ["福州", "福建"], ["厦门", "福建"], ["泉州", "福建"], ["漳州", "福建"], ["莆田", "福建"], ["宁德", "福建"], ["fujian", "福建"], ["fuzhou", "福建"], ["xiamen", "福建"],
  ["江西", "江西"], ["江西省", "江西"], ["南昌", "江西"], ["赣州", "江西"], ["景德镇", "江西"], ["九江", "江西"], ["jiangxi", "江西"], ["nanchang", "江西"],
  ["山东", "山东"], ["山东省", "山东"], ["济南", "山东"], ["青岛", "山东"], ["烟台", "山东"], ["潍坊", "山东"], ["威海", "山东"], ["淄博", "山东"], ["临沂", "山东"], ["济宁", "山东"], ["shandong", "山东"], ["jinan", "山东"], ["qingdao", "山东"],
  ["河南", "河南"], ["河南省", "河南"], ["郑州", "河南"], ["洛阳", "河南"], ["开封", "河南"], ["新乡", "河南"], ["南阳", "河南"], ["henan", "河南"], ["zhengzhou", "河南"],
  ["湖北", "湖北"], ["湖北省", "湖北"], ["武汉", "湖北"], ["宜昌", "湖北"], ["襄阳", "湖北"], ["黄石", "湖北"], ["荆州", "湖北"], ["十堰", "湖北"], ["hubei", "湖北"], ["wuhan", "湖北"],
  ["湖南", "湖南"], ["湖南省", "湖南"], ["长沙", "湖南"], ["株洲", "湖南"], ["湘潭", "湖南"], ["衡阳", "湖南"], ["岳阳", "湖南"], ["常德", "湖南"], ["hunan", "湖南"], ["changsha", "湖南"],
  ["广东", "广东"], ["广东省", "广东"], ["广州", "广东"], ["深圳", "广东"], ["珠海", "广东"], ["东莞", "广东"], ["佛山", "广东"], ["惠州", "广东"], ["中山", "广东"], ["汕头", "广东"], ["湛江", "广东"], ["肇庆", "广东"], ["江门", "广东"], ["清远", "广东"], ["韶关", "广东"], ["guangdong", "广东"], ["guangzhou", "广东"], ["shenzhen", "广东"], ["zhuhai", "广东"], ["dongguan", "广东"], ["foshan", "广东"],
  ["广西", "广西"], ["广西壮族自治区", "广西"], ["南宁", "广西"], ["桂林", "广西"], ["柳州", "广西"], ["北海", "广西"], ["guangxi", "广西"], ["nanning", "广西"], ["guilin", "广西"],
  ["海南", "海南"], ["海南省", "海南"], ["海口", "海南"], ["三亚", "海南"], ["儋州", "海南"], ["hainan", "海南"], ["haikou", "海南"], ["sanya", "海南"],
  ["四川", "四川"], ["四川省", "四川"], ["成都", "四川"], ["绵阳", "四川"], ["德阳", "四川"], ["宜宾", "四川"], ["乐山", "四川"], ["泸州", "四川"], ["南充", "四川"], ["自贡", "四川"], ["sichuan", "四川"], ["chengdu", "四川"],
  ["贵州", "贵州"], ["贵州省", "贵州"], ["贵阳", "贵州"], ["遵义", "贵州"], ["安顺", "贵州"], ["guizhou", "贵州"], ["guiyang", "贵州"],
  ["云南", "云南"], ["云南省", "云南"], ["昆明", "云南"], ["大理", "云南"], ["丽江", "云南"], ["曲靖", "云南"], ["玉溪", "云南"], ["yunnan", "云南"], ["kunming", "云南"],
  ["西藏", "西藏"], ["西藏自治区", "西藏"], ["拉萨", "西藏"], ["日喀则", "西藏"], ["tibet", "西藏"], ["xizang", "西藏"], ["lhasa", "西藏"],
  ["陕西", "陕西"], ["陕西省", "陕西"], ["西安", "陕西"], ["咸阳", "陕西"], ["宝鸡", "陕西"], ["榆林", "陕西"], ["汉中", "陕西"], ["shaanxi", "陕西"], ["xi'an", "陕西"], ["xian", "陕西"],
  ["甘肃", "甘肃"], ["甘肃省", "甘肃"], ["兰州", "甘肃"], ["天水", "甘肃"], ["酒泉", "甘肃"], ["嘉峪关", "甘肃"], ["gansu", "甘肃"], ["lanzhou", "甘肃"],
  ["青海", "青海"], ["青海省", "青海"], ["西宁", "青海"], ["海东", "青海"], ["qinghai", "青海"], ["xining", "青海"],
  ["宁夏", "宁夏"], ["宁夏回族自治区", "宁夏"], ["银川", "宁夏"], ["石嘴山", "宁夏"], ["吴忠", "宁夏"], ["ningxia", "宁夏"], ["yinchuan", "宁夏"],
  ["新疆", "新疆"], ["新疆维吾尔自治区", "新疆"], ["乌鲁木齐", "新疆"], ["克拉玛依", "新疆"], ["喀什", "新疆"], ["伊犁", "新疆"], ["石河子", "新疆"], ["xinjiang", "新疆"], ["urumqi", "新疆"],
  ["台湾", "台湾"], ["台湾省", "台湾"], ["台北", "台湾"], ["新竹", "台湾"], ["台中", "台湾"], ["高雄", "台湾"], ["台南", "台湾"], ["taiwan", "台湾"], ["taipei", "台湾"], ["hsinchu", "台湾"], ["kaohsiung", "台湾"], ["taichung", "台湾"], ["tainan", "台湾"],
  ["香港", "香港"], ["香港特别行政区", "香港"], ["港大", "香港"], ["港科大", "香港"], ["港中文", "香港"], ["港城大", "香港"], ["港理工", "香港"], ["hong kong", "香港"], ["hongkong", "香港"], ["hkust", "香港"], ["cuhk", "香港"],
  ["澳门", "澳门"], ["澳门特别行政区", "澳门"], ["macau", "澳门"], ["macao", "澳门"],
];

const REMOTE_RE = /远程|线上|居家办公|不限地点|work\s*from\s*home|\bremote\b|\bhybrid\b|anywhere/i;
const NATIONWIDE_RE = /全国|多地|多城市|多个城市|国内不限|中国大陆|中国内地|全国多地|various locations|multiple locations|nationwide/i;
const OVERSEAS_RE = /美国|英国|德国|法国|日本|韩国|新加坡|加拿大|澳大利亚|澳洲|新西兰|瑞士|荷兰|瑞典|挪威|丹麦|芬兰|意大利|西班牙|葡萄牙|奥地利|比利时|爱尔兰|俄罗斯|印度|以色列|阿联酋|沙特|巴西|智利|阿根廷|墨西哥|南非|泰国|马来西亚|越南|印度尼西亚|菲律宾|土耳其|波兰|捷克|希腊|美国 ·|\bUSA\b|\bU\.S\.|United States|\bUK\b|United Kingdom|Germany|France|Japan|Korea|Singapore|Canada|Australia|Switzerland|Netherlands|Sweden|Europe|California|New York|London|Cambridge,? MA|San Francisco|Seattle|Boston|Toronto|Vancouver|Zurich|Munich|Berlin|Paris|Tokyo|Seoul/i;
const UNKNOWN_RE = /待确认|未知|见官网|tbd|unknown/i;

function aliasHit(haystack: string, alias: string): boolean {
  const needle = alias.toLowerCase();
  // Latin aliases need word-ish boundaries so "xian" does not match inside another word.
  if (/^[a-z0-9 .'-]+$/.test(needle)) {
    const escaped = needle.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return new RegExp(`(^|[^a-z])${escaped}([^a-z]|$)`).test(haystack);
  }
  return haystack.includes(needle);
}

export type ChinaLocationBucket = "province" | "remote" | "nationwide" | "overseas" | "unknown";

export interface ChinaLocationInfo {
  provinces: string[];
  bucket: ChinaLocationBucket;
}

export function resolveChinaProvinces(location: string): string[] {
  const text = (location || "").trim();
  if (!text) return [];
  const lower = text.toLowerCase();
  const found: string[] = [];
  for (const [alias, province] of PROVINCE_ALIASES) {
    if (aliasHit(lower, alias) && !found.includes(province)) {
      found.push(province);
    }
  }
  return found;
}

export function classifyChinaLocation(location: string, opts?: { isChina?: boolean }): ChinaLocationInfo {
  const text = (location || "").trim();
  const provinces = resolveChinaProvinces(text);
  if (provinces.length > 0) return { provinces, bucket: "province" };
  if (REMOTE_RE.test(text)) return { provinces: [], bucket: "remote" };
  if (OVERSEAS_RE.test(text) || opts?.isChina === false) return { provinces: [], bucket: "overseas" };
  if (NATIONWIDE_RE.test(text)) return { provinces: [], bucket: "nationwide" };
  if (!text || UNKNOWN_RE.test(text)) return { provinces: [], bucket: "unknown" };
  return { provinces: [], bucket: opts?.isChina ? "nationwide" : "unknown" };
}
