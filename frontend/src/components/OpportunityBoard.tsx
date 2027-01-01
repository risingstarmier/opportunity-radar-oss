import { Detail } from "./Detail";
import { useTaste, personalize } from "./Taste";
import { BoardHeader } from "./BoardHeader";
import "./boards.css";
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
  ChevronDown,
  Columns2,
  Compass,
  ExternalLink,
  Flame,
  Globe,
  Grid2X2,
  LayoutGrid,
  Map as MapIcon,
  MapPin,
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
import { EmploymentBoard, belongsToJobs } from "./EmploymentBoard";
import { HelpTip } from "./HelpTip";
import { ProfileRibbon } from "./ProfileRibbon";
import { allowed } from "../lib/smartSearch";
import { useIndexedSearch } from "../lib/useIndexedSearch";
import {
  FUNDING_META,
  FUNDING_ORDER,
  MAP_H,
  MAP_W,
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
  onSources: (mode: "research" | "employment", slug?: string) => void;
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
  preparing: { label: "准备中", cls: "chip warn" },
  applied: { label: "已投递", cls: "chip ok" },
  hidden: { label: "已隐藏", cls: "chip" },
};

function academicOrder(a: BriefingArticle) {
  const category = a.opportunity?.category || a.type;
  if (category === "phd" || category === "master") return 0;
  if (/大学|学院|天文台|博士后|university|postdoc/i.test([a.opportunity?.institution, a.title, a.opportunity?.zh_title, a.zh_title].join(" "))) return 1;
  if (category === "summer_intern") return 2;
  if (category === "conference") return 3;
  return 4;
}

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
  const zhTitle = art.card?.headline || art.card?.title || opp?.zh_title || art.zh_title || art.title;
  const ust = statusOf(art);
  const isTracked = ust === "saved" || ust === "preparing" || ust === "applied";

  return (
    <article
      role="button" tabIndex={0}
      onKeyDown={(e) => {
        if (e.target === e.currentTarget && (e.key === "Enter" || e.key === " ")) {
          e.preventDefault();
          onOpen();
        }
      }}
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
            <span className={cm.cls}>{catKey === "job" ? "岗位" : opp?.category_label || cm.label}</span>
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
            title={ust === "saved" ? "取消收藏" : isTracked ? "查看申请进度" : "收藏"}
            aria-label={ust === "saved" ? "取消收藏" : isTracked ? "查看申请进度" : "收藏项目"}
          >
            <Bookmark size={13} fill={isTracked ? "currentColor" : "none"} />
          </button>
        </div>

        <h3 title={art.title} className={`bento-title ${isLead ? "lead" : ""}`}>{zhTitle}{art.card?.headline_kind==="关键词提炼" && art.title!==zhTitle && <span className="card-original-title" title={art.title}>原题 · {art.title}</span>}</h3>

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
              <span title={opp?.funding} className={`meta-funding ${FUNDING_META[funding].cls}`}>
                {FUNDING_META[funding].short}
              </span>
            </>
          )}
        </div>

        {redFlags.length > 0 && !compact && (
          <div className="redflag-row">
            {redFlags.slice(0, 1).map((flag) => (
              <span key={flag} title={redFlags.join(" · ")} className="redflag-pill">
                <AlertTriangle size={10} /> {flag}{redFlags.length>1 && ` · 另有 ${redFlags.length-1} 项`}
              </span>
            ))}
          </div>
        )}

        <p className={`bento-oneliner ${isLead ? "lead" : ""}`}>
          {art.card?.intro_kind === "本机机译" ? "机译 · " : art.card?.intro_kind === "原文摘要" ? "原文 · " : ""}{art.card?.intro ?? (opp?.zh_oneliner || art.zh_oneliner || art.reason) ?? ""}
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
  const size = compact ? 12 : 8;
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
  onSources,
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
  const [boardMode, setBoardMode] = useState<"research" | "employment">(() => {
    const modeParam = new URLSearchParams(window.location.search).get("mode");
    if (modeParam === "jobs" || modeParam === "employment") return "employment";
    if (modeParam === "research") return "research";
    return window.localStorage.getItem("or-board-mode") === "employment" ? "employment" : "research";
  });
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
  const [employmentDetail, setEmploymentDetail] = useState<number | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const taste=useTaste("research");
  const [aiSearch, setAiSearch] = useState<SmartSearchResponse | null>(null);
  const [aiSearching, setAiSearching] = useState(false);
  const [useLexicalOverride, setUseLexicalOverride] = useState(false);
  const searchSeq = useRef(0);

  useEffect(() => {
    if (boardMode !== "research" || !externalSearch) return;
    setSearch(externalSearch);
    setCat("all");
    setSubfield("all");
    setFunnel("all");
    onClearExternalSearch?.();
  }, [boardMode, externalSearch, onClearExternalSearch]);

  const selected = useMemo(
    () => (selectedId === null ? null : items.find((i) => i.id === selectedId) ?? null),
    [items, selectedId],
  );

  useEffect(() => {
    if (boardMode === "research" && externalSelectedId !== null && externalSelectedId !== undefined) {
      setSelectedId(externalSelectedId);
      onClearExternalSelected?.();
    }
  }, [boardMode, externalSelectedId, onClearExternalSelected]);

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
    if (cur === "preparing" || cur === "applied") {
      setSelectedId(art.id);
      return;
    }
    const next = cur === "new" ? "saved" : "new";
    statusMut.mutate({ id: art.id, user_status: next });
  };

  const effectiveCategories = useMemo(
    () =>
      categories && categories.length > 0
        ? categories
        : [
            { key: "phd", label: "博士" },
            { key: "master", label: "硕士" },
            { key: "summer_intern", label: "暑研 / 实习" },
            { key: "job", label: "科研岗位" },
            { key: "conference", label: "国际会议" },
          ],
    [categories],
  );

  const [showAdvice, setShowAdvice] = useState(false);
  const [includeJobs, setIncludeJobs] = useState(false);
  const visiblePool = useMemo(() => items.filter((it) => {
    if (it.opportunity?.fit_label === "irrelevant") return false;
    const category = it.opportunity?.category || it.type;
    if (!includeJobs && it.track) return it.track === "research";
    if (includeJobs || !["job", "summer_intern", "competition"].includes(category)) return true;
    const tags = it.tags || [];
    const title = it.opportunity?.zh_title || it.zh_title || it.title;
    return /研究|科研|暑研|博士后|天文|物理|实验室|学术|课题组|research|postdoc|fellowship|scientist|academic/i.test(title)
      || tags.some(tag => ["physics", "astronomy", "postdoc", "academic", "lab"].includes(tag.toLowerCase()))
      || (category === "summer_intern" && tags.includes("research"));
  }), [items, includeJobs]);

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

  const localSmart = useIndexedSearch(preSearchPool, search);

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
    if (localSmart.pending || !hasApiKey || q.length < 2) return;
    const shouldAutoAi =
      localSmart.parsed.isNaturalLanguage ||
      localSmart.parsed.clauses.length >= 2 ||
      localSmart.items.length <= 3;
    if (!shouldAutoAi) return;
    const timer = window.setTimeout(() => {
      void runAiSemanticSearch(q);
    }, 580);
    return () => window.clearTimeout(timer);
  }, [search, hasApiKey, localSmart.pending]);

  const activeAi = aiSearch && aiSearch.query === search.trim() && !useLexicalOverride ? aiSearch : null;

  const personal=useMemo(()=>{
    const ordered = !includeJobs && cat==="all" && !topLimit
      ? [...preSearchPool].sort((a,b)=>academicOrder(a)-academicOrder(b)) : preSearchPool;
    return personalize(ordered,"research",taste,visiblePool);
  },[preSearchPool,taste,visiblePool,includeJobs,cat,topLimit]);
  const baseFiltered = useMemo(() => {
    let list: BriefingArticle[];
    if (search.trim() && activeAi && activeAi.mode === "ai_semantic") {
      const byId = new Map(preSearchPool.filter(it => allowed(it, localSmart.parsed)).map((it) => [it.id, it]));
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
    if (!search.trim() && funnel!=="all" && !includeJobs && cat === "all" && !topLimit) {
      list = [...list].sort((a,b) => academicOrder(a) - academicOrder(b));
    }
    if(!search.trim() && funnel==="all") list=personal.items;
    return topLimit > 0 ? list.slice(0, topLimit) : list;
  }, [preSearchPool, localSmart.items, activeAi, search, sortByDeadline, topLimit, includeJobs, cat,personal,funnel]);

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

  const externalItem = items.find(a=>a.id===externalSelectedId);
  const academicTarget = externalItem && !belongsToJobs(externalItem);
  useEffect(()=>{
    if(boardMode === "employment" && academicTarget) changeBoardMode("research");
  },[boardMode,academicTarget]);
  const changeBoardMode = (mode: "research" | "employment") => {
    if (mode === boardMode) return;
    setBoardMode(mode);
    setEmploymentDetail(null);
    window.scrollTo(0, 0);
    window.localStorage.setItem("or-board-mode", mode);
    const url = new URL(window.location.href);
    url.searchParams.set("mode", mode === "employment" ? "jobs" : "research");
    window.history.replaceState({}, "", url);
    setSelectedId(null);
  };

  return <>
      <div hidden={boardMode !== "employment"}>
        <div className="apple-stack radar-workspace">
        <EmploymentBoard active={boardMode === "employment"}
          onChange={changeBoardMode}
          onSources={(slug) => onSources("employment", slug)}
          onExportCalendar={(id)=>void exportCalendar(id)}
          exporting={exporting}
          voice={voice}
          items={items}
          loading={loading}
          profile={profile}
          hasApiKey={hasApiKey}
          pendingEnrichment={pendingEnrichment}
          externalSelectedId={boardMode === "employment" && !academicTarget ? employmentDetail ?? externalSelectedId : null}
          onClearExternalSelected={() => {
            setEmploymentDetail(null);
            onClearExternalSelected?.();
          }}
          externalSearch={boardMode === "employment" ? externalSearch : null}
          onClearExternalSearch={onClearExternalSearch}
          onAskAssistant={onAskAssistant}
          onOpenSettings={onOpenSettings}
          onOpenClip={onOpenClip}
          onToast={onToast}
        />
        </div>
      </div>
    {boardMode === "research" && <div className="apple-stack radar-workspace">
      <BoardHeader mode="research" onChange={changeBoardMode} count={visiblePool.length}
        onSources={() => onSources("research")} onAdd={() => onOpenClip?.("")}
        busy={refreshMut.isPending || refreshFollow} onRefresh={() => refreshMut.mutate()}
        search={(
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
                aria-label="搜索科研机会" placeholder="搜索学校、研究方向或资助"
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

        )}
      />
      <section className="editorial-masthead research-controls">
        <div className="masthead-meta">
          <button
            type="button"
            className="issue-badge clickable-badge"
            onClick={() => onOpenSettings?.("profile")}
            title="设置地区偏好"
          >
            <Globe size={13} /> {regionText}
          </button>
          <span className="muted" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <button type="button" className="research-scope" aria-pressed={includeJobs}
              onClick={() => { setIncludeJobs(!includeJobs); setCat("all"); setSubfield("all"); }}>
              {includeJobs ? "含全部岗位" : "科研优先"} <ChevronDown size={13} />
            </button>
            <HelpTip title="看板范围" items={[{ text: "默认显示学位、会议和科研相关岗位。学位与高校项目优先展示。点「科研优先」可查看全部岗位。日历包含两版中已收藏或准备中的有效截止日。" }]} />
          </span>
          <div className="board-actions">
            <details className="tool-menu" onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))e.currentTarget.open=false;}}>
              <summary className="btn sm">更多操作</summary><div onClick={e=>e.currentTarget.closest("details")?.removeAttribute("open")}>
            <button type="button" className="btn sm" onClick={() => setShowAdvice(!showAdvice)} aria-expanded={showAdvice}>
              查看推荐分析
            </button>
            <button type="button" className="btn sm" disabled={exporting}
              onClick={() => void exportCalendar()} title="导出收藏和准备中尚未截止的项目">
              <CalendarPlus size={13} /> 导出日历
            </button>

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
          </div>
        </div>

        {showAdvice && (
        <div className="board-intro"><ProfileRibbon profile={profile} onToast={onToast} />
      <AdvisorBento
        advisor={advisor}
        hasApiKey={hasApiKey}
        onSelectOpportunity={(id) => setSelectedId(id)}
        onOpenSettings={onOpenSettings}
        onToast={onToast}
      />
      </div>
        )}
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
        <div className="opp-filter-row" aria-label="机会类别和进度">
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
          {effectiveCategories.filter(c => countsByCat[c.key] || cat === c.key).map((c) => (
            <button
              key={c.key}
              type="button"
              className={`subtab-btn ${cat === c.key ? "active" : ""}`}
              onClick={() => setCat(c.key)}
            >
              {c.key === "phd" ? "博士" : c.key === "master" ? "硕士" : c.key === "job" && includeJobs ? "岗位" : c.label} ({countsByCat[c.key] || 0})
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
                    : localSmart.related ? "包含按标题语义推荐的相近机会，请核对原文。" : !localSmart.exactMode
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
              <div role="status">{localSmart.pending ? "正在检索…" : "当前筛选下暂无机会，可清空搜索词或切回「全部」。"}</div>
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

      {selected && <Detail key={selected.id} item={selected} mode="research"
        list={viewMode==="map"?mapFiltered:viewMode==="platform"?platformItems:viewMode==="funding"?fundingItems:baseFiltered}
        label={selected.opportunity?.category_label || selected.label || "科研机会"}
        reasons={personal.reasons.get(selected.id) || []} select={setSelectedId}
        update={data=>statusMut.mutateAsync(data)}
        sources={()=>{setSelectedId(null);onSources("research",selected.source)}}
        ask={onAskAssistant?()=>{setSelectedId(null);onAskAssistant(selected)}:undefined}
        analyze={()=>deepOneMut.mutate(selected.id)} busy={deepOneMut.isPending}
        calendar={()=>void exportCalendar(selected.id)}
        cross={belongsToJobs(selected)?()=>{changeBoardMode("employment");setEmploymentDetail(selected.id)}:undefined}/>}
    </div>}
  </>;
}
