import { useEffect } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Newspaper,
  Plus,
  RefreshCw,
  Rss,
  Send,
  Sparkles,
  X,
} from "lucide-react";
import { api } from "../api";
import type { DailyReportSourceRec } from "../types";
import { HelpTip } from "./HelpTip";

interface Props {
  open: boolean;
  onSelectOpportunity: (id: number) => void;
  onClose: () => void;
  onToast: (msg: string) => void;
}

export function DailyReportDrawer({ open, onSelectOpportunity, onClose, onToast }: Props) {
  const qc = useQueryClient();
  const reportsQ = useQuery({
    queryKey: ["daily-reports"],
    queryFn: api.dailyReports,
    enabled: open,
  });

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const genMut = useMutation({
    mutationFn: (push: boolean) => api.generateDailyReport({ use_llm: true, push }),
    onSuccess: (rep, pushed) => {
      onToast(
        pushed
          ? rep.push_result?.ok
            ? "今日简报已生成并发送"
            : `简报已生成（发送未配置或失败：${rep.push_result?.message || "请先在设置配置推送通道"}）`
          : `已生成最新${rep.mode === "ai" ? " AI " : "规则"}简报`,
      );
      void qc.invalidateQueries({ queryKey: ["daily-reports"] });
    },
    onError: (e: Error) => onToast(e.message),
  });

  const addRecMut = useMutation({
    mutationFn: async (rec: DailyReportSourceRec) => {
      await api.createSource({
        slug: rec.slug,
        name: rec.name,
        platform: rec.platform,
        source_type: rec.source_type,
        url: rec.url,
        config: rec.config,
      });
      await api.syncSource(rec.slug);
      return rec;
    },
    onSuccess: (rec) => {
      onToast(`已加入推荐来源「${rec.name}」并同步完成`);
      void qc.invalidateQueries({ queryKey: ["sources"] });
      void qc.invalidateQueries({ queryKey: ["briefing"] });
      void qc.invalidateQueries({ queryKey: ["daily-reports"] });
    },
    onError: (e: Error) => onToast(e.message),
  });

  if (!open) return null;
  const rep = reportsQ.data?.latest ?? null;

  return (
    <div className="drawer-backdrop" onClick={onClose} role="dialog" aria-modal="true">
      <aside className="drawer-panel detail-drawer" onClick={(e) => e.stopPropagation()}>
        <div className="row-between" style={{ marginBottom: 14, gap: 8, flexWrap: "wrap" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span className="advisor-badge">
              <Newspaper size={12} /> 每日简报
            </span>
            <HelpTip title="简报" items={[{ text: "生成简报会使用当前的机会记录。要查看最新结果，请先更新来源。" }]} />
            {rep && (
              <span className="chip">{rep.mode === "ai" ? "模型摘要" : "本地摘要"} · {rep.date}</span>
            )}
          </div>
          <button type="button" className="btn sm" onClick={onClose}>
            <X size={14} /> 关闭
          </button>
        </div>

        <div style={{ display: "flex", gap: 7, flexWrap: "wrap", marginBottom: 14 }}>
          <button
            type="button"
            className="btn sm primary"
            disabled={genMut.isPending}
            onClick={() => genMut.mutate(false)}
          >
            <RefreshCw size={12} className={genMut.isPending ? "spin" : ""} />
            {genMut.isPending ? "正在生成…" : rep ? "重新生成" : "生成简报"}
          </button>
          <button
            type="button"
            className="btn sm"
            disabled={genMut.isPending}
            onClick={() => genMut.mutate(true)}
          >
            <Send size={12} /> 生成并发送
          </button>
          <a className="btn sm" href="/reports/daily.xml" target="_blank" rel="noreferrer">
            <Rss size={12} /> 订阅简报 RSS
          </a>
        </div>

        {!rep ? (
          <div className="editorial-sheet muted" style={{ textAlign: "center" }}>
            <p style={{ margin: "0 0 10px" }}>
              生成简报后，可以在这里查看重点项目、临近的截止日期和来源更新情况。
            </p>
          </div>
        ) : (
          <div className="ai-setup-stack">
            <div className="digest-lead-box" style={{ marginBottom: 0 }}>
              <div className="digest-label">{rep.headline}</div>
              <div className="digest-lead-text" style={{ fontWeight: 500, fontSize: 13.5 }}>
                {rep.summary}
              </div>
            </div>

            <div className="health-kpi-grid">
              <div className="health-kpi">
                <span>机会</span>
                <strong>{rep.stats.total} 条</strong>
              </div>
              <div className="health-kpi">
                <span>明确全奖</span>
                <strong style={{ color: "var(--ok)" }}>{rep.stats.full_funded} 条</strong>
              </div>
              <div className="health-kpi">
                <span>热门</span>
                <strong style={{ color: "var(--danger)" }}>{rep.stats.hot} 条</strong>
              </div>
              <div className="health-kpi">
                <span>14 天内截止</span>
                <strong style={{ color: "var(--warn)" }}>{rep.stats.urgent} 条</strong>
              </div>
            </div>

            {/* Top 5 Picks */}
            <div>
              <div className="field-label" style={{ marginBottom: 8 }}>
                <Sparkles size={12} style={{ verticalAlign: "-1px", marginRight: 4 }} />
                重点关注（{rep.top_picks.length}）
              </div>
              <div className="advisor-top5-list">
                {rep.top_picks.map((p, idx) => (
                  <button
                    key={p.id}
                    type="button"
                    className="advisor-pick-row"
                    onClick={() => {
                      onClose();
                      onSelectOpportunity(p.id);
                    }}
                  >
                    <span className={`rank-medal rank-${idx + 1}`}>{idx + 1}</span>
                    <div className="advisor-pick-body">
                      <div className="advisor-pick-top">
                        <strong>{p.title}</strong>
                      </div>
                      <div className="advisor-pick-meta">
                        <span>{p.subfield_label}</span>
                        <span>· {p.location}</span>
                        <span>· 截止 {p.deadline}</span>
                        <span>· 匹配 {p.match_score} 分</span>
                      </div>
                    </div>
                    <ArrowUpRight size={14} className="advisor-pick-arrow" />
                  </button>
                ))}
              </div>
            </div>

            {/* Source Health Audit */}
            <div className="ai-step2-box">
              <div className="field-label" style={{ marginBottom: 6 }}>
                来源组合评估（健康 {rep.source_audit.healthy} / {rep.source_audit.total_active}，报错 {rep.source_audit.errored}）
              </div>
              {rep.source_audit.top_performers.length > 0 && (
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 8 }}>
                  {rep.source_audit.top_performers.map((tp) => (
                    <span key={tp.slug} className="chip ok">
                      <CheckCircle2 size={10} /> {tp.platform}（{tp.valid}条 / 高匹配{tp.high_fit}）
                    </span>
                  ))}
                </div>
              )}
              {rep.source_audit.needs_attention.length > 0 ? (
                <div className="list" style={{ gap: 5 }}>
                  {rep.source_audit.needs_attention.map((na) => (
                    <div key={na.slug} className="source-health-tip">
                      <AlertTriangle size={11} style={{ verticalAlign: "-1px", marginRight: 4 }} />
                      <strong>{na.name}</strong>：{na.issue}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="muted" style={{ fontSize: 12 }}>全部活跃来源均运行健康，无报错与空源。</div>
              )}
            </div>

            {/* Proactive Recommended New Sources */}
            {rep.recommended_sources.length > 0 && (
              <div className="ai-step2-box">
                <div className="field-label" style={{ marginBottom: 8 }}>
                  为你推荐补充的优质官方来源（1 键加入并同步）
                </div>
                <div className="list" style={{ gap: 8 }}>
                  {rep.recommended_sources.map((rec) => (
                    <div key={rec.slug} className="backup-row">
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <div style={{ fontWeight: 700, fontSize: 12.5 }}>{rec.name}</div>
                        <div className="muted" style={{ fontSize: 11.5 }}>{rec.reason}</div>
                      </div>
                      <button
                        type="button"
                        className="btn sm primary"
                        disabled={addRecMut.isPending}
                        onClick={() => addRecMut.mutate(rec)}
                      >
                        <Plus size={11} /> 加入
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </aside>
    </div>
  );
}
