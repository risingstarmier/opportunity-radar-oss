import type { BriefingArticle } from "../types";

export function CardOriginal({item}: {item: BriefingArticle}) {
  const {card, summary, title, opportunity} = item;
  if (!summary && title === item.zh_title && !card?.excerpt) return null;
  return <details key={item.id} className="sheet-block" style={{overflowWrap:"anywhere"}}>
    <summary>{card && card.kind !== "原文" ? card.kind+" · " : ""}{card?.excerpt ? "查看原文与机译" : "查看原文"}</summary>
    <p lang="und"><strong>{title}</strong></p>
    {card?.excerpt && <p>摘录机译（仅供参考） · {card.excerpt}</p>}
    {summary && <p style={{whiteSpace:"pre-line"}}>{summary}</p>}
    {card && opportunity && <p>{[opportunity.location,opportunity.eligibility,opportunity.funding]
      .filter((v,i) => v && v !== [card.location,card.eligibility,card.funding][i]).join(" · ")}</p>}
  </details>;
}
