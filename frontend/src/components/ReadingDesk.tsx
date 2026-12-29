import { Dictation } from "./Dictation";
import type { VoiceSettingsPublic } from "../types";
import { useState, useEffect } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Bookmark, ChevronLeft, SlidersHorizontal } from "lucide-react";
import { api } from "../api";
import type { BriefingArticle, UserOpportunityStatus } from "../types";
import { formatDeadline, safeExternalHref } from "../lib/opportunity";
import { BrandMark } from "./BrandMark";
import "./reading.css";

type Props = {
  voice?:VoiceSettingsPublic;
  items: BriefingArticle[];
  loading: boolean;
  error: boolean;
  onLinks: () => void;
  onAsk: (item: BriefingArticle | null) => void;
  externalId: number | null;
  clearExternal: () => void;
  onClassic: () => void;
  onSources: () => void;
  onSetup: () => void;
  onSettings: () => void;
  onMobile?: () => void;
  remoteBadge?: { readonly: boolean; hasPin: boolean; onUnlock: () => void } | null;
  onToast: (message: string) => void;
};

const title = (item: BriefingArticle) => item.zh_title || item.opportunity?.zh_title || item.title;
const status = (item: BriefingArticle) => item.user_status || item.opportunity?.user_status || "new";
const labels = {new: "未收藏", saved: "已收藏", preparing: "准备中", applied: "已投递", hidden: "已隐藏"};

export function ReadingDesk(props: Props) {
  const qc = useQueryClient();
  const [tracked, setTracked] = useState(false);
  const [focus, setFocus] = useState<number | null>(null);
  const [search, setSearch] = useState("");
  const [detail, setDetail] = useState(false);
  const [sort, setSort] = useState("match");
  useEffect(()=>{
    if (props.externalId === null) return;
    setTracked(false);
    setSearch("");
    setFocus(props.externalId);
    setDetail(true);
    props.clearExternal();
  }, [props.externalId, props.clearExternal]);
  const shown = props.items.filter(item =>
    (!tracked || ["saved", "preparing", "applied"].includes(status(item))) &&
    [title(item), item.title, item.opportunity?.institution, item.opportunity?.location].join(" ")
      .toLowerCase().includes(search.trim().toLowerCase())
  );
  if (sort === "date") {
    const day = (item: BriefingArticle) => {
      const value = formatDeadline(item.opportunity?.deadline).days;
      return value === null || value < 0 ? Infinity : value;
    };
    shown.sort((a, b) => day(a) - day(b));
  }
  const selected = shown.find(a => a.id === focus) || shown[0];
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
  const navigate = (value: boolean) => {setTracked(value); setSearch(""); setDetail(false);};
  return <div className="reader">
    <header>
      <strong><BrandMark size={26}/>机会雷达</strong>
      <nav aria-label="主导航">
        <button aria-pressed={!tracked} onClick={() => navigate(false)}>发现</button>
        <button aria-pressed={tracked} onClick={() => navigate(true)}>申请</button>
        {!props.remoteBadge && <button onClick={props.onSources}>来源</button>}
      </nav>
      <div>{props.remoteBadge ? (props.remoteBadge.hasPin ? <button onClick={props.remoteBadge.onUnlock}>只读 · 解锁</button> : <span className="muted" style={{fontSize:13,alignSelf:"center"}}>只读浏览</span>) : (props.onMobile && <button onClick={props.onMobile}>手机</button>)}{!props.remoteBadge && <button onClick={props.onLinks}>快捷链接</button>}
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
        <div className="reader-search"><input className="input" type="search" placeholder="搜索项目、机构或地点" aria-label="搜索当前列表"
          value={search} onChange={e => setSearch(e.target.value)}/>
          {!props.remoteBadge && <Dictation voice={props.voice} onText={setSearch} onToast={props.onToast} label="语音搜索"/>}
        </div>
        {shown.map(item => <button key={item.id} className="reading-row" aria-current={item === selected}
          onClick={() => {setFocus(item.id);setDetail(true);if(matchMedia("(max-width:760px)").matches)window.scrollTo(0,0);}}>
          <strong>{title(item)}</strong>
          <span>{item.opportunity?.institution || item.source} · {item.opportunity?.location}</span>
          <span className="reading-meta"><span>{formatDeadline(item.opportunity?.deadline).text}</span>
            {item.opportunity?.recent_change && <span>记录有变化</span>}{status(item) !== "new" && <span>{labels[status(item)]}</span>}</span>
        </button>)}
        {!shown.length && <div className="reading-empty" role="status">
          {props.loading ? "正在读取…" : props.error ? "无法连接服务，请检查启动状态。" :
            search ? "没有符合条件的项目。" : tracked ? "还没有收藏的项目。" : props.remoteBadge ? "还没有机会，请先在电脑上添加来源。" : "还没有机会。"}
          {!props.loading && !props.error && (!props.remoteBadge || search || tracked) && <button onClick={search ? () => setSearch("") :
            tracked ? () => navigate(false) : props.onSetup}>{search ? "清除搜索" : tracked ? "去发现" : "选择方向"}</button>}
        </div>}
      </section>
      {selected && opp && <article key={selected.id}>
        <button className="reading-back" onClick={() => {setDetail(false);requestAnimationFrame(()=>document.querySelector<HTMLElement>(".reading-row[aria-current=true]")?.focus());}}><ChevronLeft size={16}/>返回列表</button>
        <span>{opp.platform || selected.source} · {opp.category_label}</span>
        <h2>{title(selected)}</h2>
        <p>{opp.zh_oneliner || selected.summary}</p>
        <dl>
          <dt>机构</dt><dd>{opp.institution}</dd>
          <dt>截止日期</dt><dd>{formatDeadline(opp.deadline).text.replace(/^截止 /,"")}</dd>
          <dt>申请条件</dt><dd>{opp.eligibility || "见原文"}</dd>
          <dt>资助</dt><dd>{opp.funding || "见原文"}</dd>
        </dl>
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
        </footer>
      </article>}
    </main>
  </div>;
}
