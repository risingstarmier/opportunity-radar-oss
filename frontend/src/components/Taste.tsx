import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { ArrowLeft, ArrowRight, Briefcase, Check, GraduationCap, X } from "lucide-react";
import type { BoardMode as Mode } from "./BoardHeader";

import { topicMap, type Choices } from "../lib/recommendations";
export { orgOf, personalize } from "../lib/recommendations";
const blank = ():Choices=>({topics:[],words:"",place:"",learn:false,votes:{}});
const key = "or-beta3-preferences";
function read(){
  try {
    const data=JSON.parse(localStorage.getItem(key)||"{}");
    return {research:{...blank(),...data.research} as Choices,employment:{...blank(),...data.employment} as Choices};
  } catch {return {research:blank(),employment:blank()}}
}
let prefs=read();
const listeners=new Set<()=>void>();
function subscribe(fn:()=>void){listeners.add(fn);return ()=>{listeners.delete(fn)}}
window.addEventListener("storage",e=>{if(e.key===key){prefs=read();listeners.forEach(fn=>fn())}});
export function useTaste(mode:Mode){
  return useSyncExternalStore(subscribe,()=>prefs[mode]);
}
export function saveTaste(mode:Mode,value:Choices){
  prefs={...prefs,[mode]:value};
  try {localStorage.setItem(key,JSON.stringify(prefs))} catch {}
  listeners.forEach(fn=>fn());
}
export function Welcome({mode,welcome,empty,close,finish}:{mode:Mode;welcome:boolean;empty:boolean;close:()=>void;finish:(m:Mode)=>void}){
  const dialog=useRef<HTMLDialogElement>(null);
  const [chosen,choose]=useState(mode);
  const [first,setFirst]=useState(welcome);
  const [draft,setDraft]=useState(prefs);
  const c=draft[chosen], jobs=chosen==="employment";
  const edit=(v:Partial<Choices>)=>setDraft({...draft,[chosen]:{...c,...v}});
  useEffect(()=>{const node=dialog.current!;node.showModal();node.querySelector<HTMLElement>("h2")?.focus({preventScroll:true});return ()=>node.close()},[]);
  return <dialog ref={dialog} className={"or-welcome "+chosen} onCancel={close} aria-label="设置推荐">
    <div className="welcome-top">
      {welcome && !first?<button aria-label="返回" onClick={()=>setFirst(true)}><ArrowLeft size={18}/></button>:<span>{welcome?"机会雷达":"推荐偏好"}</span>}
      <button onClick={close} aria-label="关闭">{welcome?"稍后再说":<X size={18}/>}</button>
    </div>
    {first?<div className="welcome-body">
      <h2 tabIndex={-1}>你想先看哪类机会？</h2>
      <p>随时切换看板，收藏和申请进度两边共享。</p>
      {(["research","employment"] as const).map(m=>{
        const job=m==="employment", Icon=job?Briefcase:GraduationCap;
        return <button key={m} className={"choose-mode "+m} aria-pressed={chosen===m} onClick={()=>choose(m)}>
          <Icon size={26}/><span><strong>{job?"就业":"科研"}</strong><small>{job?"实习、招聘、开源项目与创业":"学位、暑研、学术会议与科研岗位"}</small></span>
          {chosen===m && <Check size={18}/>}
        </button>
      })}
    </div>:<div className="welcome-body">
      <h2 tabIndex={-1}>{jobs?"就业":"科研"} · 想优先看什么？</h2>
      <p>可多选。其他机会仍然保留。</p>
      <div className="pref-chips">{Object.keys(topicMap[chosen]).map(t=>
        <button key={t} aria-pressed={c.topics.includes(t)} onClick={()=>edit({topics:c.topics.includes(t)?c.topics.filter(v=>v!==t):[...c.topics,t]})}>{t}</button>)}</div>
      <label>关键词<input value={c.words} placeholder={jobs?"例如 产品设计，Python":"例如 天文，机器学习"} onChange={e=>edit({words:e.target.value})}/></label>
      <label>城市或地区<input value={c.place} placeholder="多个地点用逗号分开" onChange={e=>edit({place:e.target.value})}/></label>
      <label className="pref-learn"><input type="checkbox" checked={c.learn} onChange={e=>edit({learn:e.target.checked})}/>根据收藏和申请，推荐相近方向</label>
      {Object.keys(c.votes).length>0 && <details><summary>机构偏好 · {Object.keys(c.votes).length}</summary>
        {Object.entries(c.votes).map(([org,v])=><button key={org} className="vote-reset" onClick={()=>{const votes={...c.votes};delete votes[org];edit({votes})}}>{org} · {v>0?"优先":"减少"} ×</button>)}</details>}
      <p>偏好只保存在当前浏览器。清空后保存可恢复默认排序。</p>
    </div>}
    <footer>
      {!first && <button className="source-link" onClick={()=>edit(blank())}>清空偏好</button>}
      <button className="btn primary" onClick={()=>{
        if(first) return setFirst(false);
        saveTaste(chosen,c);finish(chosen);
      }}>{first?"继续":empty?"选择来源":welcome?"进入看板":"保存偏好"} <ArrowRight size={16}/></button>
    </footer>
  </dialog>
}
