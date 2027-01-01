import type { BriefingArticle } from "../types";
import { formatDeadline } from "./opportunity";

import { spoken, patterns, aliases as CONCEPT_SYNONYMS, canonical, facets, fundingKind, stageKind, workKind,
  macro as MACRO_REGION_KEYS, stop as STOP_TOKENS } from "./searchPolicy";

const SORTED_CONCEPT_KEYS = [...new Set([...Object.keys(CONCEPT_SYNONYMS), ...canonical.keys()])]
  .sort((a, b) => b.length - a.length);

const FILLER_PREFIX_RE =
  /^(?:[\s,，。！？!?、；;：:…~～\-—]+|呃+|嗯+|啊+|噢+|哦+|诶+|唉+|那个|就是说?|请问一下|请问|麻烦你?|劳驾|你好|嗨|哈喽|请?帮我|给我|替我|能不能|可不可以|可以帮我|麻烦帮我|我想|我想要|我希望|我需要|我打算|我准备|正在|找一下|搜一下|查一下|看一下|筛一下|筛选一下|盘点一下|整理一下|列一下|列出|找一找|搜一搜|查一查|看一看|找找|搜搜|查查|看看|寻找|查找|搜索|查询|检索|筛选|推荐一下|推荐几个|推荐一些|推荐点|介绍几个|介绍一些|有没有什么|有没有|有啥|有什么|有哪些|哪里有|哪儿有|库里有|这里有|关于|有关|针对|面向)+/i;

const FILLER_SUFFIX_RE =
  /(?:[\s,，。！？!?、；;：:…~～]+|方面的(?:机会|项目|岗位|职位|招生|信息)|相关的?(?:机会|项目|岗位|职位|招生|信息)|有关的?(?:机会|项目|岗位|职位|招生|信息)|这一类(?:的)?(?:机会|项目)?|之类的?(?:机会|项目)?|的(?:机会|项目|岗位|职位|工作|招生|申请|信息|列表|推荐|汇总)|有哪些|有什么|有吗|好吗|可以吗|行吗|怎么样|如何|谢谢你?|多谢|[呢吗吧呀啊哦噢哇啦哈呐])+?$/i;

const NEG_CLAUSE_RE = new RegExp(patterns.negative.source, "gi");
const EXCEPT = new RegExp("(" + SORTED_CONCEPT_KEYS.filter(k => facets.has(canonical.get(k) || k))
  .map(k => k.replace(/[.*+?^$()|[\]\\]/g, "\\$&")).join("|") + ")\\s*除外", "gi");
const NEG_FALSE_POSITIVE_RE = /^(?:雅思|托福|语言|日语|法语|德语|韩语|英语|gre|gmat|toefl|ielts|申请费|版面费|推荐信|面试|套磁)/i;
const OPEN_ONLY_RE = patterns.open;
const NATURAL_LANG_HINT_RE = /(?:帮我|我想|有没有|哪些|什么|怎么|如何|适合|不需要|无需|免|友好|推荐|或者|还是|比较|最|包机票|包住宿|低gpa)/i;
const SPLIT_RE = /[\s,，。！？!?、；;：:/\\|()（）[\]【】「」『』《》<>"'“”‘’+＋&＆]+|(?:不需要|无需|不用|不限|适合于?|面向|针对|友好|要求|条件|可以申|能申)+|[的地得和与跟及或以及在去到里中内上下个条项类种些]+/;
const LATIN_TOK_RE = /[a-zA-Z0-9+#.*-]{2,28}/g;
const CJK_RUN_RE = /[\u4e00-\u9fff]+/g;

export interface SearchClause {
  label: string;
  aliases: string[];
  facet?: string;
  choices?: string[];
}

export interface ParsedSmartQuery {
  raw: string;
  cleaned: string;
  clauses: SearchClause[];
  excludeTerms: string[];
  excludedFacets: string[];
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
    return { raw: "", cleaned: "", clauses: [], excludeTerms: [], excludedFacets: [], onlyOpen: false, isNaturalLanguage: false };
  }

  const isNaturalLanguage = NATURAL_LANG_HINT_RE.test(raw) || raw.length >= 9 || /\s/.test(raw.trim());
  const onlyOpen = OPEN_ONLY_RE.test(raw);
  const excludeTerms: string[] = [];
  const excludedFacets: string[] = [];

  let working = raw.replace(EXCEPT," 不含$1 ");
  if (onlyOpen) working = working.replace(new RegExp(OPEN_ONLY_RE.source,"gi"), " ");
  for (const m of working.matchAll(NEG_CLAUSE_RE)) {
    let target = (m[1] || "").trim().toLowerCase().replace(/[的呢吗吧呀啊]+$/, "");
    if (!target || NEG_FALSE_POSITIVE_RE.test(target)) continue;
    const token = SORTED_CONCEPT_KEYS.find(k => /[\u4e00-\u9fff]/.test(k) &&
      target.startsWith(k) && facets.has(canonical.get(k) || k));
    const suffix = token ? target.slice(token.length) : "";
    target = token || target;
    target = canonical.get(target) || target;
    if (facets.has(target)) {
      excludedFacets.push(target);
    } else if (Object.hasOwn(CONCEPT_SYNONYMS,target)) {
      excludeTerms.push(target, ...CONCEPT_SYNONYMS[target].slice(0, 8).map((s) => s.toLowerCase()));
    } else {
      excludeTerms.push(target);
    }
    working = working.replace(m[0], " " + suffix + " ");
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

  for (const [pattern, value] of spoken) cleaned = cleaned.replace(pattern, value).trim() || cleaned;
  let residual = cleaned.toLowerCase();
  const clauses: SearchClause[] = [];
  const seenLabels = new Set<string>();

  const pushClause = (label: string, aliases: string[]) => {
    const key = label.toLowerCase();
    if (seenLabels.has(key)) return;
    seenLabels.add(key);
    const facet = facets.get(label);
    const group = facet && clauses.find(c => c.facet === facet);
    if (group) {
      group.choices!.push(label);
      group.label += "或" + label;
      group.aliases.push(...aliases);
      return;
    }
    clauses.push({ label, facet, choices: facet ? [label] : undefined,
      aliases: [...new Set(aliases.map((a) => a.toLowerCase()))] });
  };

  for (const ckey of SORTED_CONCEPT_KEYS) {
    const ckLow = ckey.toLowerCase();
    if (/^[\x20-\x7e]+$/.test(ckLow)) {
      const esc = ckLow.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const re = new RegExp(`(?<![a-z0-9])${esc}(?![a-z0-9])`, "gi");
      if (!re.test(residual)) continue;
      residual = residual.replace(re, " ");
    } else {
      if (!residual.includes(ckLow)) continue;
      residual = residual.split(ckLow).join(" ");
    }
    const label = canonical.get(ckey) || ckey;
    pushClause(label, [label, ...CONCEPT_SYNONYMS[label]]);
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
    cleaned: onlyOpen || excludedFacets.length || excludeTerms.length ? raw : cleaned,
    clauses,
    excludeTerms: [...new Set(excludeTerms)],
    excludedFacets,
    onlyOpen,
    isNaturalLanguage,
  };
}

export function aliasInText(alias: string, textLow: string): boolean {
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

export function allowed(item: BriefingArticle, parsed: ParsedSmartQuery): boolean {
  const opp = item.opportunity;
  if (parsed.onlyOpen) {
    const date = formatDeadline(opp?.deadline);
    if (date.tone === "unknown" || date.tone === "expired") return false;
  }
  const title = [item.title, item.zh_title, opp?.zh_title].join(" ").toLowerCase();
  const location = (opp?.location || "").trim().toLowerCase();
  const primary = [title, location, opp?.institution, opp?.category, item.platform, item.subfield,
    item.subfield_label, opp?.funding, opp?.funding_tier, ...(item.tags || []),
    opp?.employment?.work_mode].join(" ").toLowerCase();
  if (parsed.excludeTerms.some(term => aliasInText(term,primary))) return false;
  const matches = (label: string) => {
    switch (facets.get(label)) {
      case "stage": return (label === "博士" && patterns.jointPostdoc.test(title)) || stageKind(title, opp?.category || item.type || "", opp?.employment?.kind) === label;
      case "funding": return (opp?.funding_tier === "self_funded" ? "自费" :
        fundingKind([opp?.funding, title].join(" "))) === label;
      case "work": return workKind(item) === label;
      default: {
        const place = ["", "待确认", "unknown", "未知", "见官网"].includes(location)
          ? [title, opp?.institution].join(" ").toLowerCase() : location;
        return [label,...CONCEPT_SYNONYMS[label]].some(a => aliasInText(a.toLowerCase(), place));
      }
    }
  };
  return !parsed.excludedFacets.some(matches) &&
    parsed.clauses.every(cl => !cl.choices || cl.choices.some(matches));
}

export function smartFilterAndRankArticles(
  items: BriefingArticle[],
  rawQuery: string,
  extraText?: (item: BriefingArticle) => string,
): { items: BriefingArticle[]; parsed: ParsedSmartQuery; exactMode: boolean } {
  const parsed = parseSmartQuery(rawQuery);
  if (!parsed.raw) {
    return { items, parsed, exactMode: true };
  }

  const fullHits: Array<{ item: BriefingArticle; score: number }> = [];
  const partialHits: Array<{ item: BriefingArticle; coverage: number; score: number }> = [];

  for (const item of items) {
    const opp = item.opportunity;
    if (!allowed(item, parsed)) continue;

    const titleZone = `${item.zh_title || ""} ${opp?.zh_title || ""} ${item.title || ""}`.toLowerCase();
    const metaZone = `${opp?.location || ""} ${opp?.institution || ""} ${item.platform || ""} ${opp?.platform || ""} ${opp?.category || ""} ${opp?.category_label || ""} ${item.subfield || ""} ${item.subfield_label || ""} ${opp?.subfield_label || ""} ${opp?.funding_tier || ""} ${(item.tags || []).join(" ")}`.toLowerCase();
    const employment = [extraText?.(item), ...Object.values(opp?.employment || {})].join(" ");
    const condZone = `${employment} ${item.source || ""} ${opp?.funding || ""} ${opp?.eligibility || ""} ${opp?.zh_oneliner || ""} ${item.zh_oneliner || ""} ${(opp?.stage_tags || []).join(" ")} ${opp?.user_note || ""} ${item.user_note || ""}`.toLowerCase();
    const bodyZone = `${(item.summary || "").slice(0, 700)} ${opp?.evidence_quote || ""}`.toLowerCase();

    const primaryBlob = `${titleZone} ${metaZone} ${(opp?.funding || "").toLowerCase()}`;
    if (parsed.clauses.length === 0) {
      if (parsed.onlyOpen || parsed.excludeTerms.length > 0 || parsed.excludedFacets.length > 0) {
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
      if (cl.facet) {
        score += 62;
        matchedCount++;
        continue;
      }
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
    const tieBreak = (item.match_score ?? 50) * 0.25 + (item.heat_score ?? 50) * 0.1;

    if (coverage >= 0.999 || parsed.clauses.length <= 1) {
      fullHits.push({ item, score: score + (parsed.clauses.length > 1 ? 45 * parsed.clauses.length : 0) + tieBreak });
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
