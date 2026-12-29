import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, ChevronDown, ChevronUp, Sliders, UserCheck } from "lucide-react";
import { api } from "../api";
import type { RadarProfile } from "../types";
import { HelpTip } from "./HelpTip";

interface Props {
  profile?: RadarProfile;
  onToast: (msg: string) => void;
}

const STAGE_LABELS: Record<string, string> = {
  any: "不限阶段",
  undergrad: "本科在读",
  gap_bachelor: "本科毕业 / Gap",
  master: "硕士",
  phd: "博士",
  postdoc: "博士后",
  professional: "职场 / 社招",
};

const REGION_LABELS: Record<string, string> = {
  global: "全球含国内",
  overseas_only: "仅海外",
  china_only: "仅国内",
};

const FUNDING_LABELS: Record<string, string> = {
  any: "资助不限",
  funded_only: "优先全奖或带薪",
  full_only: "优先全额资助",
};

export function ProfileRibbon({ profile, onToast }: Props) {
  const qc = useQueryClient();
  const [expanded, setExpanded] = useState(false);

  const [focusTopic, setFocusTopic] = useState("");
  const [userStage, setUserStage] = useState<RadarProfile["user_stage"]>("any");
  const [regionMode, setRegionMode] = useState<RadarProfile["region_mode"]>("global");
  const [targetFunding, setTargetFunding] = useState<"any" | "funded_only" | "full_only">("any");
  const [mustKwText, setMustKwText] = useState("");
  const [exclKwText, setExclKwText] = useState("");
  const [shareContext, setShareContext] = useState(false);
  const [bgBrief, setBgBrief] = useState("");

  useEffect(() => {
    if (!profile) return;
    setFocusTopic(profile.focus_topic || "");
    setUserStage(profile.user_stage || "any");
    setRegionMode(profile.region_mode || "global");
    setTargetFunding(profile.target_funding || "any");
    setMustKwText((profile.must_keywords || []).join(", "));
    setExclKwText((profile.exclude_keywords || []).join(", "));
    setShareContext(profile.share_personal_context === true);
    setBgBrief(profile.background_brief || profile.preferences_note || "");
  }, [profile]);

  const saveMut = useMutation({
    mutationFn: () =>
      api.updateProfile({
        focus_topic: focusTopic.trim(),
        user_stage: userStage,
        region_mode: regionMode,
        target_funding: targetFunding,
        must_keywords: mustKwText
          .split(/[,，、\n]/)
          .map((x) => x.trim())
          .filter(Boolean),
        exclude_keywords: exclKwText
          .split(/[,，、\n]/)
          .map((x) => x.trim())
          .filter(Boolean),
        background_brief: bgBrief.trim(),
        share_personal_context: shareContext,
        preferences_note: bgBrief.trim(),
      }),
    onSuccess: () => {
      onToast("偏好已保存");
      setExpanded(false);
      void qc.invalidateQueries({ queryKey: ["briefing"] });
      void qc.invalidateQueries({ queryKey: ["settings"] });
    },
    onError: (e: Error) => onToast(e.message),
  });

  const mustKws = profile?.must_keywords ?? [];

  return (
    <section className="apple-card profile-ribbon fade-in">
      <div className="profile-ribbon-bar" onClick={() => setExpanded((v) => !v)}>
        <div className="profile-ribbon-summary">
          <span className="ribbon-icon-badge">
            <UserCheck size={14} /> 我的偏好
          </span>
          <HelpTip title="地区筛选" items={[{ text: "切换地区会改变列表范围，收藏记录仍会保留。" }]} />
          <span className="ribbon-pill">{STAGE_LABELS[profile?.user_stage || "any"]}</span>
          <span className="ribbon-pill">{REGION_LABELS[profile?.region_mode || "global"]}</span>
          <span className="ribbon-pill">{FUNDING_LABELS[profile?.target_funding || "any"]}</span>
          {profile?.focus_topic && (
            <span className="ribbon-text">{profile.focus_topic}</span>
          )}
          {mustKws.slice(0, 3).map((kw) => (
            <span key={kw} className="ribbon-kw">
              +{kw}
            </span>
          ))}
        </div>
        <button
          type="button"
          className="apple-ghost-btn"
          onClick={(e) => {
            e.stopPropagation();
            setExpanded((v) => !v);
          }}
        >
          <Sliders size={13} /> {expanded ? "收起" : "编辑偏好"}
          {expanded ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
        </button>
      </div>

      {expanded && (
        <div className="profile-ribbon-editor fade-in">
          <div className="apple-grid-4">
            <div className="field-block">
              <label className="field-label">关注方向</label>
              <input
                className="input"
                value={focusTopic}
                onChange={(e) => setFocusTopic(e.target.value)}
                placeholder="如：天文暑研与全奖硕士 / AI实习"
              />
            </div>
            <div className="field-block">
              <label className="field-label">当前阶段</label>
              <select
                className="input"
                value={userStage}
                onChange={(e) => setUserStage(e.target.value as RadarProfile["user_stage"])}
              >
                {Object.entries(STAGE_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </div>
            <div className="field-block">
              <label className="field-label">地区范围</label>
              <select
                className="input"
                value={regionMode}
                onChange={(e) => setRegionMode(e.target.value as RadarProfile["region_mode"])}
              >
                <option value="global">全球（含国内）</option>
                <option value="overseas_only">仅海外（不含中国）</option>
                <option value="china_only">仅国内</option>
              </select>
            </div>
            <div className="field-block">
              <label className="field-label">资助 / 薪资要求</label>
              <select
                className="input"
                value={targetFunding}
                onChange={(e) =>
                  setTargetFunding(e.target.value as "any" | "funded_only" | "full_only")
                }
              >
                <option value="any">不限资助</option>
                <option value="funded_only">优先全奖或带薪</option>
                <option value="full_only">优先全额资助</option>
              </select>
            </div>
          </div>

          <div className="apple-grid-3" style={{ marginTop: 10 }}>
            <div className="field-block">
              <label className="field-label">优先加分关键词（逗号分隔）</label>
              <input
                className="input"
                value={mustKwText}
                onChange={(e) => setMustKwText(e.target.value)}
                placeholder="如：Python, 低GPA, 远程, 免GRE"
              />
            </div>
            <div className="field-block">
              <label className="field-label">降低优先级的关键词（逗号分隔）</label>
              <input
                className="input"
                value={exclKwText}
                onChange={(e) => setExclKwText(e.target.value)}
                placeholder="如：博后, 仅限公民, 自费, 无薪"
              />
            </div>
            <div className="field-block">
              <label className="field-label">背景与偏好（选填）</label>
              <input
                className="input"
                value={bgBrief}
                onChange={(e) => setBgBrief(e.target.value)}
                placeholder="例如，希望参加有住宿补贴的暑期研究"
              />
              <label className="check-row">
                <input type="checkbox" checked={shareContext} onChange={e => setShareContext(e.target.checked)} />
                允许所选模型使用个人背景、备注、记忆和最近对话（含自动任务）
              </label>
            </div>
          </div>

          <div className="row-between" style={{ marginTop: 12 }}>

            <button
              type="button"
              className="btn primary sm"
              disabled={saveMut.isPending}
              onClick={() => saveMut.mutate()}
            >
              <Check size={13} /> {saveMut.isPending ? "保存中…" : "保存偏好"}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
