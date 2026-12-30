import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Globe, KeyRound, Plug, ShieldCheck, Smartphone, Volume2, X } from "lucide-react";
import { api } from "../api";
import type { RadarProfile } from "../types";
import { AIProviderSetup } from "./AIProviderSetup";
import { IntegrationsPanel } from "./IntegrationsPanel";
import { MobileAccessPanel } from "./MobileAccessPanel";
import { NotifySetup } from "./NotifySetup";
import { SystemHealthPanel } from "./SystemHealthPanel";
import { VoiceSetup } from "./VoiceSetup";

interface Props {
  theme: string;
  onTheme: ()=>void;
  onWizard: ()=>void;
  open: boolean;
  initialTab?: "llm" | "voice" | "notify" | "mobile" | "integrations" | "health" | "profile";
  onClose: () => void;
  onToast: (msg: string) => void;
}

const REGION_OPTIONS: Array<{
  value: RadarProfile["region_mode"];
  label: string;
  desc: string;
}> = [
  { value: "global", label: "全球（含国内）", desc: "国内与海外机会全部保留" },
  { value: "overseas_only", label: "仅看海外", desc: "自动排除中国大陆及港澳台" },
  { value: "china_only", label: "仅看国内", desc: "聚焦国内与港澳台机会" },
];

const STAGE_OPTIONS: Array<{ value: RadarProfile["user_stage"]; label: string }> = [
  { value: "any", label: "不限阶段" },
  { value: "undergrad", label: "本科在读" },
  { value: "gap_bachelor", label: "本科毕业 / Gap" },
  { value: "master", label: "硕士在读 / 毕业" },
  { value: "phd", label: "博士在读 / 申请" },
  { value: "postdoc", label: "博士后" },
  { value: "professional", label: "职场 / 社招" },
];

export function SettingsModal({ theme, onTheme, onWizard, open, initialTab = "llm", onClose, onToast }: Props) {
  const qc = useQueryClient();
  const [tab, setTab] = useState<"llm" | "voice" | "notify" | "mobile" | "integrations" | "health" | "profile">(initialTab);
  const settingsQ = useQuery({
    queryKey: ["settings"],
    queryFn: api.settings,
    enabled: open,
  });

  const [radarName, setRadarName] = useState("机会雷达");
  const [focusTopic, setFocusTopic] = useState("");
  const [regionMode, setRegionMode] = useState<RadarProfile["region_mode"]>("global");
  const [excludeRegionsText, setExcludeRegionsText] = useState("");
  const [excludeKeywordsText, setExcludeKeywordsText] = useState("");
  const [userStage, setUserStage] = useState<RadarProfile["user_stage"]>("any");
  const [prefNote, setPrefNote] = useState("");
  const [autoSyncHours, setAutoSyncHours] = useState(24);

  useEffect(() => {
    if (open) setTab(initialTab);
  }, [open, initialTab]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  useEffect(() => {
    const p = settingsQ.data?.profile;
    if (!p) return;
    setRadarName(p.radar_name);
    setFocusTopic(p.focus_topic);
    setRegionMode(p.region_mode);
    setExcludeRegionsText((p.exclude_regions || []).join(", "));
    setExcludeKeywordsText((p.exclude_keywords || []).join(", "));
    setUserStage(p.user_stage);
    setPrefNote(p.background_brief || p.preferences_note || "");
    setAutoSyncHours(p.auto_sync_hours ?? 24);
  }, [settingsQ.data]);

  const saveProfileMut = useMutation({
    mutationFn: () =>
      api.updateProfile({
        radar_name: radarName.trim() || "机会雷达",
        focus_topic: focusTopic.trim(),
        region_mode: regionMode,
        exclude_regions: excludeRegionsText
          .split(/[,，、\n]/)
          .map((x) => x.trim())
          .filter(Boolean),
        exclude_keywords: excludeKeywordsText
          .split(/[,，、\n]/)
          .map((x) => x.trim())
          .filter(Boolean),
        user_stage: userStage,
        background_brief: prefNote.trim(),
        preferences_note: prefNote.trim(),
        auto_sync_hours: autoSyncHours,
      }),
    onSuccess: () => {
      onToast("设置已保存");
      void qc.invalidateQueries({ queryKey: ["settings"] });
      void qc.invalidateQueries({ queryKey: ["briefing"] });
    },
    onError: (e: Error) => onToast(e.message),
  });

  if (!open) return null;
  const hasKey = Boolean(settingsQ.data?.llm.has_api_key);

  return (
    <div className="modal-backdrop" onClick={onClose} role="dialog" aria-modal="true">
      <div className="settings-modal modal-pop" onClick={(e) => e.stopPropagation()}>
        <div className="row-between" style={{ marginBottom: 14 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 18 }}>雷达设置</h2>
          </div>
          <button className="btn sm" style={{marginLeft:"auto",marginRight:10}} onClick={onTheme}>{theme==="light"?"深色模式":"浅色模式"}</button>
          <button type="button" className="btn sm" onClick={onClose}>
            <X size={14} /> 关闭
          </button>
        </div>

        <div className="settings-tabs">
          <button
            type="button"
            className={`subtab-btn ${tab === "llm" ? "active" : ""}`}
            onClick={() => setTab("llm")}
          >
            <KeyRound size={13} /> 模型 {hasKey ? "· 已连接" : ""}
          </button>
          <button
            type="button"
            className={`subtab-btn ${tab === "voice" ? "active" : ""}`}
            onClick={() => setTab("voice")}
          >
            <Volume2 size={13} /> 语音播报与识别 {settingsQ.data?.voice?.has_cloud_voice ? "· 云端" : ""}
          </button>
          <button
            type="button"
            className={`subtab-btn ${tab === "notify" ? "active" : ""}`}
            onClick={() => setTab("notify")}
          >
            <Bell size={13} /> 推送与定时 {settingsQ.data?.notify?.configured ? "· 已连通" : ""}
          </button>
          <button
            type="button"
            className={`subtab-btn ${tab === "mobile" ? "active" : ""}`}
            onClick={() => setTab("mobile")}
          >
            <Smartphone size={13} /> 手机访问
          </button>
          <button
            type="button"
            className={`subtab-btn ${tab === "integrations" ? "active" : ""}`}
            onClick={() => setTab("integrations")}
          >
            <Plug size={13} /> 应用集成
          </button>
          <button
            type="button"
            className={`subtab-btn ${tab === "health" ? "active" : ""}`}
            onClick={() => setTab("health")}
          >
            <ShieldCheck size={13} /> 数据与备份
          </button>
          <button
            type="button"
            className={`subtab-btn ${tab === "profile" ? "active" : ""}`}
            onClick={() => setTab("profile")}
          >
            <Globe size={13} /> 偏好与同步
          </button>
        </div>

        {tab === "llm" && (
          <AIProviderSetup llm={settingsQ.data?.llm} onToast={onToast} />
        )}

        {tab === "voice" && (
          <VoiceSetup voice={settingsQ.data?.voice} onToast={onToast} />
        )}

        {tab === "notify" && (
          <NotifySetup notify={settingsQ.data?.notify} onToast={onToast} />
        )}

        {tab === "mobile" && <MobileAccessPanel onToast={onToast} />}

        {tab === "integrations" && <IntegrationsPanel onToast={onToast} />}

        {tab === "health" && <SystemHealthPanel onToast={onToast} />}

        {tab==="profile" && <button className="btn sm" onClick={onWizard}>重新选择地区与方向</button>}
        {tab === "profile" && (
          <div className="settings-body">
            <div className="settings-grid-2">
              <div className="field-block">
                <label className="field-label">雷达名称（显示在顶栏）</label>
                <input
                  className="input"
                  value={radarName}
                  onChange={(e) => setRadarName(e.target.value)}
                />
              </div>
              <div className="field-block">
                <label className="field-label">当前申请阶段</label>
                <select
                  className="input"
                  value={userStage}
                  onChange={(e) => setUserStage(e.target.value as RadarProfile["user_stage"])}
                >
                  {STAGE_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="field-block">
              <label className="field-label">我关注的方向（任意领域）</label>
              <input
                className="input"
                value={focusTopic}
                onChange={(e) => setFocusTopic(e.target.value)}
                placeholder="例如：国内外 AI 实习与开源之夏 / 海外天文全奖硕博"
              />
            </div>

            <div className="field-block">
              <label className="field-label">地区范围（国内 / 海外自由切换）</label>
              <div className="region-cards">
                {REGION_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    className={`region-card ${regionMode === opt.value ? "active" : ""}`}
                    onClick={() => setRegionMode(opt.value)}
                  >
                    <strong>{opt.label}</strong>
                    <span>{opt.desc}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="settings-grid-2">
              <div className="field-block">
                <label className="field-label">降低优先级的关键词</label>
                <input
                  className="input"
                  value={excludeKeywordsText}
                  onChange={(e) => setExcludeKeywordsText(e.target.value)}
                  placeholder="例如：博后, 外包, 自费, 仅限公民"
                />
              </div>
              <div className="field-block">
                <label className="field-label">额外排除国家 / 地区（逗号分隔）</label>
                <input
                  className="input"
                  value={excludeRegionsText}
                  onChange={(e) => setExcludeRegionsText(e.target.value)}
                  placeholder="例如：俄罗斯, 印度（可选）"
                />
              </div>
            </div>

            <div className="field-block">
              <label className="field-label">打开时自动检查补跑</label>
              <select
                className="input"
                value={autoSyncHours}
                onChange={(e) => setAutoSyncHours(Number(e.target.value))}
              >
                <option value={0}>仅手动刷新</option>
                <option value={12}>每 12 小时自动补跑</option>
                <option value={24}>每 24 小时自动补跑（推荐）</option>
                <option value={72}>每 3 天自动补跑</option>
              </select>
            </div>

            <div className="field-block">
              <label className="field-label">背景与偏好（选填）</label>
              <textarea
                className="input"
                rows={2}
                value={prefNote}
                onChange={(e) => setPrefNote(e.target.value)}
                placeholder="例如：优先低 GPA 友好或全额资助项目、标出仅限博士后或仅限在校生的风险"
              />
            </div>

            <div className="settings-footer">
              <button
                type="button"
                className="btn primary"
                disabled={saveProfileMut.isPending}
                onClick={() => saveProfileMut.mutate()}
              >
                {saveProfileMut.isPending ? "保存中…" : "保存雷达偏好"}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
