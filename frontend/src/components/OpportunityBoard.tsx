import { Dictation } from "./Dictation";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUpRight,
  Bookmark,
  Building2,
  CalendarClock,
  CalendarPlus,
  CheckCircle2,
  ClipboardPaste,
  Coins,
  Columns2,
  Compass,
  ExternalLink,
  EyeOff,
  Flame,
  Globe,
  GraduationCap,
  Grid2X2,
  LayoutGrid,
  Map as MapIcon,
  MapPin,
  MessageSquare,
  Quote,
  RefreshCw,
  ScanSearch,
  Search,
  Sparkles,
  Wallet,
  X,
} from "lucide-react";
import { api } from "../api";
import type { AdvisorDigest, BriefingArticle, RadarProfile, SmartSearchResponse, TaskProgressItem, UserOpportunityStatus, VoiceSettingsPublic } from "../types";
import { AdvisorBento } from "./AdvisorBento";
import { HelpTip } from "./HelpTip";
import { ProfileRibbon } from "./ProfileRibbon";
import { smartFilterAndRankArticles } from "../lib/smartSearch";
import {
  FUNDING_META,
  FUNDING_ORDER,
  MAP_H,
  MAP_W,
  STAGE_LABELS,
  WORLD_LANDS,
  categoryMetaFor,
  formatDeadline,
  fundingKey,
  platformOf,
  project,
  regionGroup,
  resolvePlace,
  safeExternalHref,
  type CatFilter,
  type FundingKey,
  type PlaceDef,
} from "../lib/opportunity";

interface Props {
  domainName: string;
  voice?: VoiceSettingsPublic;
  items: BriefingArticle[];
  loading?: boolean;
  categories?: Array<{ key: string; label: string }>;
  profile?: RadarProfile;
  advisor?: AdvisorDigest;
  hasApiKey?: boolean;
  pendingEnrichment?: number;
  externalSelectedId?: number | null;
  onClearExternalSelected?: () => void;
  externalSearch?: string | null;
  onClearExternalSearch?: () => void;
  onDiscoverGoal?: (goal: string) => void;
  onAskAssistant?: (opp: BriefingArticle | null, initialQuestion?: string) => void;
  onOpenSettings?: (tab: "llm" | "voice" | "notify" | "mobile" | "integrations" | "health" | "profile") => void;
  onOpenClip?: (initialUrl?: string) => void;
  onToast: (msg: string) => void;
}

type ViewMode = "cards" | "platform" | "funding" | "map";
type Density = "two" | "four";
type FunnelFilter = "all" | "saved" | "preparing" | "applied";
type TopLimit = 5 | 10 | 30 | 0;

const REGION_BADGE_TEXT: Record<string, string> = {
  global: "全球",
  overseas_only: "仅海外",
  china_only: "仅国内",
};

const STATUS_META: Record<UserOpportunityStatus, { label: string; cls: string }> = {
  new: { label: "未标记", cls: "chip" },
  saved: { label: "已收藏", cls: "chip accent" },
  preparing: { label: "准备材料", cls: "chip warn" },
  applied: { label: "已投递", cls: "chip ok" },
  hidden: { label: "已隐藏", cls: "chip" },
};

function statusOf(art: BriefingArticle): UserOpportunityStatus {
  return (art.opportunity?.user_status || art.user_status || "new") as UserOpportunityStatus;
}

function OpportunityCard({
  art,
  idx,
  isLead,
  compact,
  categories,
  onQuickSave,
  onOpen,
}: {
  art: BriefingArticle;
  idx: number;
  isLead: boolean;
  compact: boolean;
  categories?: Array<{ key: string; label: string }>;
  onQuickSave: (art: BriefingArticle) => void;
  onOpen: () => void;
}) {
  const opp = art.opportunity;
  const catKey = opp?.category || art.type || "phd";
  const cm = categoryMetaFor(catKey, categories);
  const dl = formatDeadline(opp?.deadline);
  const funding = fundingKey(opp?.funding, opp?.funding_tier);
  const place = resolvePlace(opp?.location);
  const alsoCount = (opp?.also_platforms ?? art.also_platforms ?? []).length;
  const redFlags = opp?.red_flags ?? [];
  const zhTitle = opp?.zh_title || art.zh_title || art.title;
  const ust = statusOf(art);
  const isTracked = ust === "saved" || ust === "preparing" || ust === "applied";

  return (
    <article
      className={`bento-card ${isLead ? "lead" : ""} ${compact ? "compact" : ""} ${
        opp?.fit_label === "high" ? "high-fit-card" : ""
      } fade-in`}
      style={{ animationDelay: `${Math.min(idx, 8) * 30}ms` }}
      onClick={onOpen}
    >
      <div>
        {/* De-noised 3-anchor top bar */}
        <div className="row-between" style={{ gap: 6, marginBottom: 8 }}>
          <div className="opp-card-tags" style={{ marginBottom: 0 }}>
            <span className={cm.cls}>{opp?.category_label || cm.label}</span>
            {(opp?.subfield_label || art.subfield_label) && (
              <span
                className="opp-tag subfield-pill"
                title={`arXiv 研究方向：${opp?.subfield || art.subfield || ""}`}
              >
                {opp?.subfield_label || art.subfield_label}
              </span>
            )}
            <span className={`opp-tag time-tag tone-${dl.tone}`} title={dl.text}>
              <CalendarClock size={11} /> {dl.tagText}
            </span>
            {isTracked && opp?.recent_change && <span className="opp-tag">记录有变化</span>}
            {ust !== "new" && <span className={STATUS_META[ust].cls}>{STATUS_META[ust].label}</span>}
          </div>
          <button
            type="button"
            className={`card-star-btn ${isTracked ? "active" : ""}`}
            onClick={(e) => {
              e.stopPropagation();
              onQuickSave(art);
            }}
            title={isTracked ? "取消收藏" : "收藏"}
            aria-label="收藏项目"
          >
            <Bookmark size={13} fill={isTracked ? "currentColor" : "none"} />
          </button>
        </div>

        <h3 className={`bento-title ${isLead ? "lead" : ""}`}>{zhTitle}</h3>

        {/* Clean single-line institution + place + funding summary */}
        <div className="card-meta-inline">
          <span>{opp?.institution || art.source}</span>
          <span>·</span>
          <span>
            <MapPin size={11} style={{ verticalAlign: "-1px" }} /> {place.label}
          </span>
          {!compact && (
            <>
              <span>·</span>
              <span className={`meta-funding ${FUNDING_META[funding].cls}`}>
                {FUNDING_META[funding].short}
              </span>
            </>
          )}
        </div>

        {redFlags.length > 0 && !compact && (
          <div className="redflag-row">
            {redFlags.slice(0, 2).map((flag) => (
              <span key={flag} className="redflag-pill">
                <AlertTriangle size={10} /> {flag}
              </span>
            ))}
          </div>
        )}

        <p className={`bento-oneliner ${isLead ? "lead" : ""}`}>
          {opp?.zh_oneliner || art.zh_oneliner || art.reason}
        </p>
      </div>

      <div className="bento-footer">
        {!compact && (
          <span className="read-cue">
            {platformOf(art)}
            {alsoCount > 0 ? ` (+${alsoCount}源)` : ""} · 查看详情 <ArrowUpRight size={13} />
          </span>
        )}
        <a
          className={`btn sm ${compact ? "btn-compact" : ""}`}
          href={safeExternalHref(opp?.apply_url || art.url)}
          target="_blank"
          rel="noreferrer"
          onClick={(e) => e.stopPropagation()}
        >
          {compact ? "官网" : "官网直达"} <ExternalLink size={12} />
        </a>
      </div>
    </article>
  );
}

function CardGrid({
  items,
  onOpen,
  onQuickSave,
  density,
  categories,
  leadFirst = false,
}: {
  items: BriefingArticle[];
  onOpen: (art: BriefingArticle) => void;
  onQuickSave: (art: BriefingArticle) => void;
  density: Density;
  categories?: Array<{ key: string; label: string }>;
  leadFirst?: boolean;
}) {
  const compact = density === "four";
  const [page,setPage] = useState(0);
  const grid = useRef<HTMLDivElement>(null);
  const size = compact ? 24 : 12;
  const pages = Math.ceil(items.length / size);
  const current = Math.min(page, Math.max(0,pages-1));
  const signature = items.map(x=>x.id).join(",");
  useEffect(()=>setPage(0),[signature,size]);
  const jump = (next:number) => {
    setPage(next);
    grid.current?.scrollIntoView({block:"start"});
  };
  return (<>
    <div ref={grid} style={{scrollMarginTop:130}} className={`bento-grid ${compact ? "dense-4" : ""}`}>
      {items.slice(current*size,(current+1)*size).map((art, idx) => (
        <OpportunityCard
          key={art.id}
          art={art}
          idx={idx}
          isLead={leadFirst && !compact && current===0 && idx === 0}
          compact={compact}
          categories={categories}
          onQuickSave={onQuickSave}
          onOpen={() => onOpen(art)}
        />
      ))}
    </div>
    {pages>1 && <nav className="or-pages" aria-label="翻页">
      <button className="btn" disabled={current===0} onClick={()=>jump(current-1)}>上一页</button>
      <select aria-label="跳转页码" className="input" value={current} onChange={e=>jump(Number(e.target.value))}>
        {Array.from({length:pages},(_,i)=><option key={i} value={i}>第 {i+1} / {pages} 页</option>)}
      </select>
      <button className="btn" disabled={current+1===pages} onClick={()=>jump(current+1)}>下一页</button>
    </nav>}
    </>
  );
}

export function OpportunityBoard({
  domainName,
  voice,
  items,
  loading = false,
  categories,
  profile,
  advisor,
  hasApiKey = false,
  pendingEnrichment = 0,
  externalSelectedId = null,
  onClearExternalSelected,
  externalSearch = null,
  onClearExternalSearch,
  onDiscoverGoal,
  onAskAssistant,
  onOpenSettings,
  onOpenClip,
  onToast,
}: Props) {
  const qc = useQueryClient();
  const [cat, setCat] = useState<CatFilter>("all");
  const [subfield, setSubfield] = useState<string>("all");
  const [funnel, setFunnel] = useState<FunnelFilter>("all");
  const [topLimit, setTopLimit] = useState<TopLimit>(0);
  const [search, setSearch] = useState("");
  const [highFitOnly, setHighFitOnly] = useState(false);
  const [heatFilter, setHeatFilter] = useState<"all" | "L3_hot" | "L2_warm">("all");
  const [hideRedFlags, setHideRedFlags] = useState(false);
  const [sortByDeadline, setSortByDeadline] = useState(false);
  const [viewMode, setViewMode] = useState<ViewMode>("cards");
  const [density, setDensity] = useState<Density>("two");
  const [selectedPlatform, setSelectedPlatform] = useState<string>("all");
  const [selectedFunding, setSelectedFunding] = useState<string>("all");
  const [selectedRegion, setSelectedRegion] = useState<string>("all");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [memoDraft, setMemoDraft] = useState("");
  const [aiSearch, setAiSearch] = useState<SmartSearchResponse | null>(null);
  const [aiSearching, setAiSearching] = useState(false);
  const [useLexicalOverride, setUseLexicalOverride] = useState(false);
  const searchSeq = useRef(0);

  useEffect(() => {
    if (!externalSearch) return;
    setSearch(externalSearch);
    setCat("all");
    setSubfield("all");
    setFunnel("all");
    onClearExternalSearch?.();
  }, [externalSearch, onClearExternalSearch]);

  const selected = useMemo(
    () => (selectedId === null ? null : items.find((i) => i.id === selectedId) ?? null),
    [items, selectedId],
  );

  useEffect(() => {
    if (externalSelectedId !== null && externalSelectedId !== undefined) {
      setSelectedId(externalSelectedId);
      onClearExternalSelected?.();
    }
  }, [externalSelectedId, onClearExternalSelected]);

  useEffect(() => {
    setMemoDraft(selected?.opportunity?.user_note || selected?.user_note || "");
  }, [selected?.id]);

  useEffect(() => {
    if (!selected) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setSelectedId(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selected]);

  const [refreshFollow, setRefreshFollow] = useState(false);
  const refreshStartRef = useRef(0);
  const refreshMut = useMutation({
    mutationFn: api.refreshOpportunities,
    onSuccess: (res) => {
      if (res.status === "started") {
        refreshStartRef.current = Date.now();
        setRefreshFollow(true);
        onToast("已开始后台刷新，完成后自动提示");
        void qc.invalidateQueries({ queryKey: ["tasks-progress"] });
        return;
      }
      const extra = [
        res.deduped ? `去重 ${res.deduped} 条` : "",
        res.enriched ? `生成摘要 ${res.enriched} 条` : "",
      ]
        .filter(Boolean)
        .join("，");
      onToast(
        `同步完成：拉取 ${res.fetched}，新增 ${res.inserted}，更新 ${res.updated}` +
          (extra ? `（${extra}）` : ""),
      );
      void qc.invalidateQueries({ queryKey: ["briefing"] });
      void qc.invalidateQueries({ queryKey: ["sources"] });
    },
    onError: (err: Error) => onToast(`刷新失败: ${err.message}`),
  });

  const enrichMut = useMutation({
    mutationFn: () => api.enrichOpportunities({ limit: 32 }),
    onSuccess: (res) => {
      onToast(res.message);
      void qc.invalidateQueries({ queryKey: ["briefing"] });
      void qc.invalidateQueries({ queryKey: ["settings"] });
    },
    onError: (err: Error) => onToast(`生成摘要失败: ${err.message}`),
  });

  const deepBatchMut = useMutation({
    mutationFn: () => api.deepEnrichBatch({ limit: 6, force: false }),
    onSuccess: (res) => {
      onToast(res.message);
      void qc.invalidateQueries({ queryKey: ["briefing"] });
    },
    onError: (err: Error) => onToast(`无法获取详情: ${err.message}`),
  });

  const deepOneMut = useMutation({
    mutationFn: (id: number) => api.deepEnrichOne(id, true),
    onSuccess: (res) => {
      onToast(res.message);
      void qc.invalidateQueries({ queryKey: ["briefing"] });
    },
    onError: (err: Error) => onToast(`无法获取原文: ${err.message}`),
  });

  const heatEscalateMut = useMutation({
    mutationFn: () => api.recomputeHeat({ auto_deep_crawl_hot: true, deep_crawl_limit: 4 }),
    onSuccess: (res) => {
      onToast(res.message);
      void qc.invalidateQueries({ queryKey: ["briefing"] });
    },
    onError: (err: Error) => onToast(`更新热度失败: ${err.message}`),
  });

  const demoSeedMut = useMutation({
    mutationFn: api.seedDemo,
    onSuccess: (res) => {
      onToast(res.message);
      void qc.invalidateQueries({ queryKey: ["briefing"] });
      void qc.invalidateQueries({ queryKey: ["sources"] });
    },
    onError: (err: Error) => onToast(`演示数据加载失败: ${err.message}`),
  });

  const isRunningHeavy = enrichMut.isPending || refreshMut.isPending || refreshFollow || deepBatchMut.isPending;
  const progressQ = useQuery({
    queryKey: ["tasks-progress"],
    queryFn: api.tasksProgress,
    enabled: isRunningHeavy,
    refetchInterval: isRunningHeavy ? 800 : false,
  });
  const activeTask =
    progressQ.data?.enrich?.running
      ? { kind: "生成摘要", ...progressQ.data.enrich }
      : progressQ.data?.sync?.running
        ? { kind: "来源同步", ...progressQ.data.sync }
        : progressQ.data?.refresh?.running
          ? { kind: "刷新来源", ...progressQ.data.refresh }
          : isRunningHeavy
            ? {
                kind: enrichMut.isPending ? "生成摘要" : deepBatchMut.isPending ? "获取原文" : "来源同步",
                done: 0,
                total: 0,
                percent: 12,
                label: enrichMut.isPending
                  ? "正在连接模型…"
                  : deepBatchMut.isPending
                    ? "正在获取前 6 项的原文…"
                    : "正在并行连接各官方来源…",
              }
            : null;

  useEffect(() => {
    if (!refreshFollow) return;
    const p = progressQ.data;
    if (!p || progressQ.dataUpdatedAt < refreshStartRef.current) return;
    const active = Boolean(
      (p.refresh as TaskProgressItem | undefined)?.running || p.sync?.running || p.enrich?.running,
    );
    if (active) return;
    setRefreshFollow(false);
    void qc.invalidateQueries({ queryKey: ["briefing"] });
    void qc.invalidateQueries({ queryKey: ["sources"] });
    void qc.invalidateQueries({ queryKey: ["tasks-progress"] });
    const label = p.refresh?.label;
    if (label) onToast(label);
  }, [refreshFollow, progressQ.data, progressQ.dataUpdatedAt, qc, onToast]);

  const statusMut = useMutation({
    mutationFn: ({ id, user_status, user_note }: { id: number; user_status?: string; user_note?: string }) =>
      api.updateOpportunityStatus(id, { user_status, user_note }),
    onSuccess: (res, vars) => {
      if (vars.user_status === "hidden") {
        setSelectedId(null);
        onToast("已隐藏，不再展示");
      } else if (vars.user_status) {
        onToast(`状态已更新为「${STATUS_META[res.user_status as UserOpportunityStatus]?.label || res.user_status}」`);
      } else {
        onToast("个人备忘已保存");
      }
      void qc.invalidateQueries({ queryKey: ["briefing"] });
    },
    onError: (err: Error) => onToast(`操作失败: ${err.message}`),
  });

  const handleQuickSave = (art: BriefingArticle) => {
    const cur = statusOf(art);
    const next = cur === "new" ? "saved" : "new";
    statusMut.mutate({ id: art.id, user_status: next });
  };

  const effectiveCategories = useMemo(
    () =>
      categories && categories.length > 0
        ? categories
        : [
            { key: "phd", label: "全奖博士" },
            { key: "master", label: "全奖硕士" },
            { key: "summer_intern", label: "暑研 / 实习" },
            { key: "job", label: "科研岗位" },
            { key: "conference", label: "国际会议" },
          ],
    [categories],
  );

  const visiblePool = useMemo(
    () => items.filter((it) => it.opportunity?.fit_label !== "irrelevant"),
    [items],
  );

  const funnelCounts = useMemo(() => {
    const c = { saved: 0, preparing: 0, applied: 0 };
    for (const it of visiblePool) {
      const s = statusOf(it);
      if (s === "saved") c.saved += 1;
      else if (s === "preparing") c.preparing += 1;
      else if (s === "applied") c.applied += 1;
    }
    return c;
  }, [visiblePool]);

  const countsByCat = useMemo(() => {
    const map: Record<string, number> = { all: visiblePool.length };
    for (const it of visiblePool) {
      const k = it.opportunity?.category || it.type;
      map[k] = (map[k] || 0) + 1;
    }
    return map;
  }, [visiblePool]);

  const subfieldOptions = useMemo(() => {
    const counts = new Map<string, { key: string; label: string; count: number }>();
    for (const it of visiblePool) {
      const key = it.opportunity?.subfield || it.subfield || "";
      const label = it.opportunity?.subfield_label || it.subfield_label || "";
      if (!key || !label) continue;
      const cur = counts.get(key) || { key, label, count: 0 };
      cur.count += 1;
      counts.set(key, cur);
    }
    return [...counts.values()].sort((a, b) => b.count - a.count);
  }, [visiblePool]);

  const highFitCount = useMemo(
    () => visiblePool.filter((it) => it.opportunity?.fit_label === "high").length,
    [visiblePool],
  );

  const hotCount = useMemo(
    () => visiblePool.filter((it) => (it.heat_tier || it.opportunity?.heat_tier) === "L3_hot").length,
    [visiblePool],
  );

  const preSearchPool = useMemo(() => {
    let list = visiblePool;
    if (funnel !== "all") {
      list = list.filter((it) => statusOf(it) === funnel);
    }
    if (cat !== "all") {
      list = list.filter((it) => (it.opportunity?.category || it.type) === cat);
    }
    if (subfield !== "all") {
      list = list.filter((it) => (it.opportunity?.subfield || it.subfield || "") === subfield);
    }
    if (highFitOnly) {
      list = list.filter((it) => it.opportunity?.fit_label === "high");
    }
    if (heatFilter === "L3_hot") {
      list = list.filter((it) => (it.heat_tier || it.opportunity?.heat_tier) === "L3_hot");
    } else if (heatFilter === "L2_warm") {
      list = list.filter((it) =>
        ["L3_hot", "L2_warm"].includes(it.heat_tier || it.opportunity?.heat_tier || ""),
      );
    }
    if (hideRedFlags) {
      list = list.filter((it) => (it.opportunity?.red_flags?.length ?? 0) === 0);
    }
    return list;
  }, [visiblePool, funnel, cat, subfield, highFitOnly, heatFilter, hideRedFlags]);

  const localSmart = useMemo(
    () => smartFilterAndRankArticles(preSearchPool, search),
    [preSearchPool, search],
  );

  const runAiSemanticSearch = async (rawQ: string) => {
    const q = rawQ.trim();
    if (!q || !hasApiKey) return;
    const reqId = ++searchSeq.current;
    setAiSearching(true);
    setUseLexicalOverride(false);
    try {
      const res = await api.smartSearch({ query: q, use_llm: true, limit: 50 });
      if (searchSeq.current === reqId) {
        setAiSearch(res);
      }
    } catch {
      /* fallback cleanly to localSmart */
    } finally {
      if (searchSeq.current === reqId) setAiSearching(false);
    }
  };

  useEffect(() => {
    const q = search.trim();
    searchSeq.current += 1;
    setAiSearching(false);
    setUseLexicalOverride(false);
    if (!q) {
      setAiSearch(null);
      return;
    }
    if (aiSearch && aiSearch.query !== q) {
      setAiSearch(null);
    }
    if (!hasApiKey || q.length < 2) return;
    const shouldAutoAi =
      localSmart.parsed.isNaturalLanguage ||
      localSmart.parsed.clauses.length >= 2 ||
      localSmart.items.length <= 3;
    if (!shouldAutoAi) return;
    const timer = window.setTimeout(() => {
      void runAiSemanticSearch(q);
    }, 580);
    return () => window.clearTimeout(timer);
  }, [search, hasApiKey]);

  const activeAi = aiSearch && aiSearch.query === search.trim() && !useLexicalOverride ? aiSearch : null;

  const baseFiltered = useMemo(() => {
    let list: BriefingArticle[];
    if (search.trim() && activeAi && activeAi.mode === "ai_semantic") {
      const byId = new Map(preSearchPool.map((it) => [it.id, it]));
      list = activeAi.matched_ids.map((id) => byId.get(id)).filter((x): x is BriefingArticle => Boolean(x));
    } else {
      list = localSmart.items;
    }
    if (sortByDeadline) {
      const sorted = [...list].sort((a, b) => {
        const da = formatDeadline(a.opportunity?.deadline).days;
        const db = formatDeadline(b.opportunity?.deadline).days;
        if (da !== null && db !== null) {
          if (da < 0 && db >= 0) return 1;
          if (db < 0 && da >= 0) return -1;
          return da - db;
        }
        if (da !== null && da >= 0) return -1;
        if (db !== null && db >= 0) return 1;
        return (b.match_score ?? b.score ?? 0) - (a.match_score ?? a.score ?? 0);
      });
      return topLimit > 0 ? sorted.slice(0, topLimit) : sorted;
    }
    return topLimit > 0 ? list.slice(0, topLimit) : list;
  }, [preSearchPool, localSmart.items, activeAi, search, sortByDeadline, topLimit]);

  const platformGroups = useMemo(() => {
    const groups = new Map<string, BriefingArticle[]>();
    for (const it of baseFiltered) {
      const key = platformOf(it);
      const list = groups.get(key) || [];
      list.push(it);
      groups.set(key, list);
    }
    return [...groups.entries()].sort((a, b) => b[1].length - a[1].length);
  }, [baseFiltered]);

  const fundingGroups = useMemo(() => {
    const groups = new Map<FundingKey, BriefingArticle[]>();
    for (const it of baseFiltered) {
      const key = fundingKey(it.opportunity?.funding, it.opportunity?.funding_tier);
      const list = groups.get(key) || [];
      list.push(it);
      groups.set(key, list);
    }
    return FUNDING_ORDER.filter((key) => groups.has(key)).map(
      (key) => [key, groups.get(key) || []] as const,
    );
  }, [baseFiltered]);

  const mapGroups = useMemo(() => {
    const groups = new Map<string, { place: PlaceDef; items: BriefingArticle[] }>();
    for (const it of baseFiltered) {
      const place = resolvePlace(it.opportunity?.location);
      const group = groups.get(place.key) || { place, items: [] };
      group.items.push(it);
      groups.set(place.key, group);
    }
    return [...groups.values()].sort((a, b) => b.items.length - a.items.length);
  }, [baseFiltered]);

  const mapFiltered = useMemo(() => {
    if (selectedRegion === "all") return baseFiltered;
    return baseFiltered.filter(
      (it) => resolvePlace(it.opportunity?.location).key === selectedRegion,
    );
  }, [baseFiltered, selectedRegion]);

  // Auto-reset sub-dimension filters if active filter narrows them out
  useEffect(() => {
    if (selectedPlatform !== "all" && !platformGroups.some(([n]) => n === selectedPlatform)) {
      setSelectedPlatform("all");
    }
  }, [platformGroups, selectedPlatform]);

  useEffect(() => {
    if (selectedFunding !== "all" && !fundingGroups.some(([k]) => k === selectedFunding)) {
      setSelectedFunding("all");
    }
  }, [fundingGroups, selectedFunding]);

  useEffect(() => {
    if (selectedRegion !== "all" && !mapGroups.some(({ place }) => place.key === selectedRegion)) {
      setSelectedRegion("all");
    }
  }, [mapGroups, selectedRegion]);

  const platformItems = useMemo(() => {
    if (selectedPlatform === "all") return baseFiltered;
    return baseFiltered.filter((it) => platformOf(it) === selectedPlatform);
  }, [baseFiltered, selectedPlatform]);

  const fundingItems = useMemo(() => {
    if (selectedFunding === "all") return baseFiltered;
    return baseFiltered.filter(
      (it) => fundingKey(it.opportunity?.funding, it.opportunity?.funding_tier) === selectedFunding,
    );
  }, [baseFiltered, selectedFunding]);

  const viewOptions: Array<{ key: ViewMode; label: string; icon: ReactNode }> = [
    { key: "cards", label: "卡片", icon: <LayoutGrid size={13} /> },
    { key: "platform", label: "平台", icon: <Building2 size={13} /> },
    { key: "funding", label: "资助", icon: <Wallet size={13} /> },
    { key: "map", label: "地图", icon: <MapIcon size={13} /> },
  ];

  const regionText = REGION_BADGE_TEXT[profile?.region_mode || "global"] || REGION_BADGE_TEXT.global;
  const [exporting, setExporting] = useState(false);
  const exportCalendar = async (id?: number) => {
    setExporting(true);
    try {
      const query = id === undefined ? "scope=tracked" : "opportunity_id=" + id;
      const res = await fetch("/api/v1/calendar.ics?" + query);
      if (!res.ok) throw new Error();
      const count = Number(res.headers.get("X-Exported-Events"));
      if (!count) {
        onToast(id === undefined ? "没有可导出的项目。请收藏有明确截止日期的非示例项目。" : "示例或没有有效截止日期的项目无法导出。");
        return;
      }
      const scope = id === undefined ? "收藏和准备中的项目" : "当前项目";
      if (!window.confirm(scope + "共 " + count + " 项截止提醒。已跳过示例、已过期或日期不明的项目，不含备注。下载日历？")) return;
      const link = document.createElement("a");
      link.href = URL.createObjectURL(await res.blob());
      link.download = "opportunity-radar.ics";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    } catch {
      onToast("日历下载失败，请稍后再试。");
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="apple-stack">
      <div className="board-intro"><ProfileRibbon profile={profile} onToast={onToast} />
      <AdvisorBento
        advisor={advisor}
        hasApiKey={hasApiKey}
        onSelectOpportunity={(id) => setSelectedId(id)}
        onOpenSettings={onOpenSettings}
        onToast={onToast}
      />
      </div>
      <section className="editorial-masthead fade-in">
        <div className="masthead-meta">
          <button
            type="button"
            className="issue-badge clickable-badge"
            onClick={() => onOpenSettings?.("profile")}
            title="点击切换地区范围与个人偏好"
          >
            <Globe size={13} /> {regionText}
          </button>
          <span className="muted" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            机会 <strong>{visiblePool.length}</strong> 条
            <HelpTip title="看板范围" items={[{ text: "按所选地区与已启用来源汇总；导出日历仅包含收藏和准备中有明确截止日期的项目。" }]} />
          </span>
          <div className="board-actions">
            <button type="button" className="btn sm" onClick={() => onOpenClip?.("")}>
              <ClipboardPaste size={13} /> 添加机会
            </button>
            <button type="button" className="btn sm" disabled={exporting}
              onClick={() => void exportCalendar()} title="导出收藏和准备中尚未截止的项目">
              <CalendarPlus size={13} /> 导出日历
            </button>
            <details className="tool-menu" onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))e.currentTarget.open=false;}}>
              <summary className="btn sm">更多操作</summary><div onClick={e=>e.currentTarget.closest("details")?.removeAttribute("open")}>
            <button
              type="button"
              className="btn sm"
              disabled={heatEscalateMut.isPending}
              title="按平台数、更新、匹配、截止日和收藏记录估算，仅供筛选。会尝试读取最多四项原文。"
              onClick={() => heatEscalateMut.mutate()}
            >
              <Flame size={13} className={heatEscalateMut.isPending ? "spin" : ""} />
              {heatEscalateMut.isPending ? "更新热度中…" : "更新热度与原文"}
            </button>
            <button
              type="button"
              className="btn sm"
              style={{display: hasApiKey ? undefined : "none"}}
              disabled={deepBatchMut.isPending}
              title="获取前六项的原文并调用模型分析"
              onClick={() => deepBatchMut.mutate()}
            >
              <ScanSearch size={13} className={deepBatchMut.isPending ? "spin" : ""} />
              {deepBatchMut.isPending ? "获取原文中…" : "分析前 6 项"}
            </button>
            <button
              type="button"
              className={`btn sm ${hasApiKey && pendingEnrichment > 0 ? "primary" : ""}`}
              style={{display: hasApiKey ? undefined : "none"}}
              disabled={enrichMut.isPending}
              onClick={() => {
                if (!hasApiKey) {
                  onOpenSettings?.("llm");
                  return;
                }
                enrichMut.mutate();
              }}
            >
              <Sparkles size={13} className={enrichMut.isPending ? "spin" : ""} />
              {enrichMut.isPending
                ? "生成摘要中…"
                : !hasApiKey
                  ? "设置模型"
                  : pendingEnrichment > 0
                    ? `生成摘要 (${pendingEnrichment})`
                    : "摘要已更新"}
            </button>
            </div></details>
            <button
              type="button"
              className="btn sm"
              disabled={refreshMut.isPending || refreshFollow}
              onClick={() => refreshMut.mutate()}
            >
              <RefreshCw size={13} className={refreshMut.isPending || refreshFollow ? "spin" : ""} />
              {refreshMut.isPending ? "提交中…" : refreshFollow ? "同步中…" : "刷新来源"}
            </button>
          </div>
        </div>

        <h1 className="masthead-headline" style={{ fontSize: 22 }}>
          {domainName}
        </h1>
        {activeTask && (
          <div className="live-progress-card fade-in" role="status" aria-live="polite">
            <div className="row-between" style={{ gap: 8 }}>
              <span className="live-progress-title">
                <RefreshCw size={12} className="spin" /> {activeTask.kind}进行中 · {activeTask.label}
              </span>
              <span className="live-progress-pct">
                {activeTask.total > 0 ? `${activeTask.done}/${activeTask.total} (${activeTask.percent}%)` : "处理中…"}
              </span>
            </div>
            <div className="live-progress-track">
              <div
                className={`live-progress-fill ${activeTask.total === 0 ? "indeterminate" : ""}`}
                style={{ width: activeTask.total > 0 ? `${Math.max(6, activeTask.percent)}%` : "38%" }}
              />
            </div>
          </div>
        )}

        {/* Application Funnel + Dynamic Categories */}
        <div className="opp-filter-row">
          <button
            type="button"
            className={`subtab-btn ${cat === "all" && funnel === "all" && subfield === "all" ? "active" : ""}`}
            onClick={() => {
              setCat("all");
              setSubfield("all");
              setFunnel("all");
            }}
          >
            全部 ({countsByCat.all || 0})
          </button>
          {effectiveCategories.map((c) => (
            <button
              key={c.key}
              type="button"
              className={`subtab-btn ${cat === c.key ? "active" : ""}`}
              onClick={() => setCat(c.key)}
            >
              {c.label} ({countsByCat[c.key] || 0})
            </button>
          ))}
          <span className="filter-divider" />
          <button
            type="button"
            className={`subtab-btn funnel-btn ${funnel === "saved" ? "active" : ""}`}
            onClick={() => setFunnel(funnel === "saved" ? "all" : "saved")}
          >
            <Bookmark size={12} /> 收藏 ({funnelCounts.saved})
          </button>
          <button
            type="button"
            className={`subtab-btn funnel-btn ${funnel === "preparing" ? "active" : ""}`}
            onClick={() => setFunnel(funnel === "preparing" ? "all" : "preparing")}
          >
            准备中 ({funnelCounts.preparing})
          </button>
          <button
            type="button"
            className={`subtab-btn funnel-btn ${funnel === "applied" ? "active" : ""}`}
            onClick={() => setFunnel(funnel === "applied" ? "all" : "applied")}
          >
            已投递 ({funnelCounts.applied})
          </button>
        </div>

        <div className="opp-view-row">
          <span className="opp-view-label">版面</span>
          {viewOptions.map((option) => (
            <button
              key={option.key}
              type="button"
              className={`subtab-btn opp-view-btn ${viewMode === option.key ? "active" : ""}`}
              onClick={() => setViewMode(option.key)}
            >
              {option.icon} {option.label}
            </button>
          ))}

          <div className="opp-search-group">
            <div className="opp-quick-search">
              <Search size={13} />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && search.trim() && hasApiKey) {
                    e.preventDefault();
                    void runAiSemanticSearch(search);
                  }
                }}
                placeholder={hasApiKey ? "搜地区 / 方向 / 自然语言需求…" : "搜机构 / 地区 / 方向 / 全奖…"}
              />
              {search && (
                <button
                  type="button"
                  className="opp-search-clear"
                  aria-label="清空搜索"
                  onClick={() => {
                    setSearch("");
                    setAiSearch(null);
                  }}
                >
                  <X size={12} />
                </button>
              )}
            </div>
            {hasApiKey && search.trim().length >= 2 && (
              <button
                type="button"
                className="btn sm primary"
                disabled={aiSearching}
                onClick={() => void runAiSemanticSearch(search)}
                title="调用已配置的模型理解语义并精准筛选"
              >
                <Sparkles size={12} className={aiSearching ? "spin" : ""} />
                {aiSearching ? "思考中…" : "AI 搜"}
              </button>
            )}
            <Dictation
              voice={voice}
              mode="search"
              label="语音搜索机会"
              onText={(spoken) => {
                setSearch(spoken);
                if (hasApiKey && spoken.trim().length >= 2) {
                  void runAiSemanticSearch(spoken);
                }
              }}
              onToast={onToast}
            />
          </div>

        </div>
        {search.trim() && (aiSearching || activeAi || (!localSmart.exactMode && baseFiltered.length > 0) || (localSmart.parsed.cleaned && localSmart.parsed.cleaned !== search.trim())) && (
          <div className="board-ai-search-bar fade-in" role="status">
            <div style={{ display: "flex", alignItems: "center", gap: 7, minWidth: 0, flex: 1 }}>
              <Sparkles size={13} color="var(--accent-text)" className={aiSearching ? "spin" : ""} style={{ flexShrink: 0 }} />
              <span style={{ fontSize: 12.5 }}>
                {aiSearching
                  ? `AI 正在理解「${localSmart.parsed.cleaned || search.trim()}」并检索机会库…`
                  : activeAi
                    ? activeAi.summary
                    : !localSmart.exactMode
                      ? `未找到同时满足全部词项的项目，以下为部分匹配「${localSmart.parsed.clauses.map((c) => c.label).join(" · ")}」的结果`
                      : `已识别搜索意图：${localSmart.parsed.clauses.map((c) => c.label).join(" + ") || localSmart.parsed.cleaned}（匹配 ${baseFiltered.length} 条）`}
              </span>
            </div>
            <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", fontSize: 12 }}>
              {activeAi && (
                <button type="button" className="link-inline-btn" onClick={() => setUseLexicalOverride(true)}>
                  切回关键词匹配 ({localSmart.items.length})
                </button>
              )}
              {baseFiltered.length < 3 && onDiscoverGoal && (
                <button
                  type="button"
                  className="link-inline-btn"
                  onClick={() => onDiscoverGoal(activeAi?.suggest_discover_goal || localSmart.parsed.cleaned || search.trim())}
                >
                  <Compass size={12} style={{ verticalAlign: "-2px", marginRight: 3 }} />
                  去发现「{(activeAi?.suggest_discover_goal || localSmart.parsed.cleaned || search.trim()).slice(0, 18)}」新来源
                </button>
              )}
              {onAskAssistant && (
                <button
                  type="button"
                  className="link-inline-btn"
                  onClick={() => onAskAssistant(null, search.trim())}
                >
                  让 AI 助理深入解答
                </button>
              )}
            </div>
          </div>
        )}
        <details className="filter-fold">
          <summary>方向与高级筛选{(subfield !== "all" || highFitOnly || heatFilter !== "all" || hideRedFlags || topLimit || sortByDeadline) ? " · 已应用" : ""}</summary>
        {subfieldOptions.length > 1 && (
          <div className="subfield-row" role="group" aria-label="按研究方向细分筛选">

          <span className="opp-view-label">研究方向</span>
            <button
              type="button"
              className={`subtab-btn sf-btn ${subfield === "all" ? "active" : ""}`}
              onClick={() => setSubfield("all")}
            >
              全部方向
            </button>
            {subfieldOptions.map((sf) => (
              <button
                key={sf.key}
                type="button"
                className={`subtab-btn sf-btn ${subfield === sf.key ? "active" : ""}`}
                onClick={() => setSubfield(subfield === sf.key ? "all" : sf.key)}
                title={`arXiv 分类代号：${sf.key}`}
              >
                {sf.label} ({sf.count})
              </button>
            ))}
          </div>
        )}

        {/* View switcher + Search + Smart Quick Toggles */}
        <div className="opp-view-row" role="group" aria-label="机会版面与筛选">
          <div className="apple-segment" role="group" aria-label="偏好推荐档位">
            {([
              [5, "Top 5"],
              [10, "Top 10"],
              [30, "Top 30"],
              [0, "全部"],
            ] as const).map(([lim, lbl]) => (
              <button
                key={lim}
                type="button"
                className={`apple-seg-btn ${topLimit === lim ? "active" : ""}`}
                onClick={() => setTopLimit(lim)}
              >
                {lbl}
              </button>
            ))}
          </div>
            {hotCount > 0 && (
            <button
              type="button"
              className={`subtab-btn opp-view-btn ${heatFilter === "L3_hot" ? "active" : ""}`}
              onClick={() => setHeatFilter((v) => (v === "L3_hot" ? "all" : "L3_hot"))}
              title="综合平台数量、招募更新、个人偏好和截止时间估算，不代表实际申请人数"
            >
              <Flame size={12} /> 热度筛选 ({hotCount})
            </button>
          )}
          {highFitCount > 0 && (
            <button
              type="button"
              className={`subtab-btn opp-view-btn ${highFitOnly ? "active" : ""}`}
              onClick={() => setHighFitOnly((v) => !v)}
            >
              <Sparkles size={12} /> 高匹配 ({highFitCount})
            </button>
          )}
          <button
            type="button"
            className={`subtab-btn opp-view-btn ${hideRedFlags ? "active" : ""}`}
            onClick={() => setHideRedFlags((v) => !v)}
          >
            <AlertTriangle size={12} /> 隐藏有风险提示的项目
          </button>
          <button
            type="button"
            className={`subtab-btn opp-view-btn ${sortByDeadline ? "active" : ""}`}
            onClick={() => setSortByDeadline((v) => !v)}
          >
            <CalendarClock size={12} /> {sortByDeadline ? "按截止先后" : "按匹配度"}
          </button>

          <div className="opp-density-group" role="group" aria-label="卡片密度">
            <button
              type="button"
              className={`subtab-btn opp-view-btn ${density === "two" ? "active" : ""}`}
              onClick={() => setDensity("two")}
              title="一行两张：宽松卡片"
            >
              <Columns2 size={13} /> 双列
            </button>
            <button
              type="button"
              className={`subtab-btn opp-view-btn ${density === "four" ? "active" : ""}`}
              onClick={() => setDensity("four")}
              title="一行四张：紧凑卡片"
            >
              <Grid2X2 size={13} /> 四列
            </button>
          </div>
        </div>
        </details>
      </section>

      {viewMode === "cards" && (
        <>
          {loading ? (
            <div className="skeleton-grid" aria-label="加载中">
              {[0, 1, 2, 3].map((k) => (
                <div key={k} className="skeleton-card">
                  <div className="skeleton-line short" />
                  <div className="skeleton-line title" />
                  <div className="skeleton-line mid" />
                  <div className="skeleton-line" />
                </div>
              ))}
            </div>
          ) : baseFiltered.length === 0 ? (
            <div className="editorial-sheet muted" style={{ textAlign: "center" }}>
              <div>当前筛选下暂无机会，可清空搜索词或切回「全部」。</div>
              {visiblePool.length === 0 && (
                <div style={{ marginTop: 12, display: "flex", gap: 8, justifyContent: "center", flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className="btn primary sm"
                    disabled={demoSeedMut.isPending}
                    onClick={() => demoSeedMut.mutate()}
                  >
                    <Sparkles size={13} />
                    {demoSeedMut.isPending ? "加载演示中…" : "添加示例到本地库"}
                  </button>
                </div>
              )}
            </div>
          ) : (
            <CardGrid
              items={baseFiltered}
              onOpen={(art) => setSelectedId(art.id)}
              onQuickSave={handleQuickSave}
              density={density}
              categories={effectiveCategories}
              leadFirst={cat === "all" && funnel === "all" && !search && !highFitOnly}
            />
          )}

        </>
      )}

      {viewMode === "platform" && (
        <>
          <div className="opp-dimension-row">
            <button
              type="button"
              className={`subtab-btn ${selectedPlatform === "all" ? "active" : ""}`}
              onClick={() => setSelectedPlatform("all")}
            >
              全部平台 ({baseFiltered.length})
            </button>
            {platformGroups.map(([name, list]) => (
              <button
                key={name}
                type="button"
                className={`subtab-btn ${selectedPlatform === name ? "active" : ""}`}
                onClick={() => setSelectedPlatform(name)}
              >
                <Building2 size={12} /> {name} ({list.length})
              </button>
            ))}
          </div>
          {platformItems.length === 0 ? (
            <div className="editorial-sheet muted" style={{ textAlign: "center" }}>
              当前平台下暂无项目。
            </div>
          ) : (
            <div className="opp-group-stack">
              {platformGroups
                .filter(([name]) => selectedPlatform === "all" || name === selectedPlatform)
                .map(([name, list]) => (
                  <section key={name} className="opp-group-section">
                    <div className="opp-group-head">
                      <div className="opp-group-title">
                        <Building2 size={15} /> {name}
                      </div>
                      <span className="opp-group-count">{list.length} 个机会</span>
                    </div>
                    <CardGrid
                      items={list}
                      onOpen={(art) => setSelectedId(art.id)}
                      onQuickSave={handleQuickSave}
                      density={density}
                      categories={effectiveCategories}
                    />
                  </section>
                ))}
            </div>
          )}
        </>
      )}

      {viewMode === "funding" && (
        <>
          <div className="opp-dimension-row">
            <button
              type="button"
              className={`subtab-btn ${selectedFunding === "all" ? "active" : ""}`}
              onClick={() => setSelectedFunding("all")}
            >
              全部资助 ({baseFiltered.length})
            </button>
            {fundingGroups.map(([key, list]) => (
              <button
                key={key}
                type="button"
                className={`subtab-btn ${selectedFunding === key ? "active" : ""}`}
                onClick={() => setSelectedFunding(key)}
              >
                <Wallet size={12} /> {FUNDING_META[key].label} ({list.length})
              </button>
            ))}
          </div>
          {fundingItems.length === 0 ? (
            <div className="editorial-sheet muted" style={{ textAlign: "center" }}>
              当前资助类型下暂无项目。
            </div>
          ) : (
            <div className="opp-group-stack">
              {fundingGroups
                .filter(([key]) => selectedFunding === "all" || key === selectedFunding)
                .map(([key, list]) => (
                  <section key={key} className="opp-group-section">
                    <div className="opp-group-head">
                      <div className={`opp-group-title ${FUNDING_META[key].cls}`}>
                        <Wallet size={15} /> {FUNDING_META[key].label}
                      </div>
                      <span className="opp-group-count">{list.length} 个机会</span>
                    </div>
                    <CardGrid
                      items={list}
                      onOpen={(art) => setSelectedId(art.id)}
                      onQuickSave={handleQuickSave}
                      density={density}
                      categories={effectiveCategories}
                    />
                  </section>
                ))}
            </div>
          )}
        </>
      )}

      {viewMode === "map" && (
        <>
          <div className="opp-map-layout">
            <div className="opp-map-canvas-card">
              <div className="opp-map-head">
                <div>
                  <div className="opp-group-title">
                    <MapIcon size={15} /> 全球与国内机会地图
                  </div>
                  <p className="muted" style={{ fontSize: 12.5, margin: "4px 0 0" }}>
                    按国家 / 地区聚合当前结果（含中国大陆及港澳台），点击圆点或右侧列表筛选
                  </p>
                </div>
                <button
                  type="button"
                  className={`subtab-btn ${selectedRegion === "all" ? "active" : ""}`}
                  onClick={() => setSelectedRegion("all")}
                >
                  全部地区
                </button>
              </div>
              <div className="opp-map-stage">
                <svg
                  className="opp-map-svg"
                  viewBox={`0 0 ${MAP_W} ${MAP_H}`}
                  role="img"
                  aria-label="全球机会分布地图"
                >
                  <g className="map-grid">
                    {[0, 60, 120, 180, 240, 300, 360, 420, 480, 540, 600, 660, 720].map((x) => (
                      <line key={`vx-${x}`} x1={x} y1={0} x2={x} y2={MAP_H} />
                    ))}
                    {[40, 80, 120, 160, 200, 240, 280].map((y) => (
                      <line key={`hy-${y}`} x1={0} y1={y} x2={MAP_W} y2={y} />
                    ))}
                  </g>
                  <g className="map-land">
                    {WORLD_LANDS.map((poly, i) => (
                      <polygon
                        key={`land-${i}`}
                        points={poly
                          .map(([lon, lat]) => {
                            const { x, y } = project(lat, lon);
                            return `${x.toFixed(1)},${y.toFixed(1)}`;
                          })
                          .join(" ")}
                      />
                    ))}
                  </g>
                  <g className="map-pins">
                    {mapGroups.map(({ place, items: regionItems }) => {
                      if (place.lat === null || place.lon === null) return null;
                      const { x, y } = project(place.lat, place.lon);
                      const r = Math.min(15, 6 + Math.sqrt(regionItems.length) * 2.1);
                      const active = selectedRegion === place.key;
                      return (
                        <g
                          key={place.key}
                          className={`map-pin region-${regionGroup(place.key)} ${active ? "active" : ""}`}
                          onClick={() => setSelectedRegion(active ? "all" : place.key)}
                        >
                          <circle className="map-pin-halo" cx={x} cy={y} r={r + 4} />
                          <circle className="map-pin-dot" cx={x} cy={y} r={r} />
                          <text className="map-pin-count" x={x} y={y + 3.5} textAnchor="middle">
                            {regionItems.length}
                          </text>
                          <title>
                            {place.label}：{regionItems.length} 个机会
                          </title>
                        </g>
                      );
                    })}
                  </g>
                </svg>
              </div>
            </div>

            <div className="opp-map-list-card">
              <div className="opp-group-title" style={{ marginBottom: 10 }}>
                <MapPin size={15} /> 按地区排行
              </div>
              <div className="opp-region-list">
                {mapGroups.map(({ place, items: regionItems }) => (
                  <button
                    key={place.key}
                    type="button"
                    className={`opp-region-row ${selectedRegion === place.key ? "active" : ""}`}
                    onClick={() =>
                      setSelectedRegion(selectedRegion === place.key ? "all" : place.key)
                    }
                  >
                    <span>
                      <span className={`region-dot region-${regionGroup(place.key)}`} />
                      {place.label}
                    </span>
                    <strong>{regionItems.length}</strong>
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div style={{ marginTop: 16 }}>
            <CardGrid
              items={mapFiltered}
              onOpen={(art) => setSelectedId(art.id)}
              onQuickSave={handleQuickSave}
              density={density}
              categories={effectiveCategories}
            />
          </div>
        </>
      )}

      {/* Fixed Right Slide-Over Detail Drawer (never drifts to bottom!) */}
      {selected && (
        <div
          className="drawer-backdrop"
          onClick={() => setSelectedId(null)}
          role="dialog"
          aria-modal="true"
        >
          <aside className="drawer-panel detail-drawer" onClick={(e) => e.stopPropagation()}>
            {(() => {
              const opp = selected.opportunity;
              const catKey = opp?.category || selected.type || "phd";
              const cm = categoryMetaFor(catKey, effectiveCategories);
              const dl = formatDeadline(opp?.deadline);
              const funding = fundingKey(opp?.funding, opp?.funding_tier);
              const stages = opp?.stage_tags ?? [];
              const redFlags = opp?.red_flags ?? [];
              const alsoPlatforms = opp?.also_platforms ?? selected.also_platforms ?? [];
              const curStatus = statusOf(selected);

              return (
                <>
                  <div className="row-between" style={{ marginBottom: 12 }}>
                    <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                      <span className={cm.cls}>{opp?.category_label || cm.label}</span>
                      {(opp?.subfield_label || selected.subfield_label) && (
                        <span className="opp-tag subfield-pill">
                          {opp?.subfield || selected.subfield} · {opp?.subfield_label || selected.subfield_label}
                        </span>
                      )}
                      <span className="platform-pill">
                        <Building2 size={11} /> {platformOf(selected)}
                      </span>
                      {alsoPlatforms.map((p) => (
                        <span key={p} className="platform-pill">
                          + {p}
                        </span>
                      ))}
                      <span className={`opp-tag time-tag tone-${dl.tone}`}>
                        <CalendarClock size={11} /> {dl.text}
                      </span>
                      {opp?.detail_fetched && (
                        <span className="chip ok" title={`已抓取官网详情正文 ${opp.detail_chars ?? 0} 字`}>
                          已获取原文
                        </span>
                      )}
                    </div>
                    <button type="button" className="btn sm" onClick={() => setSelectedId(null)}>
                      <X size={14} /> 关闭
                    </button>
                  </div>

                  <h2 style={{ margin: "0 0 4px", fontSize: 20, lineHeight: 1.38 }}>
                    {opp?.zh_title || selected.zh_title || selected.title}
                  </h2>
                  <div className="muted" style={{ fontSize: 12.5, marginBottom: 14 }}>
                    原标题：{selected.title}
                  </div>

                  {!!selected.match_reasons?.length && (
                    <p style={{ fontSize: 13, margin: "0 0 8px" }}>
                      匹配依据　{selected.match_reasons.join(" · ")}
                    </p>
                  )}
                  <p className="muted" style={{ fontSize: 12, margin: "0 0 14px" }}>
                    {opp?.platform || selected.source} · {opp?.source_checked_at
                      ? "上次检查 " + new Date(opp.source_checked_at).toLocaleString("zh-CN")
                      : "暂无检查记录"}
                    {opp?.source_failed && " · 更新失败，信息可能已过时"}
                  </p>
                  {opp?.recent_change && (
                    <aside className="digest-lead-box" style={{ marginBottom: 14, overflowWrap: "anywhere" }}>
                      <strong>采集记录有变化 · {new Date(opp.recent_change.at).toLocaleDateString("zh-CN")}</strong>
                      {opp.recent_change.lines.map(line => <div key={line}>{line}</div>)}
                      <small>请到发布网站核实。</small>
                    </aside>
                  )}

                  {/* Application Status Funnel Switcher */}
                  <div className="funnel-drawer-bar">
                    <span className="muted" style={{ fontSize: 12 }}>
                      申请进度：
                    </span>
                    {(["new", "saved", "preparing", "applied"] as const).map((st) => (
                      <button
                        key={st}
                        type="button"
                        className={`subtab-btn ${curStatus === st ? "active" : ""}`}
                        disabled={statusMut.isPending}
                        onClick={() => statusMut.mutate({ id: selected.id, user_status: st })}
                      >
                        {STATUS_META[st].label}
                      </button>
                    ))}
                  </div>

                  {redFlags.length > 0 && (
                    <div className="drawer-redflag-box">
                      <div className="digest-sec-title" style={{ color: "var(--danger)", marginBottom: 6 }}>
                        <AlertTriangle size={13} /> 需要核实
                      </div>
                      <div className="redflag-row" style={{ margin: 0 }}>
                        {redFlags.map((flag) => (
                          <span key={flag} className="redflag-pill">
                            {flag}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {stages.length > 0 && (
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 12, alignItems: "center" }}>
                      <span className="muted" style={{ fontSize: 12.5 }}>
                        适用阶段：
                      </span>
                      {stages.map((s) => (
                        <span key={s} className="chip">
                          {STAGE_LABELS[s] || s}
                        </span>
                      ))}
                    </div>
                  )}

                  <div className="opp-info-grid">
                    <div className="digest-section">
                      <div className="digest-sec-title">
                        <GraduationCap size={13} /> 主办 / 招聘机构
                      </div>
                      <p>{opp?.institution || selected.source}</p>
                    </div>
                    <div className="digest-section">
                      <div className="digest-sec-title">
                        <MapPin size={13} /> 国家与地区
                      </div>
                      <p>{opp?.location || "待确认"}</p>
                    </div>
                    <div className={`digest-section accent ${FUNDING_META[funding].cls}`}>
                      <div className="digest-sec-title">
                        <Coins size={13} /> 资助与薪资
                      </div>
                      <p>{opp?.funding || "详见官方页面"}</p>
                    </div>
                    <div className="digest-section">
                      <div className="digest-sec-title">申请条件</div>
                      <p>{opp?.eligibility || "以官方说明为准"}</p>
                    </div>
                  </div>

                  <div className="digest-lead-box" style={{ marginTop: 14 }}>
                    <div className="digest-label">
                      项目简介{opp?.fit_reason ? ` · ${opp.fit_reason}` : ""}
                    </div>
                    <div className="digest-lead-text">
                      {opp?.zh_oneliner || selected.zh_oneliner || selected.reason || "请查看官方页面"}
                    </div>
                  </div>

                  {opp?.evidence_quote && (
                    <div className="evidence-quote-box">
                      <div className="digest-sec-title" style={{ marginBottom: 4 }}>
                        <Quote size={12} /> 原文摘录
                      </div>
                      <p style={{ margin: 0, fontSize: 12.5, lineHeight: 1.6 }}>
                        “{opp.evidence_quote}”
                      </p>
                    </div>
                  )}

                  {(opp?.action_checklist?.length ?? 0) > 0 && (
                    <div className="review-item-card" style={{ marginBottom: 14 }}>
                      <div className="digest-sec-title" style={{ marginBottom: 8 }}>
                        申请准备清单
                      </div>
                      <div className="list" style={{ gap: 6 }}>
                        {opp!.action_checklist.map((step, i) => (
                          <div
                            key={i}
                            style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13.5 }}
                          >
                            <CheckCircle2 size={14} color="var(--accent)" />
                            <span>{step}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Personal Note / Application Memo */}
                  <div className="field-block" style={{ marginBottom: 14 }}>
                    <label className="field-label">申请备注</label>
                    <div style={{ display: "flex", gap: 8 }}>
                      <input
                        className="input"
                        value={memoDraft}
                        onChange={(e) => setMemoDraft(e.target.value)}
                        placeholder="例如：已发邮件问导师国际生签证，等回复…"
                      />
                      <button
                        type="button"
                        className="btn sm"
                        disabled={statusMut.isPending}
                        onClick={() => statusMut.mutate({ id: selected.id, user_note: memoDraft })}
                      >
                        保存备忘
                      </button>
                    </div>
                  </div>

                  {selected.summary && (
                    <details style={{ marginBottom: 16 }}>
                      <summary className="muted" style={{ cursor: "pointer", fontSize: 13 }}>
                        展开查看原始说明
                      </summary>
                      <div
                        className="probe-preview"
                        style={{
                          marginTop: 8,
                          fontSize: 13,
                          lineHeight: 1.7,
                          whiteSpace: "pre-wrap",
                        }}
                      >
                        {selected.summary}
                      </div>
                    </details>
                  )}

                  <div
                    style={{
                      display: "flex",
                      gap: 8,
                      flexWrap: "wrap",
                      paddingTop: 12,
                      borderTop: "1px solid var(--border)",
                    }}
                  >
                    <a
                      className="btn primary"
                      href={safeExternalHref(opp?.apply_url || selected.url)}
                      target="_blank"
                      rel="noreferrer"
                    >
                      前往官方申请页 <ExternalLink size={14} />
                    </a>
                    <button
                      type="button"
                      className="btn"
                      disabled={deepOneMut.isPending}
                      title="获取项目原文并调用模型分析"
                      onClick={() => deepOneMut.mutate(selected.id)}
                    >
                      <ScanSearch size={14} className={deepOneMut.isPending ? "spin" : ""} />
                      {deepOneMut.isPending ? "分析中…" : "分析原文"}
                    </button>
                    {onAskAssistant && (
                      <button
                        type="button"
                        className="btn"
                        onClick={() => {
                          const target = selected;
                          setSelectedId(null);
                          onAskAssistant(target);
                        }}
                      >
                        <MessageSquare size={14} /> 问助理
                      </button>
                    )}
                    {dl.isoDate && dl.tone !== "expired" && (
                      <button type="button" className="btn" disabled={exporting}
                        onClick={() => void exportCalendar(selected.id)}>
                        <CalendarPlus size={14} /> 加入日历
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn danger"
                      disabled={statusMut.isPending}
                      onClick={() => statusMut.mutate({ id: selected.id, user_status: "hidden" })}
                    >
                      <EyeOff size={14} /> 不合适，隐藏
                    </button>
                  </div>
                </>
              );
            })()}
          </aside>
        </div>
      )}
    </div>
  );
}
