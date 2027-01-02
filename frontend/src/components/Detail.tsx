import { Assign } from "./RadarActivity";
import { orgOf } from "../lib/recommendations";
import { CardOriginal } from "./CardOriginal";
import { useEffect, useRef, useState, type TouchEvent } from "react";
import { X, ArrowUpRight, ChevronLeft, ChevronRight, CalendarDays, EyeOff, MessageCircle, ScanSearch, ArrowDown, ArrowUp } from "lucide-react";
import { saveTaste, useTaste } from "./Taste";
import { STAGE_LABELS, formatDeadline, platformOf, safeExternalHref } from "../lib/opportunity";
import type { BriefingArticle as Item } from "../types";
import type { BoardMode } from "./BoardHeader";

type Props={
  mode:BoardMode; item:Item; list:Item[]; reasons:string[];
  select:(id:number|null)=>void; sources:()=>void; ask?:()=>void; cross?:()=>void;
  analyze?:()=>void; busy?:boolean; hasApiKey?:boolean; configureModel?:()=>void;
  calendar:()=>void; label:string;
  update:(data:{id:number;user_status?:string;user_note?:string})=>Promise<unknown>;
};
export function Detail({item:a,mode,list,select,sources,ask,cross,analyze,busy,hasApiKey=true,configureModel,calendar,reasons,label,update}:Props){
  const dialog=useRef<HTMLDialogElement>(null);
  const body=useRef<HTMLDivElement>(null);
  const touch=useRef<{x:number;y:number}|null>(null);
  const o=a.opportunity, emp=o?.employment, job=mode==="employment";
  const deadline=formatDeadline(a.card?.directory ? undefined : o?.deadline);
  const url=safeExternalHref(o?.apply_url || a.url);
  const title=a.card?.headline || a.card?.title || o?.zh_title || a.zh_title || a.title;
  const intro=a.card?.intro ?? (o?.zh_oneliner || a.zh_oneliner || a.reason);
  const org=orgOf(a) || platformOf(a), taste=useTaste(mode), vote=taste.votes[org];
  const [note,setNote]=useState(o?.user_note || a.user_note || "");
  const [saved,setSaved]=useState(note);
  const [status,setStatus]=useState(o?.user_status || a.user_status || "new");
  const [pending,setPending]=useState(false);
  const [message,say]=useState("");
  const [needModel,setNeedModel]=useState(false);
  useEffect(()=>{
    if(!message)return;
    const id=window.setTimeout(()=>say(""),2150);
    return ()=>window.clearTimeout(id);
  },[message]);
  const order=list.map(i=>i.id);
  const pos=order.indexOf(a.id);
  const checklist=o?.action_checklist || [];
  const taskKey="or-check-"+a.id+"-"+a.source;
  const [done,setDone]=useState<string[]>(()=>{try{return JSON.parse(localStorage.getItem(taskKey)||"[]")}catch{return []}});
  const funding=o?.funding?.replace(/\s/g,"");
  const pay=emp?.salary?.split(/[（(]/)[0].replace(/\s/g,"");
  const similar=job && !!funding && ((!!pay && funding.includes(pay)) ||
    [emp?.treatment,emp?.benefits].some(v=>v?.replace(/\s/g,"")===funding));
  const facts=[
    [job?"工作地点":"项目地点",a.card?.place || o?.location],
    ["会期",a.card?.event],["团队",a.card?.department],
    ...(job?[["薪资",(a.card?.pay ?? emp?.salary) || "原文未明确"],["工作方式",emp?.work_mode],["时长",emp?.duration],["工作时间",emp?.work_hours],["福利",emp?.benefits],["待遇",emp?.treatment]]:[["研究方向",o?.subfield_label || a.subfield_label],["适用阶段",o?.stage_tags?.map(s=>STAGE_LABELS[s]||s).join("、")]]),
    [job?"其他资助":"资助",similar?undefined:a.card?.aid ?? o?.funding],["申请条件",a.card?.condition ?? o?.eligibility],
  ].filter(([,v])=>v && v!=="详见官网" && v!=="见官网");
  const leave=(action:()=>void)=>{
    if(!pending && (note===saved || window.confirm("备注尚未保存，确定放弃修改？"))) action();
  };
  function close(){leave(()=>select(null))}
  function move(delta:number){
    const id=order[pos+delta];
    if(pos>=0 && id!==undefined)leave(()=>select(id));
  }
  useEffect(()=>{
    const node=dialog.current!;
    const opener=document.activeElement;
    node.showModal();

    node.querySelector<HTMLButtonElement>(".sheet-close")?.focus({preventScroll:true});
    return ()=>{
      node.close();
      if(opener instanceof HTMLElement && opener.isConnected)opener.focus({preventScroll:true});
    };
  },[]);
  function swipe(e:TouchEvent){
    const t=touch.current;touch.current=null;
    if(!t || e.touches.length)return;
    const dx=e.changedTouches[0].clientX-t.x,dy=e.changedTouches[0].clientY-t.y;
    if(Math.abs(dx)>75 && Math.abs(dy)<35 && !window.getSelection()?.toString()) move(dx<0?1:-1);
    else if(dy>86 && Math.abs(dx)<38 && (body.current?.scrollTop||0)<=0 && t.y<dialog.current!.getBoundingClientRect().top+88)close();
  }
  async function write(next?:typeof status){
    setPending(true);say("");
    try {
      await update({id:a.id,...(next?{user_status:next}:{user_note:note})});
      if(next)setStatus(next);else setSaved(note);
      say(next?"进度已更新":"备注已保存");
    }catch{say("保存失败，请检查连接后重试")}finally{setPending(false)}
  }
  function rate(n:number){
    const votes={...taste.votes};
    if(vote===n)delete votes[org];else votes[org]=n;
    saveTaste(mode,{...taste,votes});
    say(vote===n?"已撤销机构偏好":"已调整本版的推荐顺序");
  }
  return <dialog className={"or-sheet "+mode} ref={dialog} aria-label={job?"就业详情":"科研详情"}
    onClick={e=>{if(e.target===e.currentTarget)close()}}
    onCancel={e=>{e.preventDefault();close()}}
    onTouchStart={e=>{touch.current=e.touches.length===1 && !(e.target as Element).closest("input,textarea,select,button,a")?{x:e.touches[0].clientX,y:e.touches[0].clientY}:null}}
    onTouchEnd={swipe} onTouchCancel={()=>touch.current=null}
    onKeyDown={e=>{
      if((e.target as Element).closest("input,textarea,select") || e.altKey || e.metaKey || e.ctrlKey)return;
      if(e.key==="ArrowLeft")move(-1);
      if(e.key==="ArrowRight")move(1);
    }}>
    <div className="sheet-shell">
      <header><span>{job?"就业":"科研"} · {a.card?.directory ? "来源目录" : job ? label.replace(/机会$/,"") : label}</span>
        {pos>=0 && order.length>1 && <><button disabled={pos===0} aria-label="上一条" onClick={()=>move(-1)}><ChevronLeft size={19}/></button>
          <small>{pos+1} / {order.length}</small>
          <button disabled={pos+1===order.length} aria-label="下一条" onClick={()=>move(1)}><ChevronRight size={19}/></button></>}
        <button className="sheet-close" aria-label="关闭详情" onClick={close}><X size={18}/></button>
      </header>
      <div className="sheet-body" ref={body} tabIndex={0} aria-label="详情内容">
        <div className="sheet-hero">
          <div>{org}</div><h2>{title.startsWith(org+" · ")?title.slice(org.length+3):title}</h2>{a.card?.headline_kind==="关键词提炼" && a.title!==title && <p className="sheet-original-title">原题 · {a.title}</p>}
          <span className={"sheet-deadline "+deadline.tone}><CalendarDays size={15}/>{a.card?.directory ? "目录 · 以各项目日期为准" : deadline.text}</span>
        </div>
        {!a.card?.directory && intro && intro!==title && <p className="sheet-intro">{a.card?.intro_kind==="本机机译" ? "机译 · " : a.card?.intro_kind==="原文摘要" ? "原文 · " : ""}{intro}</p>}

        {o?.source_failed && <p className="sheet-warning">来源上次更新失败，请以官网为准。</p>}
        {!!o?.red_flags?.length && <div className="sheet-warning"><strong>请核实</strong>　{o.red_flags.join(" · ")}</div>}
        {o?.recent_change && <p className="sheet-warning">更新于 {new Date(o.recent_change.at).toLocaleDateString()} · {o.recent_change.lines.join(" · ")}</p>}
        <dl>{facts.map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
        <CardOriginal item={a}/><div className="sheet-tools">
          {deadline.isoDate && deadline.tone!=="expired" && <button onClick={calendar}><CalendarDays size={15}/>加入日历</button>}
          {ask && <button onClick={()=>leave(ask)}><MessageCircle size={15}/>问助理</button>}
          {analyze && <button disabled={busy} onClick={()=>{
            if(!hasApiKey){setNeedModel(true);return;}
            setNeedModel(false);analyze();
          }} title={hasApiKey?"获取原文并调用已配置的模型":"需先配置 AI 模型，或直接点击下方「查看官网」"}><ScanSearch size={15}/>{busy?"分析中…":"分析原文"}</button>}
          {cross && <button onClick={()=>leave(cross)}>就业详情 <ArrowUpRight size={14}/></button>}
        </div>
        {needModel && !hasApiKey && <p className="sheet-warning" role="status">尚未配置 AI 模型，未触发联网抓取或模型调用。请先在设置中配置 API Key，或直接点击「查看官网」阅读原文。{configureModel && <> <button type="button" className="link-inline-btn" onClick={()=>leave(configureModel)}>前往配置模型</button></>}</p>}
        {!!checklist.length && <details className="sheet-block">
          <summary>申请清单 · {checklist.filter(t=>done.includes(t)).length} / {checklist.length}</summary>
          {checklist.map((task,i)=><label key={i}><input type="checkbox" checked={done.includes(task)} onChange={()=>{
            const value=done.includes(task)?done.filter(t=>t!==task):[...done,task];
            setDone(value);try{localStorage.setItem(taskKey,JSON.stringify(value))}catch{say("当前浏览器无法保存勾选")}
          }}/>{task}</label>)}
          <small>勾选记录只保存在当前浏览器。</small>
        </details>}
        <div className="sheet-memo"><label htmlFor="detail-note">申请备注</label>
          <button disabled={pending||note===saved} onClick={()=>void write()}>保存备注</button>
          <textarea rows={2} id="detail-note" value={note} disabled={pending} onChange={e=>setNote(e.target.value)}
            placeholder={job?"记下面试安排、联系人或简历版本":"记下联系导师、推荐信或材料进度"}/>
        </div>
        <details className="sheet-block">
          <summary>来源信息 · {platformOf(a)}</summary>
          {similar && <p>{o?.funding}</p>}
          <p>{o?.source_checked_at?"上次检查 "+new Date(o.source_checked_at).toLocaleString("zh-CN"):"暂无检查记录"}{o?.detail_fetched?" · 已获取原文":""}</p>
          {!!(o?.also_platforms || a.also_platforms)?.length && <p>其他来源 · {(o?.also_platforms || a.also_platforms)?.join("、")}</p>}
          {o?.evidence_quote && <blockquote>{o.evidence_quote}</blockquote>}
          <button onClick={()=>leave(sources)}>查看来源</button>
          <p>看板归属 · {a.track_reason||"待确认"}</p>
          <Assign item={a} close={close}/>
        </details>
        <details className="sheet-block">
          <summary>推荐依据与反馈</summary>
          <p>{reasons.length?"偏好匹配 · "+reasons.join(" · "):"没有额外的偏好匹配"}</p>
          {o?.fit_reason && <p>{o.fit_reason}</p>}
          <p>{(a.match_reasons || o?.match_reasons)?.join(" · ")}</p>
          <p>调整「{org}」在{job?"就业":"科研"}版的推荐顺序，再点可撤销。</p>
          <div className="pref-chips"><button aria-pressed={vote===1} onClick={()=>rate(1)}><ArrowUp size={14}/>优先推荐</button><button aria-pressed={vote===-1} onClick={()=>rate(-1)}><ArrowDown size={14}/>减少推荐</button></div>
        </details>
        <button className="sheet-hide" onClick={()=>leave(()=>{if(window.confirm("隐藏后将不再出现在看板和申请列表中，继续吗？"))void write("hidden")})}><EyeOff size={15}/>隐藏这条机会</button>
      </div>
      <footer>
        {message && <small role="status">{message}</small>}
        <select aria-label="申请进度" value={status} disabled={pending} onChange={e=>void write(e.target.value as typeof status)}>
          <option value="new">未标记</option><option value="saved">已收藏</option><option value="preparing">准备中</option><option value="applied">已投递</option>
        </select>
        {status==="new" && <button className="btn" disabled={pending} onClick={()=>void write("saved")}>收藏</button>}
        {url!=="#" && <a href={url} className="btn primary" target="_blank" rel="noopener noreferrer">查看官网 <ArrowUpRight size={16}/></a>}
      </footer>
    </div>
  </dialog>
}
