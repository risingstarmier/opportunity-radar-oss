import { RadarActivity, useSyncStatus } from "./RadarActivity";
import type { BriefingArticle } from "../types";
import { parseSmartQuery } from "../lib/smartSearch";
import { useState } from "react";
import { Welcome, useTaste } from "./Taste";
import { Briefcase, GraduationCap, Plus, Radio, RefreshCw } from "lucide-react";
import type { ReactNode } from "react";

export type BoardMode = "research" | "employment";

interface HeaderProps {
  mode: BoardMode;
  onChange: (mode: BoardMode) => void;
  onSources: () => void;
  onAdd?: () => void;
  items:BriefingArticle[];
  query:string;
  setQuery:(value:string)=>void;
  count: number;
  search: ReactNode;
}

export function BoardHeader({mode, onChange, onSources, onAdd, items, query, setQuery, count, search}: HeaderProps) {
  const sync = useSyncStatus();
  const busy=sync.busy;
  const onRefresh=()=>sync.start.mutate(false);
  const parsed=query.trim()?parseSmartQuery(query):null;
  const filters=parsed ? [...parsed.clauses.map(c=>c.label),...parsed.excludedFacets.map(t=>"排除 "+t),...(parsed.onlyOpen?["未截止"]:[])] : [];
  const [edit,setEdit]=useState(false);
  const taste=useTaste(mode);
  const jobs = mode === "employment";
  return (
    <>
        {edit && <Welcome mode={mode} welcome={false} empty={false} close={()=>setEdit(false)} finish={()=>setEdit(false)}/>}
    <section className={`radar-cover ${mode}`}>
      <div className="radar-sky" aria-hidden="true">
        {jobs ? <svg viewBox="0 0 620 340" fill="none">
          <defs>
            <linearGradient id="silk" x1="0" y1="1" x2="1" y2="0">
              <stop stopColor="#658aff" stopOpacity="0" />
              <stop offset=".42" stopColor="#9ddbff" />
              <stop offset=".7" stopColor="#e9dfff" />
              <stop offset="1" stopColor="#bf8aff" />
            </linearGradient>
          </defs>
          {Array.from({length:48},(_,n)=>
            <path key={n} stroke="url(#silk)" strokeWidth={n%12===0?1.8:.8}
              opacity={.32+n/95}
              d={`M -30 ${200+n*4} C 160 ${440-n*7} 200 ${-38+n*8} 335 ${155+n*2} S 495 ${350-n*8} 670 ${-32+n*3}`} />)}
        </svg> : <svg viewBox="0 0 620 340" fill="none">
          <defs>
            <radialGradient id="orb" cx=".28" cy=".19" r=".82">
              <stop stopColor="#fff" />
              <stop offset=".28" stopColor="var(--orb-light)" />
              <stop offset=".72" stopColor="var(--orb-core)" />
              <stop offset="1" stopColor="#112665" />
            </radialGradient>
            <linearGradient id="orbit" x1="0" x2="1" y1=".5" y2=".5">
              <stop stopColor="white" stopOpacity="0"/>
              <stop offset=".56" stopColor="white" stopOpacity=".82"/>
              <stop offset="1" stopColor="white" stopOpacity=".07"/>
            </linearGradient>
          </defs>
          <g transform="translate(365 176) rotate(-27)" stroke="url(#orbit)">
            {[0,1,2,3,4].map(n => <ellipse key={n} rx={188+n*39} ry={46+n*25} strokeOpacity={1-n*.16} />)}
            <circle r="104" fill="url(#orb)" stroke="#ffffffaa" />
            <path d="M-188 0 A188 46 0 0 0 188 0" strokeWidth="2"/>
            <path d="M-227 0 A227 71 0 0 0 227 0" strokeOpacity=".6" />
            <circle cx="134" cy="32" r="7" fill="#fff"/>
            <circle cx="-168" cy="-52" r="5" fill="#a6fbff"/>
            <circle cx="205" cy="-75" r="3" fill="#fff"/>
          </g>
        </svg>}
      </div>
      <div className="radar-row">
        <div className="radar-switch" role="group" aria-label="看板版本">
          <button type="button" aria-pressed={!jobs} onClick={() => onChange("research")}>
            <GraduationCap size={16} />科研版
          </button>
          <button type="button" aria-pressed={jobs} onClick={() => onChange("employment")}>
            <Briefcase size={15} />就业版
          </button>
        </div>
        <div className="radar-actions">
          <button type="button" onClick={onSources}><Radio size={16} />管理来源</button>
          {onAdd && <button type="button" onClick={onAdd}><Plus size={16} />添加机会</button>}
          {sync.local && <button type="button" disabled={busy || sync.state.data?.paused} onClick={onRefresh}>
            <RefreshCw size={15} className={busy ? "spin" : ""}/>{busy ? "同步中…" : sync.state.data?.paused?"已暂停":"同步来源"}
          </button>}
        </div>
      </div>
      <div className="radar-title">
        <h1>{jobs ? "就业机会" : "科研机会"}</h1>
        <span>{count} 条</span>
        <button className="taste-edit" onClick={()=>setEdit(true)}>{taste.topics.length || taste.learn || taste.place || taste.words || Object.keys(taste.votes).length?"调整推荐":"设置推荐"}</button>

      </div>
      <div className="radar-search">{search}</div>
      {filters.length>1 && <div className="intent-tokens" aria-label="已识别条件">
        {filters.map((c,i)=><span key={i}>{c}</span>)}<button onClick={()=>setQuery("")}>清空</button>
      </div>}
    </section>
    <RadarActivity items={items} sync={sync} mode={mode}/></>
  );
}
