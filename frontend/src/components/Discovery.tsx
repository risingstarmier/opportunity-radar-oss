import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, RefreshCw } from "lucide-react";
import type { BriefingArticle } from "../types";

// Keep the existing relevance order within each source, then spread repeats out.
function diversify(items: BriefingArticle[]) {
  const seen = new Map<string, number>();
  return items.map((item,index)=>{
    const org = (item.opportunity?.institution || item.platform || item.source).trim().toLowerCase();
    const repeats = seen.get(org) || 0;
    seen.set(org,repeats+1);
    return {item,rank:index+Math.min(4,repeats*2)};
  }).sort((a,b)=>a.rank-b.rank).map(row=>row.item);
}

export function useDiscovery(items: BriefingArticle[], size:number, recommend:boolean, active=true, focus?:number|null) {
  const sorted = recommend ? diversify(items) : items;
  const key = [size, recommend,...sorted.map(a=>a.id)].join(",");
  const [cursor,setCursor] = useState({key,index:0});
  const count = Math.ceil(sorted.length / size);
  const index = cursor.key===key ? cursor.index : 0;
  const ref = useRef<HTMLDivElement>(null);
  const [pull,setPull] = useState(0);
  const change = (n:number,scroll=true) => {
    setCursor({key,index:(n+count)%count});
    if(scroll) requestAnimationFrame(()=>{
      const el=ref.current;
      if(el && el.getBoundingClientRect().top<100) el.scrollIntoView({block:"start"});
    });
  };
  useEffect(()=>{
    const pos = focus == null ? -1 : sorted.findIndex(a=>a.id===focus);
    setCursor({key,index:pos<0 ? 0 : Math.floor(pos/size)});
  },[key,focus]);
  useEffect(()=>{
    if(!active || !recommend || count<2) return;
    let start:Touch|undefined, distance=0;
    function cancel(){start=undefined;distance=0;setPull(0)}
    function begin(e:TouchEvent){
      cancel();
      if(window.scrollY>1 || !ref.current?.getClientRects().length || e.touches.length!==1 ||
        document.querySelector('[role="dialog"],.drawer-backdrop,.modal-backdrop') ||
        (e.target as Element).closest("input,textarea,select,details,.topbar")) return;
      start=e.touches[0];
    }
    function move(e:TouchEvent){
      if(!start) return;
      const dy=e.touches[0].clientY-start.clientY;
      if(e.touches.length!==1 || dy<0 || Math.abs(e.touches[0].clientX-start.clientX)>28) return cancel();
      if(dy>8 && e.cancelable) e.preventDefault();
      distance=dy;
      setPull(Math.min(100,dy));
    }
    function end(){if(distance>=78) change(index+1);cancel()}
    window.addEventListener("touchstart",begin,{passive:true});
    window.addEventListener("touchmove",move,{passive:false});
    window.addEventListener("touchend",end);
    window.addEventListener("touchcancel",cancel);
    return ()=>{
      window.removeEventListener("touchstart",begin);
      window.removeEventListener("touchmove",move);
      window.removeEventListener("touchend",end);
      window.removeEventListener("touchcancel",cancel);
    };
  },[active,recommend,count,index,key]);
  const controls = (bottom=false)=>count>1 && <div className="batch-row" ref={bottom?undefined:ref}>
    {!bottom && pull>8 && <div className="pull-hint">{pull>=78?"松开换一组":"下拉换一组"}</div>}
    <span aria-live={bottom?"off":"polite"}>{recommend?"推荐":"结果"} {index*size+1}–{Math.min(items.length,(index+1)*size)} / {items.length}</span>
    <button type="button" aria-label="上一组" disabled={!index} onClick={()=>change(index-1)}><ChevronLeft size={16}/></button>
    <select aria-label="选择分组" value={index} onChange={e=>change(Number(e.target.value))}>
      {Array.from({length:count},(_,i)=><option key={i} value={i}>{i+1} / {count}</option>)}
    </select>
    <button type="button" disabled={!recommend && index===count-1} onClick={()=>change(index+1)}>
      {recommend?<RefreshCw size={14}/>:<ChevronRight size={15}/>}{recommend?(index===count-1?"从头看":"换一组"):"下一组"}
    </button>
  </div>;
  return {sorted,rows: sorted.slice(index*size,(index+1)*size),controls};
}
