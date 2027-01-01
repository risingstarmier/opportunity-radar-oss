import type { BriefingArticle } from "../types";

export function CardOriginal({item}: {item: BriefingArticle}) {
  const {card, summary, title, opportunity} = item;
  const headline = card?.headline || card?.title;
  // The detail header already prints the source title as "原题 ·" under a
  // keyword headline; do not print the same original a second time here.
  const originalShownAbove = Boolean(card?.headline_kind === "关键词提炼" && headline && headline !== title);
  if (!summary && !card?.excerpt && (originalShownAbove || title === (card?.title ?? item.zh_title))) return null;
  return <details key={item.id} className="sheet-block" style={{overflowWrap:"anywhere"}}>
    <summary>{card?.excerpt ? "查看原文与机译（供核对）" : "查看原文"}</summary>
    {!originalShownAbove && <p lang="und"><strong>{title}</strong></p>}
    {card?.excerpt && <p>摘录机译（仅供参考） · {card.excerpt}</p>}
    {summary && <p style={{whiteSpace:"pre-line"}}>{summary}</p>}
    {card && opportunity && <p>{[opportunity.location,opportunity.eligibility,opportunity.funding]
      .filter((v,i) => v && v !== [card.location,card.eligibility,card.funding][i]).join(" · ")}</p>}
  </details>;
}
