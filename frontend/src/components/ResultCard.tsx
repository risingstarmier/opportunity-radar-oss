import { ArrowUpRight, Bookmark, CalendarClock, Check, MapPin } from "lucide-react";
import type { BriefingArticle } from "../types";
import { formatDeadline, platformOf, safeExternalHref } from "../lib/opportunity";

interface Props {
  art: BriefingArticle;
  job?: boolean;
  label: string;
  compact?: boolean;
  statusBusy?: boolean;
  onOpen: () => void;
  onQuickSave: (item: BriefingArticle) => void;
}

export function ResultCard({art,job,label,compact,statusBusy,onOpen,onQuickSave}:Props) {
  const {card,opportunity:o} = art;
  const deadline = formatDeadline(card?.directory ? undefined : o?.deadline);
  const status = o?.user_status || art.user_status || "new";
  const tracked = status !== "new";
  const saveLabel = status === "saved" ? "取消收藏" : tracked ? "查看申请进度" : "收藏机会";
  const title = card?.headline || card?.title || art.zh_title || art.title;
  const org = card?.org ?? o?.institution;
  const location = card?.place ?? o?.location;
  const salary = card?.pay ?? o?.employment?.salary;
  const href = safeExternalHref(o?.apply_url || art.url);
  const detail = card?.directory ? "" : job ? card?.department : card?.event || card?.condition?.split(/[；;]/,1)[0];
  const benefit = card?.directory ? "" : job ? salary : card?.aid_label;
  const mode = job && o?.employment?.work_mode;
  const locText = location || "";
  const modeExtra = mode && !locText.includes(mode) &&
    !(/远程|remote/i.test(mode) && /远程|remote/i.test(locText)) &&
    !(/现场|on-?site/i.test(mode) && /现场|on-?site/i.test(locText)) &&
    !(/混合|hybrid/i.test(mode) && /混合|hybrid/i.test(locText)) && mode;
  const context = [org && !title.startsWith(org) ? org : "", location, modeExtra].filter(Boolean);
  const project=job && ["创业","竞赛","黑客松"].includes(card?.stage||"");
  const note = art.missing?.length ? "未确认 · "+art.missing.join("、")
    : o?.source_failed ? "来源同步失败" : o?.red_flags?.[0];
  const type = card?.directory ? (job ? "招聘目录" : "项目目录") : job && card?.stage === "暑研 / 实习" ? "实习" : card?.stage || label;
  return <article className={`result-card ${job ? "emp-card" : "bento-card"} ${compact ? "compact" : ""}`}>
    <header>
      <span className="result-type">{type}</span>
      {tracked && <span className="result-stage"><Check size={12}/>{status==="saved"?"已收藏":status==="preparing"?"准备中":"已投递"}</span>}
      {o?.recent_change && <span>有更新</span>}
      <button type="button" aria-label={saveLabel} title={saveLabel} className="result-save"
        aria-pressed={tracked} disabled={statusBusy} onClick={()=>onQuickSave(art)}>
        <Bookmark size={17} fill={tracked?"currentColor":"none"}/>
      </button>
    </header>
    <h3><button type="button" className="result-open job-open" title={art.title} onClick={onOpen}>{title}</button></h3>
    {context.length>0 && <p className="result-meta"><MapPin size={13}/>{context.join(" · ")}</p>}
    <div className="result-facts">
      {benefit && <strong>{benefit}</strong>}
      {card?.directory ? <span>{job?"各岗位要求和时间见招聘页":"各项目单独开放，请在原网页核对条件"}</span> : !benefit && job && !project && <span>薪资待核实</span>}
      {detail && <span>{job?"团队 · ":card?.event?"会期 · ":""}{detail}</span>}
    </div>
    {note && <p className="result-note">{note.startsWith("原文仅")?"申请条件请核对原文":note}</p>}
    <footer>
      <span className={"result-date "+deadline.tone} title={deadline.text}><CalendarClock size={14}/>
        {card?.directory ? "日期以原文为准" : deadline.tone==="unknown" ? "截止待核实" : deadline.isoDate && deadline.days! >= 0 ? deadline.isoDate.slice(5)+" 截止" : deadline.tagText}
      </span>
      {href!=="#" && <a href={href} title={platformOf(art)} target="_blank" rel="noopener noreferrer">
        {card?.directory?"查看目录":"查看原文"}<ArrowUpRight size={15}/></a>}
    </footer>
  </article>;
}
