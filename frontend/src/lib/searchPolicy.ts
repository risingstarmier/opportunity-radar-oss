import rules from "../../../src/opportunity_radar/search_rules.json";
import type { BriefingArticle } from "../types";

export const spoken = rules.spoken.map(([pattern, value]) => [new RegExp(pattern, "gi"), value] as const);
export const aliases: Record<string, string[]> = rules.aliases;
export const canonical = new Map(Object.entries(rules.canonical));
export const facets = new Map(Object.entries(rules.facets).flatMap(([facet, labels]) =>
  labels.map(label => [label, facet] as const)));
export const patterns = Object.fromEntries(
  Object.entries(rules.patterns).map(([key, pattern]) => [key, new RegExp(pattern, "i")])
) as Record<keyof typeof rules.patterns, RegExp>;
export const macro = new Set<string>(rules.macro);
export const stop = new Set<string>(rules.stop);

export function fundingKind(text: string) {
  if (patterns.self.test(text)) return "自费";
  if (patterns.partial.test(text)) return "部分奖学金";
  if (patterns.noFull.test(text)) return "";
  if (patterns.full.test(text) || (patterns.tuition.test(text) && patterns.living.test(text))) return "全奖";
  return "";
}

export function workKind(item: BriefingArticle) {
  const opp = item.opportunity;
  const mode = opp?.employment?.work_mode || "";
  const context = [item.title, item.zh_title, opp?.zh_title, opp?.location, item.summary].join(" ");
  const all = context + " " + mode;
  if (patterns.noRemote.test(all)) return patterns.onsite.test(all) ? "现场" : "";
  for (const evidence of [mode, context]) {
    if (patterns.hybrid.test(evidence)) return "混合办公";
    if (patterns.onsite.test(evidence)) return "现场";
    if (patterns.remote.test(evidence)) return "远程";
  }
  return "";
}

export function stageKind(title: string, category: string, kind?: string) {
  if (patterns.postdoc.test(title)) return "博士后";
  if (patterns.internship.test(title)) return "实习";
  if (patterns.seniorAcademic.test(title) && !patterns.degree.test(title)) return "";
  if (patterns.regularJob.test(title) && (["job","summer_intern"].includes(category) || !patterns.degree.test(title))) return "";
  if (category === "summer_intern" || kind === "internship") return "实习";
  if (["phd","master"].includes(category) && patterns.jointDegree.test(title)) return "博士";
  if (patterns.masterProgram.test(title) && !patterns.degree.test(title)) return "硕士";
  if (category === "phd" || (!["job","master","conference"].includes(category) && patterns.degree.test(title))) return "博士";
  return "";
}
