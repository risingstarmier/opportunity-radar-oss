import { useModelSearch } from "../lib/useModelSearch";
import { CardOriginal } from "./CardOriginal";
import { useTaste,personalize } from "./Taste";
import { useDiscovery } from "./Discovery";
import { Dictation } from "./Dictation";
import type { VoiceSettingsPublic } from "../types";
import { useState, useEffect, useMemo } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Bookmark, ChevronLeft, Compass, SlidersHorizontal, Sparkles, X } from "lucide-react";
import { api } from "../api";
import type { BriefingArticle, UserOpportunityStatus } from "../types";
import { formatDeadline, safeExternalHref } from "../lib/opportunity";
import { allowed } from "../lib/smartSearch";
import { useIndexedSearch } from "../lib/useIndexedSearch";
import { BrandMark } from "./BrandMark";
import "./reading.css";

type Props = {
  onSearch:()=>void;
  voice?: VoiceSettingsPublic;
  hasApiKey?: boolean;
  items: BriefingArticle[];
  loading: boolean;
  error: boolean;
  onLinks: () => void;
  onAsk: (item: BriefingArticle | null, initialQuestion?: string) => void;
  externalId: number | null;
  clearExternal: () => void;
  externalSearch?: string | null;
  clearExternalSearch?: () => void;
  onDiscoverGoal?: (goal: string) => void;
  onClassic: () => void;
  onJobs: (id?: number) => void;
  onSources: () => void;
  onSetup: () => void;
  onSettings: () => void;
  onMobile?: () => void;
  remoteBadge?: { readonly: boolean; hasPin: boolean; onUnlock: () => void } | null;
  onToast: (message: string) => void;
};

const title = (item: BriefingArticle) => item.card?.headline || item.card?.title || item.zh_title || item.opportunity?.zh_title || item.title;
const status = (item: BriefingArticle) => item.user_status || item.opportunity?.user_status || "new";
const labels = {new: "未收藏", saved: "已收藏", preparing: "准备中", applied: "已投递", hidden: "已隐藏"};

export function ReadingDesk(props: Props) {
  const qc = useQueryClient();
  const [tracked, setTracked] = useState(false);
  const [focus, setFocus] = useState<number | null>(null);
  const [search, setSearch] = useState("");
  const [detail, setDetail] = useState(false);
  const [sort, setSort] = useState("match");


  useEffect(() => {
    if (props.externalId === null) return;
    setTracked(false);
    setSearch("");
    resetModel();
    const target=props.items.find(a=>a.id===props.externalId);
    if(target?.track)setScope(target.track);
    setFocus(props.externalId);
    setDetail(true);
    props.clearExternal();
  }, [props.externalId, props.clearExternal]);

  useEffect(() => {
    if (!props.externalSearch) return;
    setTracked(false);
    setSearch(props.externalSearch);
    setDetail(false);
    props.clearExternalSearch?.();
  }, [props.externalSearch, props.clearExternalSearch]);

  const [scope,setScope]=useState(()=>new URLSearchParams(location.search).get("mode")==="jobs"?"employment":new URLSearchParams(location.search).get("mode")==="research"?"research":localStorage.getItem("or-board-mode")||"research");
  useEffect(()=>{
    const change=(e:Event)=>{setScope((e as CustomEvent).detail);setFocus(null);setDetail(false);setSearch("")};
    window.addEventListener("or-mode",change);
    return ()=>window.removeEventListener("or-mode",change);
  },[]);
  const applications = useQuery({
    queryKey:["briefing","applications"], queryFn:api.applications,
    enabled: tracked && !props.remoteBadge, staleTime:0,
  });
  const basePool = useMemo(
    () => (tracked && !props.remoteBadge ? applications.data?.items ?? [] : props.items).filter(item =>
      (props.remoteBadge || item.track===scope) && (!tracked || ["saved","preparing","applied"].includes(status(item)))),
    [props.items, tracked, applications.data, props.remoteBadge,scope],
  );

  const localSmart = useIndexedSearch(basePool, search, undefined, Boolean(props.remoteBadge || tracked));

  const {activeAi, aiSearching, runModel, resetModel, failed} = useModelSearch(basePool, search, !!props.hasApiKey && !props.remoteBadge && !tracked);

  const research=useTaste("research"), employment=useTaste("employment");
  const jobMode=scope==="employment";
  const shown = useMemo(() => {
    let list: BriefingArticle[];
    if (activeAi && activeAi.mode === "ai_semantic") {
      const byId = new Map(basePool.filter(it => allowed(it, localSmart.parsed)).map((it) => [it.id, it]));
      list = activeAi.matched_ids.map((id) => byId.get(id)).filter((x): x is BriefingArticle => Boolean(x));
    } else {
      list = [...localSmart.items];
    }
    if (sort === "date") {
      const day = (item: BriefingArticle) => {
        const value = formatDeadline(item.card?.directory ? undefined : item.opportunity?.deadline).days;
        return value === null || value < 0 ? Infinity : value;
      };
      list = [...list].sort((a, b) => day(a) - day(b));
    }
    if(!props.remoteBadge && !tracked && !search.trim() && sort==="match"){
      const mode=jobMode?"employment":"research";
      return personalize(list,mode,jobMode?employment:research).items;
    }
    return list;
  }, [activeAi,basePool,localSmart.items,sort,tracked,search,research,employment,jobMode,props.remoteBadge]);
  const feed = useDiscovery(shown,6,!tracked && !search.trim() && sort==="match",!detail || window.innerWidth>760,focus);
  const selected = feed.rows.find(a => a.id === focus) || feed.rows[0];
  const opp = selected?.opportunity;
  const source = safeExternalHref(opp?.apply_url || selected?.url);
  const mutate = useMutation({
    mutationFn: ({id, state}: {id: number; state: UserOpportunityStatus}) =>
      api.updateOpportunityStatus(id, {user_status: state}),
    onSuccess: async result => {
      await qc.invalidateQueries({queryKey: ["briefing"]});
      props.onToast(result.user_status === "saved" ? "已加入申请" : "进度已更新");
    },
    onError: (e: Error) => props.onToast(e.message || "未能保存，请重试。"),
  });
  const navigate = (value: boolean) => {setTracked(value); setFocus(null); setSearch(""); setDetail(false);};
  return <div className="reader">
    <header>
      <strong><BrandMark size={26}/>机会雷达</strong>
      <nav aria-label="主导航">
        <button aria-pressed={!tracked} onClick={() => navigate(false)}>发现</button>
        <button aria-pressed={tracked} onClick={() => navigate(true)}>申请</button>
        {!props.remoteBadge && <button onClick={props.onSources}>来源</button>}
      </nav>
      <div>{!props.remoteBadge && <button onClick={props.onSearch} aria-label="全局搜索">搜索</button>}{props.remoteBadge ? (props.remoteBadge.hasPin ? <button onClick={props.remoteBadge.onUnlock}>只读 · 解锁</button> : <span className="muted" style={{fontSize:13,alignSelf:"center"}}>只读浏览</span>) : (props.onMobile && <button onClick={props.onMobile}>手机</button>)}{!props.remoteBadge && <button onClick={props.onLinks}>快捷链接</button>}
        {!props.remoteBadge && <button onClick={props.onSettings}><SlidersHorizontal size={16}/>偏好</button>}


        {!props.remoteBadge && <button className="mode-toggle" onClick={props.onClassic}>完整版</button>}</div>
    </header>
    <main className={detail && selected ? "selected" : ""}>
      <section>
        <div className="reading-heading">
          <h1>{tracked ? "我的申请" : "发现机会"}</h1>
          <select aria-label="排序" value={sort} onChange={e => setSort(e.target.value)}>
            <option value="match">按相关性</option><option value="date">按截止日期</option>
          </select>
        </div>
        {!props.remoteBadge && <div className="scope-tabs">{["research","employment","pending"].map((key,i)=><button key={key} aria-pressed={scope===key} onClick={()=>{setScope(key);navigate(tracked);if(key!=="pending"){localStorage.setItem("or-board-mode",key);const url=new URL(location.href);url.searchParams.set("mode",key==="employment"?"jobs":"research");history.replaceState({},"",url)}}}>{["科研","就业","待分类"][i]}</button>)}</div>}
        <div className="reader-search">
          <div className="reader-search-box">
            <input
              className="input"
              type="search"
              placeholder={props.hasApiKey ? "搜国家、方向或直接说需求（如：法国天文、欧洲全奖博士）" : "搜索项目、国家、方向或资助条件"}
              aria-label="搜索当前列表"
              value={search}
              onChange={e => setSearch(e.target.value)}
              onKeyDown={e => {
                if(!e.nativeEvent.isComposing && e.key==="Escape") setSearch("");
              }}
            />
            {search && (
              <button
                type="button"
                className="reader-clear-btn"
                aria-label="清空搜索"
                onClick={() => { setSearch(""); resetModel(); }}
              >
                <X size={14} />
              </button>
            )}
          </div>
          {props.hasApiKey && !tracked && !props.remoteBadge && search.trim().length >= 2 && (
            <button
              type="button"
              className="btn sm primary reader-ai-btn"
              disabled={aiSearching}
              onClick={() => void runModel()}
              title="调用已配置的模型理解语义并精准重排"
            >
              <Sparkles size={13} className={aiSearching ? "spin" : ""} />
              {aiSearching ? "思考中" : "AI 搜"}
            </button>
          )}
          {!props.remoteBadge && (
            <Dictation
              voice={props.voice}
              mode="search"
              onText={setSearch}
              onToast={props.onToast}
              label="语音搜索"
            />
          )}
        </div>
        {search.trim() && (failed || aiSearching || activeAi || (!localSmart.exactMode && shown.length > 0) || (localSmart.parsed.cleaned && localSmart.parsed.cleaned !== search.trim())) && (
          <div className="smart-search-banner" role="status">
            <div className="smart-search-main">
              <Sparkles size={13} className={aiSearching ? "spin" : ""} />
              <span>
                {failed ? "模型暂不可用，显示本地结果" : aiSearching
                  ? `AI 正在理解「${localSmart.parsed.cleaned || search.trim()}」并检索本地库…`
                  : activeAi
                    ? activeAi.summary
                    : localSmart.related ? "包含按标题语义推荐的相近机会，请核对原文。" : !localSmart.exactMode
                      ? `未找到同时满足全部词项的项目，以下为部分匹配「${localSmart.parsed.clauses.map(c => c.label).join(" · ")}」的结果`
                      : `已识别意图：${localSmart.parsed.clauses.map(c => c.label).join(" + ") || localSmart.parsed.cleaned}（共 ${shown.length} 条）`}
              </span>
            </div>
            <div className="smart-search-actions">
              {activeAi && (
                <button type="button" className="link-inline-btn" onClick={() => resetModel()}>
                  切回关键词匹配 ({localSmart.items.length})
                </button>
              )}
              {!props.remoteBadge && shown.length < 3 && props.onDiscoverGoal && (
                <button
                  type="button"
                  className="link-inline-btn"
                  onClick={() => props.onDiscoverGoal?.(activeAi?.suggest_discover_goal || localSmart.parsed.cleaned || search.trim())}
                >
                  <Compass size={12} style={{ verticalAlign: "-2px", marginRight: 3 }} />
                  查找「{(activeAi?.suggest_discover_goal || localSmart.parsed.cleaned || search.trim()).slice(0, 18)}」新来源
                </button>
              )}
              {!props.remoteBadge && (
                <button
                  type="button"
                  className="link-inline-btn"
                  onClick={() => props.onAsk(null, search.trim())}
                >
                  问 AI 助理
                </button>
              )}
            </div>
          </div>
        )}
        {feed.controls()}
        {feed.rows.map(item => {
          const aiReason = activeAi?.reasons_by_id?.[String(item.id)];
          return <button key={item.id} className="reading-row" aria-current={item === selected}
            onClick={() => {setFocus(item.id);setDetail(true);if(matchMedia("(max-width:760px)").matches)window.scrollTo(0,0);}}>
            <strong>{title(item)}</strong>
            <span>{[item.card?.org ?? item.opportunity?.institution, item.card?.place || item.opportunity?.location].filter(Boolean).join(" · ")}</span>
            {!!item.missing?.length && <span>未确认 · {item.missing.join("、")}</span>}
            <span className="reading-meta"><span>{item.card?.directory ? "目录 · 分项核对" : formatDeadline(item.opportunity?.deadline).text}</span>
              {aiReason && <span className="reading-ai-hit">{aiReason}</span>}
              {item.opportunity?.recent_change && <span>记录有变化</span>}{status(item) !== "new" && <span>{labels[status(item)]}</span>}</span>
          </button>;
        })}
        {feed.controls(true)}
        {!shown.length && <div className="reading-empty" role="status">
          {props.loading || (tracked && applications.isLoading) ? "正在读取…" : props.error || (tracked && applications.isError) ? "无法连接服务，请检查启动状态。" :
            localSmart.pending ? "正在检索…" : search ? "没有符合条件的项目。" : tracked ? "还没有收藏的项目。" : props.remoteBadge ? "还没有机会，请先在电脑上添加来源。" : "还没有机会。"}
          {!props.loading && !props.error && (!props.remoteBadge || search || tracked) && <button onClick={search ? () => setSearch("") :
            tracked ? () => navigate(false) : props.onSetup}>{search ? "清除搜索" : tracked ? "去发现" : "选择方向"}</button>}
        </div>}
      </section>
      {selected && opp && <article key={selected.id}>
        <button className="reading-back" onClick={() => {setDetail(false);requestAnimationFrame(()=>document.querySelector<HTMLElement>(".reading-row[aria-current=true]")?.focus());}}><ChevronLeft size={16}/>返回列表</button>
        <span>{opp.platform || selected.source} · {selected.card?.stage || (opp.category === "job" ? "岗位" : opp.category_label)}</span>
        <h2>{title(selected)}</h2>{selected.card?.headline_kind==="关键词提炼" && selected.title!==title(selected) && <p className="sheet-original-title">原题 · {selected.title}</p>}
        {!selected.card?.directory && <p>{selected.card?.intro_kind==="本机机译" ? "机译 · " : selected.card?.intro_kind==="原文摘要" ? "原文 · " : ""}{selected.card?.intro ?? (opp.zh_oneliner || selected.summary)}</p>}

        <dl>
          <dt>机构</dt><dd>{selected.card?.org || opp.platform || selected.source}</dd>
          {selected.card?.event && <><dt>会期</dt><dd>{selected.card.event}</dd></>}
          <dt>截止日期</dt><dd>{selected.card?.directory ? "以各项目日期为准" : formatDeadline(opp.deadline).text.replace(/^截止 /,"")}</dd>
          <dt>申请条件</dt><dd>{(selected.card?.condition ?? opp.eligibility) || "见原文"}</dd>
          {opp.category === "job" || opp.employment?.kind === "internship" ? <>
            <dt>薪资</dt><dd>{(selected.card?.pay ?? opp.employment?.salary) || (selected.card?.aid ?? opp.funding) || "见原文"}</dd>
            {opp.employment?.work_mode && <><dt>工作方式</dt><dd>{opp.employment.work_mode}</dd></>}
          </> : <><dt>资助</dt><dd>{(selected.card?.aid ?? opp.funding) || "见原文"}</dd></>}
        </dl><CardOriginal item={selected}/>
        {opp.recent_change && <div className="change-note"><strong>采集记录有变化，请核对官网</strong>
          {opp.recent_change.lines.map(line=><div key={line}>{line}</div>)}</div>}
        {opp.source_failed && <p role="status">来源更新失败，信息可能已过时。</p>}
        <details><summary>来源与匹配依据</summary>
          <p>{opp.platform || selected.source} · {opp.source_checked_at ? "检查于 " + new Date(opp.source_checked_at).toLocaleString("zh-CN") : "暂无检查记录"}</p>
          {!!selected.match_reasons?.length && <p>{selected.match_reasons.join(" · ")}</p>}
        </details>
        {opp.evidence_quote && <details><summary>查看原文摘录</summary><p>{opp.evidence_quote}</p></details>}
        <footer>
          {props.remoteBadge ? null : status(selected) === "new"
            ? <button className="btn primary" disabled={mutate.isPending} onClick={() => mutate.mutate({id:selected.id, state:"saved"})}>
              <Bookmark size={16}/>收藏项目</button>
            : <select aria-label="申请进度" value={status(selected)} disabled={mutate.isPending}
                onChange={e => mutate.mutate({id:selected.id,state:e.target.value as UserOpportunityStatus})}>
                <option value="saved">已收藏</option><option value="preparing">准备中</option>
                <option value="applied">已投递</option><option value="new">取消跟进</option>
              </select>}
          {source !== "#" && <a href={source} target="_blank" rel="noopener noreferrer">查看官网 <ArrowUpRight size={14}/></a>}
          {!props.remoteBadge && <button onClick={()=>props.onAsk(selected)}>问助理</button>}
          {!props.remoteBadge && ["job", "summer_intern", "competition"].includes(opp.category) &&
            <button onClick={() => props.onJobs(selected.id)}>就业详情</button>}
        </footer>
      </article>}
    </main>
  </div>;
}
