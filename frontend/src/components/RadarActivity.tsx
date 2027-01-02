import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, ArrowUpRight, ChevronRight, CircleCheck, CircleAlert, Inbox, RefreshCw, X } from "lucide-react";
import type { BriefingArticle as Item } from "../types";
import { api } from "../api";
import { safeExternalHref } from "../lib/opportunity";
import type { BoardMode } from "./BoardHeader";

function local(iso:string) {
  if(!iso)return "";
  return new Date(/[Z+]|-\d\d:\d\d$/.test(iso)?iso:iso+"Z").toLocaleString("zh-CN",{month:"numeric",day:"numeric",hour:"2-digit",minute:"2-digit"});
}

export function Assign({item,close}:{item:Item;close?:()=>void}){
  const qc=useQueryClient();
  const action=useMutation({
    mutationFn:(target:string)=>api.assign(item.id,target),
    onSuccess:async()=>{
      await qc.invalidateQueries({queryKey:["briefing"]});
      void qc.invalidateQueries({queryKey:["events"]});
      close?.();
    }
  });
  if(qc.getQueryData<{is_remote:boolean}>(["mobile-session"])?.is_remote!==false)return null;
  return <div className="or-assign">
    {(["research","employment","auto"] as const).map((k,i)=> k!==item.track && (k!=="auto"||item.track_reason==="手动指定") &&
      <button key={k} disabled={action.isPending} onClick={()=>action.mutate(k)}>{["移至科研","移至就业","恢复自动分类"][i]}</button>)}
    {action.isError && <span role="alert">暂时无法更改归属</span>}
  </div>
}

export function useSyncStatus(){
  const qc=useQueryClient();
  const local=useQuery({queryKey:["mobile-session"],queryFn:api.mobileSession,staleTime:60000}).data?.is_remote===false;
  const state=useQuery({enabled:local,queryKey:["radar-sync"],queryFn:api.syncState,retry:1,
    refetchInterval:q=>q.state.data?.tasks.refresh?.running||q.state.data?.tasks.sync.running?1000:10000});
  const start=useMutation({
    mutationFn:(retry:boolean)=>retry?api.retryFailed():api.refreshOpportunities(),
    onSettled:()=>void state.refetch(),
  });
  const seen=useRef<string|undefined>(undefined);
  useEffect(()=>{
    const last=state.data?.last;
    if(last===undefined)return;
    if(seen.current!==undefined && seen.current!==last){
      for(const key of ["briefing","sources","events"])void qc.invalidateQueries({queryKey:[key]});
    }
    seen.current=last;
  },[state.data?.last,qc]);
  const tasks=state.data?.tasks;
  const task=tasks?.sync.running?tasks.sync:tasks?.refresh?.running?tasks.refresh:null;
  return {local,state,start,task,busy:!!task||start.isPending};
}

type Props={mode:BoardMode;items:Item[];sync:ReturnType<typeof useSyncStatus>};
export function RadarActivity({mode,items,sync}:Props){
  const [page,setPage]=useState<"events"|"pending"|"sync"|null>(null);
  const [query,search]=useState("");
  const dialog=useRef<HTMLDialogElement>(null);
  const pending=items.filter(a=>a.track==="pending"||!a.track);
  const {state,start,task,busy}=sync;
  const report=state.data;
  const failed=report?.failed||[];
  const events=useQuery({queryKey:["events"],queryFn:()=>api.events(),enabled:page==="events",staleTime:30000,retry:false});
  const qc=useQueryClient();
  const split=useMutation({mutationFn:(id:number)=>api.events(id),onSuccess:result=>qc.setQueryData(["events"],result)});
  useEffect(()=>{
    function open(e:Event){
      if(!dialog.current?.parentElement?.closest("[hidden]")){
        const id=(e as CustomEvent).detail;
        search(items.find(it=>it.id===id)?.title || "");setPage("pending");
      }
    }
    window.addEventListener("or-pending",open);
    return ()=>window.removeEventListener("or-pending",open);
  },[items]);
  useEffect(()=>{if(page)dialog.current?.showModal();else dialog.current?.close()},[page]);
  const byId=new Map(items.filter(a=>a.track===mode).map(a=>[a.id,a]));
  const matches=(a:Item)=>[a.title,a.card?.headline,a.source,a.card?.org,...(a.also_platforms||[])].join(" ").toLowerCase().includes(query.trim().toLowerCase());
  const groups=(events.data||[]).filter(g=>g.members.some(m=>byId.has(m.id)&&(matches(byId.get(m.id)!)||m.history.some(h=>(h.title+" "+h.source).toLowerCase().includes(query.trim().toLowerCase())))))
    .sort((a,b)=>Number(b.members.length>1)-Number(a.members.length>1));
  const [limit,setLimit]=useState(12);
  const open=(p:typeof page)=>{setLimit(12);search("");setPage(p)};
  const message=state.isError?"连接中断，点击重试":report?.paused?"自动采集已暂停":task? (task.total>2?"同步 "+task.done+" / "+task.total:task.label)
    :failed.length?failed.length+" 个来源需重试":report?.last?"同步于 "+local(report.last):"同步记录";
  if(!sync.local)return null;
  return <div className="activity-line">
    <button onClick={()=>open("events")}><Activity size={15}/>事件动态</button>
    {pending.length>0 && <button onClick={()=>open("pending")}><Inbox size={15}/>待分类 {pending.length}</button>}
    <button className="activity-status" onClick={()=>state.isError?void state.refetch():open("sync")} aria-live="polite">
      {busy?<RefreshCw className="spin" size={14}/>:failed.length||state.isError?<CircleAlert size={15}/>:<CircleCheck size={15}/>}{message}
    </button>
    {task&&<progress max={100} value={task.percent}/>}
    {start.isError&&<span role="alert">{start.error.message}</span>}
    <dialog className="activity-panel" ref={dialog} onCancel={()=>open(null)} aria-label="雷达动态">
      <header><strong>{page==="events"?(mode==="research"?"科研动态":"就业动态"):page==="pending"?"待分类":"来源同步"}</strong>
        <button aria-label="关闭面板" onClick={()=>open(null)}><X size={19}/></button></header>
      {page!=="sync" && <input className="input" type="search" placeholder="搜索标题、机构或来源" aria-label="搜索动态" value={query} onChange={e=>{search(e.target.value);setLimit(12)}}/>}
      {page==="sync" && <section>
        <h3>{message}</h3>
        {report?.last&&<p>上次新增 {report.inserted} 条，更新 {report.updated} 条</p>}
        {task && <progress max={100} value={task.percent}/>}
        {report?.tasks.refresh?.label&&!task && <p>{report.tasks.refresh.label}</p>}
        {failed.length>0&&<><p>以下来源暂时不可用，已有机会仍可查看。</p><ul>{failed.map((s,i)=><li key={i}>{s}</li>)}</ul></>}
        <button className="btn primary" disabled={busy||report?.paused} onClick={()=>start.mutate(!!failed.length)}>{failed.length?"仅重试失败来源":"立即同步"}</button>
        {start.isError&&<p role="alert">{start.error.message}</p>}
      </section>}
      {page==="pending"&& <section>
        <p>这些记录缺少明确归属。指定看板后，可在详情中更改。</p>
        {pending.filter(matches).slice(0,limit).map(a=><article key={a.id}><h3>{a.card?.headline||a.title}</h3>
          <p>{a.title} · {a.source}</p><Assign item={a}/></article>)}
        {!pending.filter(matches).length&&<p>暂无待分类记录</p>}
      </section>}
      {page==="events"&&<section>
        <p>按事件整理原始链接和变更。多条记录优先展示，相关报道不代表独立核实。</p>
        {events.isFetching?<p>正在核对来源…</p>:events.isError?<button onClick={()=>void events.refetch()}>重新加载</button>:!groups.length?<p>没有找到相符的动态</p>:null}
        {split.isError&&<p role="alert">未能拆分，请重试</p>}
        {groups.slice(0,limit).map(g=>{
          const members=g.members.filter(m=>byId.has(m.id));
          const first=byId.get(members[0].id)!;
          return <details key={g.id}><summary><span><small>{local(g.at)} · {members.length>1?members.length+" 条相关记录":members[0].separated?"已拆分":first.card?.org||first.source}</small>
            {first.card?.headline||first.title}{!!first.also_platforms?.length&&<small>另见 {first.also_platforms.length} 个平台</small>}</span><ChevronRight size={17}/></summary>
            {members.map(m=>{const a=byId.get(m.id)!;return <article key={m.id}>
              <a href={safeExternalHref(a.url)} target="_blank" rel="noopener noreferrer">{a.title} <ArrowUpRight size={14}/></a>
              <p>{local(m.at)} · {[a.source,...(a.also_platforms||[])].join(" · ")}</p>
              {m.history.map((h,i)=><div className="event-history" key={i}><small>{local(h.at)} · {h.source}</small>
                <a href={safeExternalHref(h.url)} target="_blank" rel="noopener noreferrer">{h.title}</a>
                <p>{[h.deadline,h.funding].filter(Boolean).join(" · ")}</p></div>)}
              {members.length>1&&<button disabled={split.isPending} onClick={()=>split.mutate(m.id)}>拆为独立事件</button>}
            </article>})}
          </details>
        })}
      </section>}
      {page!=="sync" && (page==="pending"?pending.filter(matches).length:groups.length)>limit&&<button className="btn" onClick={()=>setLimit(n=>n+12)}>再看 12 条</button>}
    </dialog>
  </div>
}
