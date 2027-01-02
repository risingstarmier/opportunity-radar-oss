import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Bookmark, CalendarClock, CheckCircle2, ListChecks, PencilLine, Search } from "lucide-react";
import { api } from "../api";
import { formatDeadline, platformOf, safeExternalHref } from "../lib/opportunity";
import { belongsToJobs } from "./EmploymentBoard";
import type { BriefingArticle } from "../types";

const steps = [
  ["saved", "已收藏", Bookmark],
  ["preparing", "准备中", PencilLine],
  ["applied", "已投递", CheckCircle2],
] as const;
type Stage = typeof steps[number][0];
const stage = (a:BriefingArticle) => (a.user_status || a.opportunity?.user_status) as Stage;
const title = (a:BriefingArticle) => a.card?.headline || a.card?.title || a.opportunity?.zh_title || a.zh_title || a.title;
const due = (a:BriefingArticle) => formatDeadline(a.opportunity?.deadline);
const order = (a:BriefingArticle) => {
  const days = due(a).days;
  return (stage(a)==="applied" ? 10000000 : 0) + (days == null ? 5000000 : days<0 ? 6000000-days : days);
};

export function Applications({onBrowse,onToast}:{onBrowse:()=>void;onToast:(s:string)=>void}) {
  const qc = useQueryClient();
  const q = useQuery({queryKey:["briefing","applications"],queryFn:api.applications, staleTime:0});
  const [filter,setFilter] = useState<Stage|"all"|"week">("all");
  const [search,setSearch] = useState("");
  const [drafts,setDrafts] = useState<Record<number,string>>({});
  const save = useMutation({
    mutationFn: ({id,...data}:{id:number;user_status?:Stage;user_note?:string})=>api.updateOpportunityStatus(id,data),
    onSuccess:async (_,v)=>{
      await qc.invalidateQueries({queryKey:["briefing"]});
      if(v.user_note !== undefined) setDrafts(prev=>{const next={...prev};delete next[v.id];return next});
      onToast(v.user_status ? "申请进度已更新" : "备注已保存");
    },
    onError:()=>onToast("保存失败，请检查连接后重试"),
  });
  const [scope,setScope]=useState(new URLSearchParams(location.search).get("mode")==="jobs"?"employment":new URLSearchParams(location.search).get("mode")==="research"?"research":localStorage.getItem("or-board-mode")||"research");
  const items = (q.data?.items || []).filter(a=>scope==="all"||a.track===scope);
  const week = items.filter(a=>{const d=due(a).days;return stage(a)!=="applied" && d!=null && d>=0 && d<7});
  const list = (filter==="week" ? week : items.filter(a=>filter==="all" || stage(a)===filter))
    .filter(a=>[title(a),a.title,a.opportunity?.institution,platformOf(a),a.user_note,a.opportunity?.user_note]
      .join(" ").toLowerCase().includes(search.trim().toLowerCase())).sort((a,b)=>order(a)-order(b));
  return <section className="apply-desk fade-in">
    <header><h1>我的申请</h1><button className="btn sm" onClick={onBrowse}>浏览机会</button></header>
    <div className="scope-tabs">{["research","employment","pending","all"].map((key,i)=><button key={key} aria-pressed={scope===key} onClick={()=>{setScope(key);setFilter("all");setSearch("")}}>{["科研","就业","待分类","全部看板"][i]}</button>)}</div>
    <div className="apply-stages">
      {steps.map(([key,label,Icon])=><button key={key} aria-pressed={filter===key} onClick={()=>setFilter(filter===key?"all":key)}>
        <Icon size={19}/>{label}<b>{items.filter(a=>stage(a)===key).length}</b></button>)}
      <button aria-pressed={filter==="week"} onClick={()=>setFilter(filter==="week"?"all":"week")} title="含今天，不含已投递">
        <CalendarClock size={19}/>七天内截止<b>{week.length}</b></button>
    </div>
    <header><button className="btn sm" onClick={()=>{setFilter("all");setSearch("")}}>全部申请 · {items.length}</button>
      <label><Search size={16}/><input type="search" aria-label="搜索申请" placeholder="搜索名称、机构或备注" value={search} onChange={e=>setSearch(e.target.value)}/></label></header>
    {q.isError ? <button className="btn" onClick={()=>void q.refetch()}>读取失败，重新加载</button> : q.isLoading ? <p>正在读取申请…</p> :
    !list.length ? <div className="apply-empty"><ListChecks size={40}/><h2>{items.length?"没有符合条件的申请":"从收藏第一条机会开始"}</h2>
      <p>{items.length?"试试其他关键词或申请阶段。":"在科研版或就业版点按书签，就能在这里跟进申请。"}</p>
      <button className="btn primary" onClick={()=>{if(items.length){setFilter("all");setSearch("")}else onBrowse()}}>{items.length?"清除筛选":"去看板收藏"}</button></div> :
    list.map(a=>{
      const o=a.opportunity, job=belongsToJobs(a), dl=due(a), note=o?.user_note || a.user_note || "";
      const href=safeExternalHref(o?.apply_url || a.url);
      const hint=stage(a)==="applied"?"记录回信时间和后续安排":job?"记录联系人、简历版本或面试安排":"记录导师、推荐信或材料进度";
      return <article key={a.id}>
        <div className="apply-data">
          <small>{[...new Set([o?.category==="job"?"岗位":o?.category_label || (job?"岗位":"科研"),platformOf(a),o?.institution].filter(Boolean))].join(" · ")}</small>
          <h2>{title(a)}</h2>
          <span className={dl.urgent && stage(a)!=="applied"?"due-now":""}>{dl.text}</span>
          {(a.paused || o?.source_failed) && <span className="due-now"> · 来源未更新，请核对原文</span>}
        </div>
        <div className="apply-actions"><select aria-label={"申请进度 · "+title(a)} value={stage(a)} disabled={save.isPending}
          onChange={e=>save.mutate({id:a.id,user_status:e.target.value as Stage})}>
          {steps.map(([k,label])=><option key={k} value={k}>{label}</option>)}</select>
          {href!=="#" && <a href={href} target="_blank" rel="noopener noreferrer">原文<ArrowUpRight size={15}/></a>}
        </div>
        <details className="apply-note">
          <summary>{drafts[a.id]!==undefined && drafts[a.id]!==note?"备注 · 未保存":note || "添加备注"}</summary>
          <textarea disabled={save.isPending} aria-label="申请备注" placeholder={hint} value={drafts[a.id]??note}
            onChange={e=>setDrafts({...drafts,[a.id]:e.target.value})}/>
          <button className="btn sm primary" disabled={save.isPending || (drafts[a.id]??note)===note}
            onClick={()=>save.mutate({id:a.id,user_note:drafts[a.id]})}>保存备注</button>
        </details>
      </article>
    })}
  </section>
}
