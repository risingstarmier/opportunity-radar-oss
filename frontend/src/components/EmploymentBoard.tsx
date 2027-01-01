import { stageKind } from "../lib/searchPolicy";
import { useIndexedSearch } from "../lib/useIndexedSearch";
import { workKind } from "../lib/searchPolicy";
import { Detail } from "./Detail";
import { useTaste, personalize } from "./Taste";
import { useDiscovery } from "./Discovery";
import { BoardHeader, type BoardMode } from "./BoardHeader";
import { Dictation } from "./Dictation";
import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Bookmark,
  Briefcase,
  CalendarClock,
  ExternalLink,
  GraduationCap,
  Laptop,
  MapPin,
  Puzzle,
  SlidersHorizontal,
  CalendarPlus,
  ChevronRight,
  Rocket,
  Search,
  Sparkles,
  Wallet,
  X,
} from "lucide-react";
import { api } from "../api";
import type {
  BriefingArticle,
  EmploymentInfo,
  EmploymentKind,
  RadarProfile,
  UserOpportunityStatus,
} from "../types";

import { formatDeadline, platformOf, safeExternalHref } from "../lib/opportunity";

interface Props {
  onChange: (mode: BoardMode) => void;
  active: boolean;
  onSources: (slug?: string) => void;
  onExportCalendar: (id?:number) => void;
  exporting: boolean;
  voice?: import("../types").VoiceSettingsPublic;
  items: BriefingArticle[];
  loading?: boolean;
  profile?: RadarProfile;
  hasApiKey?: boolean;
  pendingEnrichment?: number;
  externalSelectedId?: number | null;
  onClearExternalSelected?: () => void;
  externalSearch?: string | null;
  onClearExternalSearch?: () => void;
  onAskAssistant?: (opp: BriefingArticle | null, initialQuestion?: string) => void;
  onOpenSettings?: (tab: "llm" | "voice" | "notify" | "mobile" | "integrations" | "health" | "profile") => void;
  onOpenClip?: (initialUrl?: string) => void;
  onToast: (msg: string) => void;
}

type RegionFilter = "all" | "china" | "overseas";
type SortKey = "match" | "deadline" | "new";
type WorkFilter = "all" | "remote" | "hybrid" | "onsite";
const KIND_META: Record<EmploymentKind, { label: string; cls: string; icon: typeof Briefcase }> = {
  internship: { label: "实习机会", cls: "chip accent", icon: GraduationCap },
  recruitment: { label: "招聘机会", cls: "chip ok", icon: Briefcase },
  project: { label: "项目机会", cls: "chip", icon: Puzzle },
  venture: { label: "创业机会", cls: "chip warn", icon: Rocket },
  other: { label: "其他机会", cls: "chip", icon: Sparkles },
};

const KIND_ORDER: EmploymentKind[] = ["internship", "recruitment", "project", "venture", "other"];

const STATUS_META: Record<UserOpportunityStatus, { label: string; cls: string }> = {
  new: { label: "未标记", cls: "chip" },
  saved: { label: "已收藏", cls: "chip accent" },
  preparing: { label: "准备中", cls: "chip warn" },
  applied: { label: "已投递", cls: "chip ok" },
  hidden: { label: "已隐藏", cls: "chip" },
};

const REGION_LABEL: Record<string, string> = {
  global: "全球",
  overseas_only: "仅海外",
  china_only: "仅国内",
};

function statusOf(art: BriefingArticle): UserOpportunityStatus {
  return (art.opportunity?.user_status || art.user_status || "new") as UserOpportunityStatus;
}

function kindOf(art: BriefingArticle): EmploymentKind {
  const raw = art.opportunity?.employment?.kind;

  const cat = art.opportunity?.category || art.type || "";
  const text = `${art.opportunity?.zh_title || art.zh_title || ""} ${art.title || ""}`;
  if (art.track === "employment") {
    return stageKind(text,cat,raw) === "实习" ? "internship" : "recruitment";
  }
  if (raw === "internship" && stageKind(text, cat, raw) !== "实习") return "recruitment";
  if (raw && Object.hasOwn(KIND_META, raw) && raw !== "other") return raw as EmploymentKind;
  if (/创业|创始人|孵化器|加速器|创业营|founder|startup school/i.test(text)) return "venture";
  if (/黑客松|hackathon|开源之夏|gsoc|编程竞赛|算法竞赛/i.test(text)) return "project";
  if (cat === "summer_intern" || /实习|\bintern(ship)?\b/i.test(text)) return "internship";
  if (cat === "job") return "recruitment";
  return "other";
}

export function belongsToJobs(art: BriefingArticle) {
  if (art.track) return art.track === "employment";
  const category = art.opportunity?.category || art.type;
  if (["phd", "master", "conference"].includes(category)) return false;
  return kindOf(art) !== "other" || category === "job";
}

function hasPay(value?: string) {
  if (!value || /待确认|未说明|未披露|未公开|未列|未写|未给|未提|未明确|面议|不详|详见官网/i.test(value)) return false;
  return /\d/.test(value) && /薪|工资|津贴|补贴|[¥￥$€£]|元|rmb|usd|cny|salary|stipend|pay|k\b|万/i.test(value);
}

function workType(item: BriefingArticle): WorkFilter {
  const kind = workKind(item);
  if (kind === "混合办公") return "hybrid";
  if (kind === "远程") return "remote";
  if (kind === "现场") return "onsite";
  return "all";
}

function employmentOf(art: BriefingArticle): EmploymentInfo {
  return { ...(art.opportunity?.employment || {}), kind: kindOf(art) };
}

function isChinaItem(art: BriefingArticle): boolean {
  const flag = art.opportunity?.is_china;
  if (typeof flag === "boolean") return flag;
  return /中国|北京|上海|深圳|杭州|广州|成都|武汉|南京|合肥|西安|香港|澳门|台湾/.test(
    art.opportunity?.location || "",
  );
}

function EmploymentCard({
  art,
  idx,
  onQuickSave,
  onOpen,
  statusBusy,
}: {
  art: BriefingArticle;
  idx: number;
  onQuickSave: (art: BriefingArticle) => void;
  onOpen: () => void;
  statusBusy?: boolean;
}) {
  const opp = art.opportunity;
  const emp = employmentOf(art);
  const kind = emp.kind as EmploymentKind;
  const km = KIND_META[kind] || KIND_META.other;
  const KindIcon = km.icon;
  const dl = formatDeadline(opp?.deadline);
  const ust = statusOf(art);
  const isTracked = ust === "saved" || ust === "preparing" || ust === "applied";
  const redFlags = opp?.red_flags ?? [];
  const zhTitle = art.card?.headline || art.card?.title || opp?.zh_title || art.zh_title || art.title;
  const href = safeExternalHref(opp?.apply_url || art.url);
  const salary = emp.salary?.trim();
  const mode = emp.work_mode?.trim();

  return (
    <article className="emp-card" style={{ animationDelay: `${Math.min(idx, 5) * 22}ms` }}>
      <div className="emp-card-head">
        <span className={`job-kind ${kind}`}><KindIcon size={15} />{km.label}</span>
        {ust !== "new" && <span className="job-progress">{STATUS_META[ust].label}</span>}
        {opp?.fit_label === "high" && <span className="job-fit">高匹配</span>}
        <button type="button" className={`card-star-btn ${isTracked ? "active" : ""}`}
          disabled={statusBusy} onClick={() => onQuickSave(art)}
          title={ust === "saved" ? "取消收藏" : isTracked ? "查看申请进度" : "收藏"}
          aria-label={ust === "saved" ? "取消收藏" : isTracked ? "查看申请进度" : "收藏机会"}>
          <Bookmark size={18} fill={isTracked ? "currentColor" : "none"} />
        </button>
      </div>
      <h3 className="emp-card-title">
        <button type="button" title={art.title} className="job-open" onClick={onOpen}>{zhTitle}{art.card?.headline_kind==="关键词提炼" && art.title!==zhTitle && <span className="card-original-title" title={art.title}>原题 · {art.title}</span>}</button>
      </h3>
      <div className="emp-card-meta">
        {!zhTitle.startsWith(opp?.institution || art.source) && <span>{opp?.institution || art.source}</span>}
        {opp?.location && <span><MapPin size={13} />{opp.location}</span>}
        {mode && <span><Laptop size={13} />{mode}</span>}
      </div>
      <div className="job-facts">
        {hasPay(salary) ? <span className="job-pay" title={salary}><Wallet size={16}/><span>{salary}</span></span>
          : <span className="job-no-pay">{salary ? "金额未明确" : "薪资待核实"}</span>}
        <span className={`job-date tone-${dl.tone}`} title={dl.text}>
          <CalendarClock size={14} />{dl.tagText}
        </span>
      </div>
      {(art.card?.intro ?? (opp?.zh_oneliner || art.zh_oneliner || art.reason)) && (
        <p className="emp-oneliner">{art.card?.intro_kind === "本机机译" ? "机译 · " : art.card?.intro_kind === "原文摘要" ? "原文 · " : ""}{art.card?.intro ?? (opp?.zh_oneliner || art.zh_oneliner || art.reason)}</p>
      )}
      <div className="emp-card-footer">
        <span className="read-cue">{platformOf(art)}</span>
        {opp?.source_failed && <span className="job-warning">同步失败</span>}
        {redFlags.length > 0 && <span className="job-warning" title={redFlags.join("、")}><AlertTriangle size={13} />需核实</span>}
        {href !== "#" && <a href={href} target="_blank" rel="noopener noreferrer">官网 <ExternalLink size={13}/></a>}
        <ChevronRight size={15} aria-hidden="true" />
      </div>
    </article>
  );
}

export function EmploymentBoard({
  active, onChange, onSources, onExportCalendar, exporting, voice,
  items,
  loading = false,
  profile,
  hasApiKey = false,
  pendingEnrichment = 0,
  externalSelectedId = null,
  onClearExternalSelected,
  externalSearch = null,
  onClearExternalSearch,
  onAskAssistant,
  onOpenSettings,
  onOpenClip,
  onToast,
}: Props) {
  const qc = useQueryClient();
  const [kindFilter, setKindFilter] = useState<"all" | EmploymentKind>("all");
  const [regionFilter, setRegionFilter] = useState<RegionFilter>("all");
  const [highFitOnly, setHighFitOnly] = useState(false);
  const [salaryOnly, setSalaryOnly] = useState(false);
  const [funnelFilter, setFunnelFilter] = useState<"all" | "saved" | "preparing" | "applied">("all");
  const [work, setWork] = useState<WorkFilter>("all");
  const [platform, setPlatform] = useState("all");
  const [showFilters, setShowFilters] = useState(false);
  const [search, setSearch] = useState("");
  const [cards,setCards]=useState(()=>localStorage.getItem("or-job-layout")==="cards");
  const [sortBy, setSortBy] = useState<SortKey>("match");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const taste=useTaste("employment");
  const [refreshFollow, setRefreshFollow] = useState(false);
  const refreshStartRef = useRef(0);

  useEffect(() => {
    if (!externalSearch) return;
    setSearch(externalSearch);
    setKindFilter("all");
    setRegionFilter("all");
    setPlatform("all");
    setWork("all");
    setFunnelFilter("all");
    setSalaryOnly(false);
    setHighFitOnly(false);
    onClearExternalSearch?.();
  }, [externalSearch, onClearExternalSearch]);

  useEffect(() => {
    if (externalSelectedId !== null && externalSelectedId !== undefined) {
      setSelectedId(externalSelectedId);
      onClearExternalSelected?.();
    }
  }, [externalSelectedId, onClearExternalSelected]);

  const selected = useMemo(
    () => (selectedId === null ? null : items.find((it) => it.id === selectedId) ?? null),
    [items, selectedId],
  );

  const statusMut = useMutation({
    mutationFn: ({ id, user_status, user_note }: { id: number; user_status?: string; user_note?: string }) =>
      api.updateOpportunityStatus(id, { user_status, user_note }),
    onSuccess: (res, vars) => {
      if (vars.user_status === "hidden") {
        setSelectedId(null);
        onToast("已隐藏，不再展示");
      } else if (vars.user_status) {
        onToast(
          `状态已更新为「${STATUS_META[res.user_status as UserOpportunityStatus]?.label || res.user_status}」`,
        );
      } else {
        onToast("个人备忘已保存");
      }
      void qc.invalidateQueries({ queryKey: ["briefing"] });
    },
    onError: (err: Error) => onToast(`操作失败: ${err.message}`),
  });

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
      onToast(`同步完成：拉取 ${res.fetched ?? 0}，新增 ${res.inserted ?? 0}，更新 ${res.updated ?? 0}`);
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
    onError: (err: Error) => onToast(`提炼失败: ${err.message}`),
  });

  const progressQ = useQuery({
    queryKey: ["jobs-tasks-progress"],
    queryFn: api.tasksProgress,
    enabled: refreshFollow || enrichMut.isPending,
    refetchInterval: refreshFollow || enrichMut.isPending ? 800 : false,
  });

  useEffect(() => {
    if (!refreshFollow) return;
    const p = progressQ.data;
    if (!p || progressQ.dataUpdatedAt < refreshStartRef.current) return;
    const active = Boolean(p.refresh?.running || p.sync?.running || p.enrich?.running);
    if (active) return;
    setRefreshFollow(false);
    void qc.invalidateQueries({ queryKey: ["briefing"] });
    void qc.invalidateQueries({ queryKey: ["sources"] });
    void qc.invalidateQueries({ queryKey: ["tasks-progress"] });
    if (p.refresh?.label) onToast(p.refresh.label);
  }, [refreshFollow, progressQ.data, progressQ.dataUpdatedAt, qc, onToast]);

  const pool = useMemo(
    () => items.filter((it) => it.opportunity?.fit_label !== "irrelevant" && belongsToJobs(it)),
    [items],
  );

  const kindCounts = useMemo(() => {
    const counts: Record<string, number> = { all: pool.length };
    for (const it of pool) {
      const k = kindOf(it);
      counts[k] = (counts[k] || 0) + 1;
    }
    return counts;
  }, [pool]);

  const kindPool = useMemo(
    () => (kindFilter === "all" ? pool : pool.filter((it) => kindOf(it) === kindFilter)),
    [pool, kindFilter],
  );

  const regionCounts = useMemo(() => {
    const counts = { all: kindPool.length, china: 0, overseas: 0 };
    for (const it of kindPool) {
      if (isChinaItem(it)) counts.china += 1;
      else counts.overseas += 1;
    }
    return counts;
  }, [kindPool]);

  const platforms = useMemo(() => Array.from(new Set(pool.map(platformOf))).sort((a,b) => a.localeCompare(b, "zh")), [pool]);
  useEffect(() => {
    if (platform !== "all" && !platforms.includes(platform)) setPlatform("all");
    if (kindFilter !== "all" && !kindCounts[kindFilter]) setKindFilter("all");
  }, [platform, platforms, kindFilter, kindCounts]);
  const searchPool = useMemo(() => {
    return kindPool.filter((it) => {
      if (regionFilter === "china" && !isChinaItem(it)) return false;
      if (regionFilter === "overseas" && isChinaItem(it)) return false;
      if (highFitOnly && it.opportunity?.fit_label !== "high") return false;
      if (funnelFilter !== "all" && statusOf(it) !== funnelFilter) return false;
      const emp = employmentOf(it);
      if (salaryOnly && !hasPay(emp.salary)) return false;
      if (work !== "all" && workType(it) !== work) return false;
      if (platform !== "all" && platformOf(it) !== platform) return false;
      return true;
    });
  }, [kindPool, regionFilter, highFitOnly, salaryOnly, funnelFilter, work, platform]);
  const matches = useIndexedSearch(searchPool, search, item => KIND_META[kindOf(item)].label);

  const filtered = useMemo(() => {
    const list = matches.items;
    if (sortBy === "match") return list;
    if (sortBy === "new") {
      return [...list].sort((a, b) => {
        const ta = a.published_at ? Date.parse(a.published_at) : 0;
        const tb = b.published_at ? Date.parse(b.published_at) : 0;
        return tb - ta;
      });
    }
    return [...list].sort((a, b) => {
      const date = (art: BriefingArticle) => {
        const deadline = formatDeadline(art.opportunity?.deadline);
        return deadline.tone === "expired" ? "9999-12-31" : deadline.isoDate || "9999-01-01";
      };
      const da = date(a);
      const db = date(b);
      return da.localeCompare(db);
    });
  }, [matches, sortBy]);

  const funnelCounts = useMemo(() => {
    const c = { saved: 0, preparing: 0, applied: 0 };
    for (const it of kindPool) {
      const st = statusOf(it);
      if (st === "saved") c.saved += 1;
      else if (st === "preparing") c.preparing += 1;
      else if (st === "applied") c.applied += 1;
    }
    return c;
  }, [kindPool]);

  const handleQuickSave = (art: BriefingArticle) => {
    const cur = statusOf(art);
    if (cur === "preparing" || cur === "applied") {
      setSelectedId(art.id);
      return;
    }
    statusMut.mutate({ id: art.id, user_status: cur === "new" ? "saved" : "new" });
  };

  const scanning = refreshMut.isPending || refreshFollow;
  const extraFilters = Number(highFitOnly) + Number(salaryOnly) + Number(work !== "all") + Number(platform !== "all");
  const hasFilters = Boolean(extraFilters || kindFilter !== "all" || regionFilter !== "all" || funnelFilter !== "all" || search);
  const clearFilters = () => {
    setKindFilter("all");
    setRegionFilter("all");
    setFunnelFilter("all");
    setHighFitOnly(false);
    setSalaryOnly(false);
    setSearch("");
    setWork("all");
    setPlatform("all");
  };

  const recommend=sortBy==="match" && !search.trim() && funnelFilter==="all";
  const personal=useMemo(()=>personalize(filtered,"employment",taste,pool),[filtered,taste,pool]);
  const feed = useDiscovery(recommend?personal.items:filtered,8,recommend,active && !selected);
  if (!active) return null;
  return (
    <div className="employment-board">
      <BoardHeader mode="employment" onChange={onChange} count={pool.length}
        onSources={() => onSources()} onAdd={() => onOpenClip?.("")}
        busy={scanning} onRefresh={() => refreshMut.mutate()} search={
          <div className="opp-search-group">
            <div className="opp-quick-search">
              <Search size={17}/>
              <input type="search" aria-label="搜索就业机会" placeholder="搜岗位、公司、城市或薪资"
                value={search} onChange={e => setSearch(e.target.value)} />
              {search && <button className="opp-search-clear" aria-label="清空搜索" onClick={() => setSearch("")}><X size={16}/></button>}
            </div>
            <Dictation voice={voice} mode="search" label="语音搜索就业机会" onText={setSearch} onToast={onToast} />
          </div>
        }
      />
      <section className="job-controls">
        <div className="job-tabs" role="group" aria-label="机会类型">
          {(["all", ...KIND_ORDER] as const).filter(k => k === "all" || kindCounts[k]).map(k =>
            <button key={k} type="button" aria-pressed={kindFilter === k}
              onClick={() => setKindFilter(k)}>
              {k === "all" ? "全部" : KIND_META[k].label.replace("机会", "")}
              <span>{kindCounts[k] || 0}</span>
            </button>
          )}
        </div>
        <div className="job-toolbar">
          <div className="job-areas" role="group" aria-label="地区筛选">
            {([["all","全部地区"],["china","国内"],["overseas","海外"]] as const).map(([k,label]) =>
              <button key={k} type="button" aria-pressed={regionFilter === k} onClick={() => setRegionFilter(k)}
                title={`${regionCounts[k]} 条`}>{label}</button>
            )}
          </div>
          <select className="job-select" aria-label="申请进度" value={funnelFilter}
            onChange={e => setFunnelFilter(e.target.value as typeof funnelFilter)}>
            <option value="all">全部进度</option>
            {(["saved","preparing","applied"] as const).map(k =>
              <option key={k} value={k}>{STATUS_META[k].label} ({funnelCounts[k]})</option>
            )}
          </select>
          <button className="job-filter" aria-expanded={showFilters} onClick={() => setShowFilters(!showFilters)}>
            <SlidersHorizontal size={15} />筛选{extraFilters > 0 && ` · ${extraFilters}`}
          </button>
          <select className="job-select job-sort" aria-label="排序方式" value={sortBy}
            onChange={e => setSortBy(e.target.value as SortKey)}>
            <option value="match">推荐排序</option>
            <option value="deadline">截止临近</option>
            <option value="new">最近发布</option>
          </select>
          <details className="tool-menu job-menu" onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open=false; }}>
            <summary>更多</summary>
            <div onClick={e => e.currentTarget.closest("details")?.removeAttribute("open")}>
              <button className="btn sm" onClick={()=>onExportCalendar()} disabled={exporting}><CalendarPlus size={14}/>导出日历</button>
              <button className="btn sm" onClick={() => onOpenSettings?.("profile")}><MapPin size={14}/>地区偏好 · {REGION_LABEL[profile?.region_mode || "global"]}</button>
              {hasApiKey && <button className="btn sm" disabled={enrichMut.isPending} onClick={() => enrichMut.mutate()}>
                <Sparkles size={14}/>{enrichMut.isPending ? "提炼中…" : pendingEnrichment ? `提炼就业信息 (${pendingEnrichment})` : "重新提炼就业信息"}
              </button>}
            </div>
          </details>
        </div>
        {showFilters && <div className="job-extra">
          <label className="emp-toggle"><input type="checkbox" checked={highFitOnly} onChange={e => setHighFitOnly(e.target.checked)}/>只看高匹配</label>
          <label className="emp-toggle"><input type="checkbox" checked={salaryOnly} onChange={e => setSalaryOnly(e.target.checked)}/>只看明确薪资</label>
          <select className="job-select" aria-label="工作方式" value={work} onChange={e => setWork(e.target.value as WorkFilter)}>
            <option value="all">工作方式</option><option value="remote">远程</option><option value="hybrid">混合办公</option><option value="onsite">现场</option>
          </select>
          <select className="job-select" aria-label="来源平台" value={platform} onChange={e => setPlatform(e.target.value)}>
            <option value="all">所有平台</option>{platforms.map(v => <option key={v} value={v}>{v}</option>)}
          </select>
        </div>}
        {hasFilters && <div className="job-results" role="status">
          <span>{matches.related ? "含语义相近结果 · " : ""}{matches.pending ? "正在检索…" : (matches.exactMode ? "找到 " : "部分匹配 ") + filtered.length + " 条"}{work !== "all" && ` · ${{remote:"远程",hybrid:"混合办公",onsite:"现场"}[work]}`}{platform !== "all" && ` · ${platform}`}</span>
          <button onClick={clearFilters}>清除筛选</button>
        </div>}
      </section>

      {loading && <div className="editorial-sheet muted" style={{ textAlign: "center" }}>正在加载就业机会…</div>}

      {!loading && pool.length === 0 && (
        <div className="editorial-sheet muted" style={{ textAlign: "center" }}>
          还没有就业机会。<button className="btn sm" onClick={() => onSources()}>选择招聘来源</button>
        </div>
      )}

      {!loading && pool.length > 0 && filtered.length === 0 && (
        <div className="editorial-sheet muted" style={{ textAlign: "center" }}>
          {matches.pending ? "正在检索…" : "没有匹配的岗位。试试其他关键词或清除筛选。"}
        </div>
      )}

      {filtered.length > 0 && (
        <>
        <div className="job-display">
          <button type="button" className="layout-button" aria-label={cards?"切换为列表":"切换为卡片"} onClick={()=>{
            localStorage.setItem("or-job-layout",cards?"list":"cards");setCards(!cards);
          }}>{cards?"列表":"卡片"}</button>
          {feed.controls()}
        </div>
        <div className={cards?"emp-grid":"emp-grid job-list"}>
          {feed.rows.map((art, idx) => (
            <EmploymentCard
              key={art.id}
              art={art}
              idx={idx}
              onQuickSave={handleQuickSave}
              onOpen={() => setSelectedId(art.id)}
              statusBusy={statusMut.isPending}
            />
          ))}
        </div>{feed.controls(true)}</>
      )}

      {selected && <Detail key={selected.id} item={selected} mode="employment" list={feed.sorted}
        label={KIND_META[kindOf(selected)].label} select={setSelectedId}
        reasons={personal.reasons.get(selected.id) || []}
        update={data=>statusMut.mutateAsync(data)}
        calendar={()=>onExportCalendar(selected.id)}
        sources={()=>{setSelectedId(null);onSources(selected.source)}}
        ask={onAskAssistant?()=>{setSelectedId(null);onAskAssistant(selected)}:undefined}/>}
    </div>
  );
}
