import { useRef, useState } from "react";
import { api } from "../api";
import type { BriefingArticle, SmartSearchResponse } from "../types";

interface RequestState {
  query: string;
  pool: BriefingArticle[];
  result?: SmartSearchResponse;
  error?: boolean;
}

// Only an explicit search submits the current selection to a configured model.
export function useModelSearch(pool: BriefingArticle[], input: string, enabled: boolean) {
  const [request, setRequest] = useState<RequestState>();
  const sequence = useRef(0);
  const query = input.trim();
  const current = enabled && request?.pool === pool && request.query === query ? request : undefined;

  function resetModel() {
    sequence.current++;
    setRequest(undefined);
  }

  async function runModel() {
    if (!enabled || !query || !pool.length) return;
    const id = ++sequence.current;
    const scope = {query, pool};
    setRequest(scope);
    try {
      const result = await api.smartSearch({query, pool_ids:pool.map(item=>item.id), use_llm:true, limit:50});
      if (sequence.current === id) setRequest({...scope, result});
    } catch {
      if (sequence.current === id) setRequest({...scope, error:true});
    }
  }
  return {
    activeAi:current?.result,
    aiSearching:!!current && !current.result && !current.error,
    failed:current?.error,
    resetModel, runModel,
  };
}
