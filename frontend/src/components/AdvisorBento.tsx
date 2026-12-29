import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowUpRight,
  ChevronDown,
  ChevronUp,
  Sparkles,
} from "lucide-react";
import { api } from "../api";
import type { AdvisorDigest } from "../types";
import { HelpTip } from "./HelpTip";

interface Props {
  advisor?: AdvisorDigest;
  hasApiKey?: boolean;
  onSelectOpportunity: (id: number) => void;
  onOpenSettings?: (tab: "llm" | "voice" | "notify" | "mobile" | "integrations" | "health" | "profile") => void;
  onToast: (msg: string) => void;
}

export function AdvisorBento({
  advisor,
  hasApiKey = false,
  onSelectOpportunity,
  onOpenSettings,
  onToast,
}: Props) {
  const qc = useQueryClient();
  const [collapsed, setCollapsed] = useState(true);

  const refreshMut = useMutation({
    mutationFn: api.refreshAdvisor,
    onSuccess: (res) => {
      setCollapsed(false);
      onToast(
        res.mode === "ai"
          ? "分析完成"
          : "推荐已更新",
      );
      void qc.invalidateQueries({ queryKey: ["briefing"] });
    },
    onError: (e: Error) => onToast(`分析失败：${e.message}`),
  });

  if (!advisor || advisor.top5_picks.length === 0) return null;

  return (
    <section className="apple-card advisor-bento fade-in">
      <div className="row-between" style={{ gap: 12, flexWrap: "wrap" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <span className="advisor-badge">
            <Sparkles size={12} /> {advisor.mode === "ai" ? "模型分析" : "按偏好排序"}
          </span>
          <h2 className="advisor-headline">你可能感兴趣</h2>
          <HelpTip title="排序依据" items={[{ text: "排序会参考申请阶段、资助偏好和关键词。分数不代表录取概率。" }]} />
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <button
            type="button"
            className="btn sm"
            style={{display: hasApiKey ? undefined : "none"}}
            disabled={refreshMut.isPending}
            onClick={() => {
              if (!hasApiKey) {
                onOpenSettings?.("llm");
                return;
              }
              refreshMut.mutate();
            }}
          >
            <Sparkles size={12} className={refreshMut.isPending ? "spin" : ""} />
            {refreshMut.isPending
              ? "分析中…"
              : hasApiKey
                ? "分析申请条件"
                : "设置模型"}
          </button>
          <button
            type="button"
            className="apple-ghost-btn"
            aria-label={collapsed ? "展开推荐" : "收起推荐"}
            aria-expanded={!collapsed}
            style={{width: "auto", padding: "0 8px"}}
            onClick={() => setCollapsed((v) => !v)}
          >
            {collapsed ? "展开推荐" : "收起"}
            {collapsed ? <ChevronDown size={14} /> : <ChevronUp size={14} />}
          </button>
        </div>
      </div>

      {!collapsed && (
        <div className="advisor-bento-grid" style={advisor.mode === "ai" ? undefined : {display: "block"}}>
          {advisor.mode === "ai" && (
            <div className="advisor-summary-pane">
              <p className="advisor-summary-text">{advisor.summary}</p>
              {(advisor.strategy_tips.length > 0 || advisor.watchouts.length > 0) && (
                <details className="advisor-list-block">
                  <summary>申请建议与待核实事项</summary>
                  <ul className="advisor-tips">
                    {[...advisor.strategy_tips, ...advisor.watchouts].map((text, i) =>
                      <li key={i}>{text}</li>)}
                  </ul>
                </details>
              )}
            </div>
          )}

          {/* Right: Personalized Top 5 Picks */}
          <div className="advisor-top5-pane">
            <div className="advisor-top5-list">
              {advisor.top5_picks.map((pick) => (
                <button
                  key={pick.id}
                  type="button"
                  className="advisor-pick-row"
                  onClick={() => onSelectOpportunity(pick.id)}
                >
                  <span className={`rank-medal rank-${pick.rank}`}>{pick.rank}</span>
                  <div className="advisor-pick-body">
                    <div className="advisor-pick-top">
                      <strong>{pick.title}</strong>

                    </div>
                    <div className="advisor-pick-why">{pick.why_for_you}</div>
                    <div className="advisor-pick-meta">
                      <span>{pick.location}</span>
                      <span>· 截止 {pick.deadline}</span>
                      <span>· 匹配 {pick.match_score} 分</span>
                    </div>
                  </div>
                  <ArrowUpRight size={14} className="advisor-pick-arrow" />
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
