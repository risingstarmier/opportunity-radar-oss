import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArchiveRestore,
  CheckCircle2,
  Database,
  ExternalLink,
  HardDriveDownload,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Wrench,
} from "lucide-react";
import { api } from "../api";
import { HelpTip } from "./HelpTip";

interface Props {
  onToast: (msg: string) => void;
}

function fmtIso(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function SystemHealthPanel({ onToast }: Props) {
  const qc = useQueryClient();
  const healthQ = useQuery({ queryKey: ["system-health"], queryFn: api.systemHealth });
  const [preserveSecrets, setPreserveSecrets] = useState(true);
  const [confirmScope, setConfirmScope] = useState<null | "reset_opportunities" | "factory_reset">(null);
  const [lastBanner, setLastBanner] = useState<{ ok: boolean; msg: string } | null>(null);

  const invalidateAll = () => {
    void qc.invalidateQueries({ queryKey: ["system-health"] });
    void qc.invalidateQueries({ queryKey: ["briefing"] });
    void qc.invalidateQueries({ queryKey: ["sources"] });
    void qc.invalidateQueries({ queryKey: ["source-packs"] });
    void qc.invalidateQueries({ queryKey: ["settings"] });
    void qc.invalidateQueries({ queryKey: ["external-links"] });
    void qc.invalidateQueries({ queryKey: ["memory"] });
  };

  const healMut = useMutation({
    mutationFn: () => api.systemRepair({ remove_offtopic_sources: true, resync_errored: true }),
    onSuccess: (res) => {
      setLastBanner({ ok: res.ok, msg: res.message });
      onToast(res.message);
      invalidateAll();
    },
    onError: (e: Error) => {
      setLastBanner({ ok: false, msg: e.message });
      onToast(e.message);
    },
  });

  const backupMut = useMutation({
    mutationFn: () => api.systemBackup("manual"),
    onSuccess: (res) => {
      setLastBanner({ ok: res.ok, msg: res.message });
      onToast(res.message);
      void qc.invalidateQueries({ queryKey: ["system-health"] });
    },
    onError: (e: Error) => onToast(e.message),
  });

  const restoreMut = useMutation({
    mutationFn: (filename: string) => api.systemRestore(filename),
    onSuccess: (res) => {
      setLastBanner({ ok: res.ok, msg: res.message });
      onToast(res.message);
      invalidateAll();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const resetMut = useMutation({
    mutationFn: (scope: "clean_noise" | "reset_opportunities" | "factory_reset") =>
      api.systemReset({ scope, preserve_secrets: preserveSecrets }),
    onSuccess: (res) => {
      setConfirmScope(null);
      setLastBanner({ ok: res.ok, msg: res.message });
      onToast(res.message);
      invalidateAll();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const repairOneMut = useMutation({
    mutationFn: ({ slug, fallback }: { slug: string; fallback: boolean }) =>
      api.repairSource(slug, fallback),
    onSuccess: (res) => {
      setLastBanner({ ok: res.ok, msg: res.message });
      onToast(res.message);
      invalidateAll();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const h = healthQ.data;
  const statusIcon =
    h?.status === "critical" ? (
      <ShieldAlert size={16} color="var(--danger)" />
    ) : h?.status === "attention" ? (
      <AlertTriangle size={16} color="var(--warn)" />
    ) : (
      <ShieldCheck size={16} color="var(--ok)" />
    );

  const statusText =
    h?.status === "critical"
      ? "检测到严重异常（建议立即回滚快照）"
      : h?.status === "attention"
        ? "发现可自动修复的来源或数据问题"
        : "系统健康 · 数据库完整且管道稳定";

  return (
    <div className="ai-setup-stack">
      {/* Health Hero Banner */}
      <div className={`health-hero status-${h?.status || "healthy"}`}>
        <div className="row-between" style={{ gap: 10, flexWrap: "wrap" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            {statusIcon}
            <strong style={{ fontSize: 14 }}>{statusText}</strong>
            <HelpTip title="恢复备份" items={[{ text: "恢复会用备份中的内容覆盖当前数据和设置。" }]} />
          </div>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn sm"
              disabled={healthQ.isFetching}
              onClick={() => void healthQ.refetch()}
            >
              <RefreshCw size={12} className={healthQ.isFetching ? "spin" : ""} /> 重新体检
            </button>
            <button
              type="button"
              className="btn sm primary"
              disabled={healMut.isPending}
              onClick={() => healMut.mutate()}
            >
              <Wrench size={12} className={healMut.isPending ? "spin" : ""} />
              {healMut.isPending ? "自检修复中…" : "全面自检与修复"}
            </button>
          </div>
        </div>

        {/* 4 Core Diagnostics KPIs */}
        <div className="health-kpi-grid">
          <div className="health-kpi">
            <span>数据库完整性</span>
            <strong style={{ color: h?.db_integrity === "ok" ? "var(--ok)" : "var(--danger)" }}>
              {h?.db_integrity === "ok" ? `正常 (${h.db_size_kb} KB)` : h?.db_integrity || "检查中"}
            </strong>
          </div>
          <div className="health-kpi">
            <span>报错来源</span>
            <strong style={{ color: (h?.errored_sources_count ?? 0) > 0 ? "var(--danger)" : "var(--ok)" }}>
              {h?.errored_sources_count ?? 0} / {h?.active_sources ?? 0}
            </strong>
          </div>
          <div className="health-kpi">
            <span>可恢复误隐藏</span>
            <strong style={{ color: (h?.poisoned_region_count ?? 0) > 0 ? "var(--warn)" : "var(--text)" }}>
              {h?.poisoned_region_count ?? 0} 条
            </strong>
          </div>
          <div className="health-kpi">
            <span>杂讯 / 未分类方向</span>
            <strong
              style={{
                color:
                  (h?.junk_noise_count ?? 0) + (h?.unclassified_subfield_count ?? 0) > 0
                    ? "var(--warn)"
                    : "var(--ok)",
              }}
            >
              {h?.junk_noise_count ?? 0} / {h?.unclassified_subfield_count ?? 0}
            </strong>
          </div>
        </div>

        <ul className="health-rec-list">
          {(h?.recommendations ?? []).map((r, i) => (
            <li key={i}>{r}</li>
          ))}
        </ul>
      </div>

      {lastBanner && (
        <div className={`test-banner ${lastBanner.ok ? "ok" : "err"}`}>{lastBanner.msg}</div>
      )}

      {/* Errored Sources Direct Repair Box */}
      {(h?.errored_sources?.length ?? 0) > 0 && (
        <div className="ai-step2-box">
          <div className="field-label" style={{ marginBottom: 8, color: "var(--danger)" }}>
            异常来源快捷修复（共 {h!.errored_sources.length} 个）
          </div>
          <div className="list" style={{ gap: 8 }}>
            {h!.errored_sources.map((es) => (
              <div key={es.slug} className="health-err-row">
                <div style={{ minWidth: 0, flex: 1 }}>
                  <div style={{ fontWeight: 700, fontSize: 13 }}>{es.name}</div>
                  <div className="muted" style={{ fontSize: 11.5, marginTop: 2 }}>
                    {es.last_error}
                  </div>
                </div>
                <div style={{ display: "flex", gap: 6, flexShrink: 0 }}>
                  <button
                    type="button"
                    className="btn sm primary"
                    disabled={repairOneMut.isPending}
                    onClick={() => repairOneMut.mutate({ slug: es.slug, fallback: false })}
                  >
                    <Wrench size={11} /> 自动修复
                  </button>
                  <button
                    type="button"
                    className="btn sm"
                    disabled={repairOneMut.isPending}
                    onClick={() => repairOneMut.mutate({ slug: es.slug, fallback: true })}
                  >
                    <ExternalLink size={11} /> 降级外链
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* WAL-Safe Hot Backups & 1-Click Rollback */}
      <div className="ai-step2-box">
        <div className="row-between" style={{ marginBottom: 8, flexWrap: "wrap", gap: 8 }}>
          <div>
            <div className="field-label" style={{ display: "flex", alignItems: "center", gap: 5 }}>
              <Database size={13} /> 本地备份
            </div>
            <div className="muted" style={{ fontSize: 11.5, marginTop: 2 }}>
              每次修复或重置前都会自动备份；最多保留最近 12 份快照，可随时回滚到任一健康时间点
            </div>
          </div>
          <button
            type="button"
            className="btn sm"
            disabled={backupMut.isPending}
            onClick={() => backupMut.mutate()}
          >
            <HardDriveDownload size={12} /> {backupMut.isPending ? "备份中…" : "立即备份"}
          </button>
        </div>

        {(h?.backups?.length ?? 0) === 0 ? (
          <div className="muted" style={{ fontSize: 12 }}>
            暂无历史快照，点击右上角「立即备份」或执行「自检修复」会自动生成。
          </div>
        ) : (
          <div className="backup-list">
            {h!.backups.slice(0, 5).map((bk) => (
              <div key={bk.filename} className="backup-row">
                <div style={{ minWidth: 0, flex: 1 }}>
                  <code style={{ fontSize: 11.5 }}>{bk.filename}</code>
                  <span className="muted" style={{ fontSize: 11.5, marginLeft: 8 }}>
                    {bk.size_kb} KB · {fmtIso(bk.created_at)}
                  </span>
                </div>
                <button
                  type="button"
                  className="btn sm"
                  disabled={restoreMut.isPending}
                  onClick={() => restoreMut.mutate(bk.filename)}
                >
                  <ArchiveRestore size={11} /> 回滚此版
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Granular Safe Reset Controls */}
      <div className="ai-step2-box">
        <div className="field-label" style={{ marginBottom: 6 }}>
          清理和重置
        </div>
        <label className="check-row" style={{ marginBottom: 10 }}>
          <input
            type="checkbox"
            checked={preserveSecrets}
            onChange={(e) => setPreserveSecrets(e.target.checked)}
          />
          <span>
            <strong>恢复出厂时保留模型、语音和通知设置（含密钥）</strong>
          </span>
        </label>

        <div className="reset-actions-row">
          <button
            type="button"
            className="btn sm"
            disabled={resetMut.isPending}
            onClick={() => resetMut.mutate("clean_noise")}
          >
            <CheckCircle2 size={12} /> 清理过期与无关记录
          </button>
          <button
            type="button"
            className="btn sm"
            disabled={resetMut.isPending}
            onClick={() =>
              setConfirmScope(confirmScope === "reset_opportunities" ? null : "reset_opportunities")
            }
          >
            <RotateCcw size={12} /> 清除未跟进的机会
          </button>
          <button
            type="button"
            className="btn sm danger"
            disabled={resetMut.isPending}
            onClick={() =>
              setConfirmScope(confirmScope === "factory_reset" ? null : "factory_reset")
            }
          >
            <ShieldAlert size={12} /> 恢复出厂状态
          </button>
        </div>

        {confirmScope && (
          <div className="confirm-inline-box fade-in">
            <span style={{ fontSize: 12.5 }}>
              {confirmScope === "reset_opportunities"
                ? `将删除 ${h?.resettable_count ?? "所有"} 条未跟进且无备注的机会和同步记录。保留收藏、申请进度、备注和来源。备份失败时不会执行。`
                : `将删除 ${h?.total_opportunities ?? "所有"} 条机会、全部收藏、申请记录、备注、来源和对话。${preserveSecrets ? "保留模型、语音与通知设置。" : "同时清除数据库中的密钥。"}备份可能含密钥，备份失败时不会执行。`}
            </span>
            <div style={{ display: "flex", gap: 6, flexShrink: 0 }}>
              <button
                type="button"
                className="btn sm danger"
                disabled={resetMut.isPending}
                onClick={() => resetMut.mutate(confirmScope)}
              >
                确认执行
              </button>
              <button type="button" className="btn sm" onClick={() => setConfirmScope(null)}>
                取消
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
