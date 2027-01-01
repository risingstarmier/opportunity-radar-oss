import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import type { BriefingArticle } from "../types";
import { parseSmartQuery, smartFilterAndRankArticles } from "./smartSearch";

type Reply = Awaited<ReturnType<typeof api.localSearch>>;

export function useIndexedSearch(
  items: BriefingArticle[],
  query: string,
  extra?: (item: BriefingArticle) => string,
  snapshot = false,
) {
  const q = query.trim();
  const enabled = !snapshot && !!q && !!items.length;
  const [result, setResult] = useState<{ q: string; pool: BriefingArticle[]; reply: Reply | null }>();
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      const reply = await api.localSearch(q, items.map(it => it.id), controller.signal).catch(() => null);
      if (!controller.signal.aborted) setResult({ q, pool: items, reply });
    }, 120);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [enabled, items, q]);

  return useMemo(() => {
    const current = enabled && result?.pool === items && result.q === q ? result : null;
    if (current?.reply) {
      const byId = new Map(items.map(it => [it.id, it]));
      const { missing, matched_ids } = current.reply;
      const ranked = matched_ids.flatMap(id => {
        const item = byId.get(id);
        return item ? [missing?.[id]?.length ? {...item, missing:missing[id]} : item] : [];
      });
      return { items: ranked, related: current.reply.semantic_ids.length, parsed: parseSmartQuery(q), pending: false, exactMode: current.reply.exact };
    }
    // Give small boards immediate feedback. Never rescore a large pool on each keystroke.
    if (enabled && !current && items.length > 500) {
      return { items: [], pending: true, parsed: parseSmartQuery(q), exactMode: true };
    }
    return { ...smartFilterAndRankArticles(items, q, extra), pending: false };
  }, [enabled, result, items, q, extra]);
}
