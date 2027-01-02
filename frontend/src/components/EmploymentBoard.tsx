import { useModelSearch } from "../lib/useModelSearch";
import { ResultCard } from "./ResultCard";
import { stageKind } from "../lib/searchPolicy";
import { useIndexedSearch } from "../lib/useIndexedSearch";
import { workKind } from "../lib/searchPolicy";
import { Detail } from "./Detail";
import { useTaste, personalize } from "./Taste";
import { useDiscovery } from "./Discovery";
import { BoardHeader, type BoardMode } from "./BoardHeader";
import { Dictation } from "./Dictation";
import { useEffect, useMemo, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Briefcase,
  GraduationCap,
  MapPin,
  Puzzle,
  SlidersHorizontal,
  CalendarPlus,
  Rocket,
  Search,
  Sparkles,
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

import { formatDeadline, platformOf } from "../lib/opportunity";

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
  if (art.card?.stage === "黑客松" || art.card?.stage==="竞赛") return "project";
  if (art.card?.stage==="创业") return "venture";
  if (raw === "project" && /黑客松|hackathon|开源之夏|gsoc|编程竞赛|算法竞赛/i.test(text)) return raw;
  if (raw === "venture" && /孵化器|加速器|创业营|startup school|accelerator/i.test(text)) return raw;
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
  return art.track === "employment";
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
  const [cards,setCards]=useState(()=>localStorage.getItem("or-job-layout")!=="list");
  const [sortBy, setSortBy] = useState<SortKey>("match");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const taste=useTaste("employment");
  useEffect(()=>{if(!active)setSelectedId(null)},[active]);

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
    () => (selectedId === null ? null : items.find((it) => it.id === selectedId && belongsToJobs(it)) ?? null),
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

  const enrichMut = useMutation({
    mutationFn: () => api.enrichOpportunities({ limit: 32 }),
    onSuccess: (res) => {
      onToast(res.message);
      void qc.invalidateQueries({ queryKey: ["briefing"] });
      void qc.invalidateQueries({ queryKey: ["settings"] });
    },
    onError: (err: Error) => onToast(`提炼失败: ${err.message}`),
  });

  const deepOneMut = useMutation({
    mutationFn: (id: number) => api.deepEnrichOne(id, true),
    onSuccess: (res) => {
      onToast(res.message);
      void qc.invalidateQueries({ queryKey: ["briefing"] });
    },
    onError: (err: Error) => onToast(`无法获取原文: ${err.message}`),
  });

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
      if (salaryOnly && (it.card?.directory || !hasPay(it.card?.pay ?? emp.salary))) return false;
      if (work !== "all" && workType(it) !== work) return false;
      if (platform !== "all" && platformOf(it) !== platform) return false;
      return true;
    });
  }, [kindPool, regionFilter, highFitOnly, salaryOnly, funnelFilter, work, platform]);
  const {activeAi, aiSearching, runModel, resetModel, failed} = useModelSearch(searchPool, search, active && hasApiKey);
  const matches = useIndexedSearch(searchPool, active ? search : "", item => KIND_META[kindOf(item)].label);

  const filtered = useMemo(() => {
    const byId = new Map(searchPool.map(item=>[item.id,item]));
    const list = activeAi?.mode==="ai_semantic"
      ? activeAi.matched_ids.flatMap(id=>byId.has(id)?[byId.get(id)!]:[]) : matches.items;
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
        const deadline = formatDeadline(art.card?.directory ? undefined : art.opportunity?.deadline);
        return deadline.tone === "expired" ? "9999-12-31" : deadline.isoDate || "9999-01-01";
      };
      const da = date(a);
      const db = date(b);
      return da.localeCompare(db);
    });
  }, [matches, sortBy, activeAi, searchPool]);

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
      <BoardHeader mode="employment" onChange={onChange} count={filtered.length}
        onSources={() => onSources()} onAdd={() => onOpenClip?.("")}
        items={items} query={search} setQuery={setSearch} search={
          <div className="opp-search-group">
            <div className="opp-quick-search">
              <Search size={17}/>
              <input type="search" aria-label="搜索就业机会" placeholder="搜岗位、公司、城市或薪资"
                value={search} onChange={e => setSearch(e.target.value)} />
              {search && <button className="opp-search-clear" aria-label="清空搜索" onClick={() => setSearch("")}><X size={16}/></button>}
            </div>
            {hasApiKey && search.trim().length>=2 &&
              <button className="btn sm primary" disabled={aiSearching} onClick={runModel}>
                {aiSearching?"检索中":"AI 搜"}
              </button>}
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
              {!search && <span>{kindCounts[k] || 0}</span>}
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
          <span>{failed ? "模型暂不可用 · " : activeAi?.mode==="ai_semantic" ? "AI 筛选 · " : matches.related ? "含语义相近结果 · " : ""}{matches.pending ? "正在检索…" : (matches.exactMode ? "找到 " : "部分匹配 ") + filtered.length + " 条"}{work !== "all" && ` · ${{remote:"远程",hybrid:"混合办公",onsite:"现场"}[work]}`}{platform !== "all" && ` · ${platform}`}</span>
          {activeAi && <button onClick={resetModel}>本地结果</button>}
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
        <div className="editorial-sheet muted" style={{ textAlign: "center", padding: "36px 20px" }}>
          <div role="status" style={{ fontSize: 15, color: "var(--text)", fontWeight: 560 }}>
            {matches.pending ? "正在检索…" : "当前条件下没有匹配的就业机会"}
          </div>
          {!matches.pending && (
            <>
              <p style={{ fontSize: 13.5, margin: "8px auto 14px", maxWidth: "48ch" }}>
                {[
                  search.trim() && `搜索词「${search.trim()}」`,
                  kindFilter !== "all" && KIND_META[kindFilter].label,
                  regionFilter !== "all" && (regionFilter === "china" ? "国内" : "海外"),
                  work !== "all" && ({ remote: "远程", hybrid: "混合办公", onsite: "现场" }[work]),
                  platform !== "all" && `平台：${platform}`,
                  salaryOnly && "仅明确薪资",
                  highFitOnly && "高匹配",
                  funnelFilter !== "all" && STATUS_META[funnelFilter].label,
                ].filter(Boolean).join(" · ") || "筛选范围较窄"}
                。未自动放宽条件以保证准确。
              </p>
              <div style={{ display: "flex", gap: 8, justifyContent: "center", flexWrap: "wrap" }}>
                <button type="button" className="btn sm primary" onClick={clearFilters}>
                  清除筛选 · 扩大范围
                </button>
                <button type="button" className="btn sm" onClick={() => onChange("research")}>
                  切换到科研版
                </button>
              </div>
            </>
          )}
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
          {feed.rows.map(art => (
            <ResultCard job label={KIND_META[kindOf(art)].label.replace("机会","")}
              key={art.id}
              art={art}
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
        analyze={()=>deepOneMut.mutate(selected.id)} busy={deepOneMut.isPending}
        hasApiKey={hasApiKey}
        configureModel={onOpenSettings?()=>{setSelectedId(null);onOpenSettings("llm")}:undefined}
        ask={onAskAssistant?()=>{setSelectedId(null);onAskAssistant(selected)}:undefined}/>}
    </div>
  );
}
