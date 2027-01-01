import type { BriefingArticle as Item } from "../types";
import type { BoardMode as Mode } from "../components/BoardHeader";
import { aliasInText, allowed, parseSmartQuery } from "./smartSearch";
import { stageKind, workKind, aliases } from "./searchPolicy";
import { formatDeadline } from "./opportunity";

export type Choices = { topics:string[]; words:string; place:string; learn:boolean; votes: Record<string,number> };
export const topicMap:Record<Mode,Record<string,RegExp>>={
  research:{"博士":/博士(?!后)|\bphd\b/i,"硕士":/硕士|master/i,"暑研":/暑研|暑期科研|summer.intern/i,"科研岗位":/研究员|博士后|postdoc|research scientist|科研岗位/i,"学术会议":/会议|conference/i,"奖学金":/奖学金|奖助学金|全奖|scholarship/i},
  employment:{"实习":/实习|intern/i,"全职":/全职|full[ -]?time/i,"校招":/校招|应届|new grad/i,"远程":/远程|remote/i,"开源项目":/开源|open source|gsoc/i,"创业":/创业|孵化器|founder/i}
};
export const orgOf=(a:Item)=>(a.card?.org ?? a.opportunity?.institution?.trim()) || a.platform || a.source;
const split=(s:string)=>s.toLowerCase().split(/[,，、;；\n]+/).map(x=>x.trim()).filter(Boolean);

// Learn only from explicit activity, using a board-local vocabulary. Never transmit preferences.
const ignore = new Set("the and for with university phd position positions postdoc postdoctoral intern internship research senior staff member engineer software technical engineering jobs work summer staff fellow internship role remote hybrid international associate manager conference workshop program team tech lead development department 2027".split(" "));
function terms(a: Item) {
  const text = [a.title.split(" — ")[0], a.card ? "" : a.zh_title].join(" ").toLowerCase();
  const words = text.match(/[a-z][a-z0-9+#]{2,}|[\u4e00-\u9fff]+/g) || [];
  return new Set(words.flatMap(w => {
    if (ignore.has(w)) return [];
    if (/^[a-z]/.test(w)) return [w];
    return Array.from({length:w.length-1}, (_,i) => w.slice(i,i+2)).filter(k => !/研究|招聘|实习|博士|工程|程师|岗位/.test(k));
  }));
}

const directoryLast = (a:Item,b:Item) => Number(!!a.card?.directory) - Number(!!b.card?.directory);

export function personalize(list:Item[],mode:Mode,c:Choices,history=list) {
  const reasons = new Map<number,string[]>();
  if (!(c.learn || c.topics.length || c.words || c.place || Object.keys(c.votes).length)) {
    // Put confirmed vacancies ahead of mixed research and employment feeds on first use.
    const priority = (a:Item) => Number(mode==="employment" && a.track==="employment");
    return {items:[...list].sort((a,b)=>directoryLast(a,b)||priority(b)-priority(a)),reasons};
  }
  const freq = new Map<string,number>(), signals = new Map<string,number>();
  const weights:Record<string,number> = {saved:1,preparing:2,applied:3};
  const activity = (a:Item) => weights[a.opportunity?.user_status || a.user_status || "new"] || 0;
  if (c.learn) for (const a of history) {
    if (a.track && a.track !== mode) continue;
    for (const term of terms(a)) {
      freq.set(term,(freq.get(term)||0)+1);
      if (activity(a)) signals.set(term,(signals.get(term)||0)+activity(a));
    }
  }
  const words = [...new Set(split(c.words))].map(word => ({word, query:parseSmartQuery(word)}));
  const places = split(c.place).map(place => ({place, values:[place,...(aliases[place]||[])]}));
  const rows = list.map((a,index) => {
    const o=a.opportunity, title=[a.title,a.zh_title,o?.zh_title].join(" ").toLowerCase();
    const text=[title,orgOf(a),o?.subfield_label,...(a.tags||[])].join(" ").toLowerCase();
    const why:string[]=[];
    const stage=stageKind(title,o?.category||a.type||"",o?.employment?.kind);
    const topics=c.topics.filter(t=>{
      if(t==="博士" || t==="实习") return stage===t || (t==="博士" && !!a.card?.categories?.includes("phd"));
      if(t==="远程") return workKind(a)==="远程";
      if(t==="全职" && stage==="实习") return false;
      if(mode==="employment" && a.track==="employment" && t==="创业") return false;
      if(t==="硕士" && stage) return !!a.card?.categories?.includes("master");
      return topicMap[mode][t]?.test([title,o?.category_label,o?.funding,o?.employment?.kind].join(" "));
    });
    let score=Math.min(3,topics.length)*5;
    if(topics.length) why.push(topics.join("、"));
    // A negation is never a positive interest. Require the same stage, place
    // and work constraints as search before awarding a multi-concept match.
    const hits:string[]=[];
    let best=0;
    let excluded=false;
    for (const {word,query} of words) {
      if (query.excludeTerms.length || query.excludedFacets.length) {
        if (!allowed(a,{...query,clauses:[],onlyOpen:false})) excluded=true;
      }
      if (!allowed(a,query)) continue;
      const terms=query.clauses.filter(cl=>!cl.facet);
      const matches=(zone:string)=>terms.length>0 && terms.every(cl=>cl.aliases.some(al=>aliasInText(al,zone)));
      const value=aliasInText(word,title) || matches(title) ? 14 :
        aliasInText(word,text) || matches(text) ? 9 :
        !terms.length && query.clauses.length ? 6 : 0;
      if (value) { hits.push(word); best=Math.max(best,value); }
    }
    if(excluded) {
      score-=36;
      why.push("与排除偏好冲突");
    } else if(hits.length) {
      score+=best+Math.min(hits.length-1,3);
      why.push(hits.join("、"));
    }
    const region=places.find(p=>p.values.some(v=>aliasInText(v.toLowerCase(),o?.location?.toLowerCase()||"")));
    if(region){score+=6;why.push(region.place)}
    if(c.learn && signals.size) {
      let learned=0;
      let strongest=0, evidence="";

      for(const term of terms(a)) {
        const n=(signals.get(term)||0)-activity(a);
        if(n>0) {
          const weight=Math.log1p(n)*Math.log((history.length+1)/(freq.get(term)!+1));
          if (weight>strongest) { strongest=weight; evidence=term; }
          learned+=weight;
        }
      }
      if(learned>0.5 && evidence){score+=8*learned/(4+learned);why.push("与收藏或申请相近 · "+evidence)}
    }
    const vote=c.votes[orgOf(a)];
    if(vote===1 || vote===-1){score+=vote*26;why.push(vote>0?"优先机构":"已减少该机构")}
    if(formatDeadline(o?.deadline).tone==="expired"){score-=110;why.push("已截止，降低排序")}
    reasons.set(a.id,why);
    return {a,index,score};
  });
  return {items:rows.sort((x,y)=>directoryLast(x.a,y.a)||y.score-x.score||x.index-y.index).map(row=>row.a),reasons};
}
