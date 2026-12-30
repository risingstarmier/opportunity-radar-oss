import { useCallback, useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Compass,
  Globe,
  Rocket,
  Sparkles,
  X,
} from "lucide-react";
import { api } from "../api";
import type { DiscoverResponse, RadarProfile } from "../types";
import { AIProviderSetup } from "./AIProviderSetup";
import { RegionalBundleComposer, type BundleSelection } from "./RegionalBundleComposer";

interface Props {
  employment:boolean;
  open: boolean;
  onClose: () => void;
  onToast: (msg: string) => void;
}

export function OnboardingWizard({ employment,open, onClose, onToast }: Props) {
  const qc = useQueryClient();
  const settingsQ = useQuery({
    queryKey: ["settings"],
    queryFn: api.settings,
    enabled: open,
  });
  const sourcesQ = useQuery({
    queryKey: ["sources"],
    queryFn: api.sources,
    enabled: open,
  });

  const [step, setStep] = useState<1 | 2 | 3>(1);
  useEffect(()=>{document.querySelector(".wizard-modal")?.scrollTo(0,0)},[step]);
  const [useCustomMode, setUseCustomMode] = useState(false);
  const [bundleSel, setBundleSel] = useState<BundleSelection>({
    regions: ["hk-mo-tw", "cn-mainland"],
    tracks: employment ? ["career","ai"] : ["astronomy", "ai"],
    includeGlobalHubs: false,
    preview: null,
  });
  const [radarName, setRadarName] = useState("中国大陆 · 港澳台机会雷达");
  const [focusTopic, setFocusTopic] = useState("中国大陆与港澳台地区天文与人工智能科研、升学及就业机会");
  const [regionMode, setRegionMode] = useState<RadarProfile["region_mode"]>("global");
  const [userStage, setUserStage] = useState<RadarProfile["user_stage"]>("any");
  const [prefNote, setPrefNote] = useState("");
  const [hydrated, setHydrated] = useState(false);

  const handleBundleSelection = useCallback((sel: BundleSelection) => {
    setBundleSel(sel);
    if (sel.preview && sel.regions.length > 0) {
      setRadarName(sel.preview.radar_name);
      setFocusTopic(sel.preview.focus_topic);
      setRegionMode(sel.preview.region_mode);
    }
  }, []);

  const [customUrl, setCustomUrl] = useState("");
  const [discoverRes, setDiscoverRes] = useState<DiscoverResponse | null>(null);
  const [selectedDiscovered, setSelectedDiscovered] = useState<Record<string, boolean>>({});
  const [setupError, setSetupError] = useState("");
  const [launching, setLaunching] = useState(false);

  useEffect(() => {
    if (!open) {
      setSetupError("");
      setHydrated(false);
      setStep(1);
      return;
    }
    if (hydrated || !settingsQ.data?.profile || !sourcesQ.isSuccess) return;
    const p = settingsQ.data.profile;
    const hasExistingSources = (sourcesQ.data?.length ?? 0) > 0;
    if (hasExistingSources || p.wizard_completed || p.focus_topic) {
      setUseCustomMode(hasExistingSources || !!p.wizard_completed);
      setRadarName(p.radar_name || "机会雷达");
      setFocusTopic(p.focus_topic || "");
      setRegionMode(p.region_mode || "global");
      setUserStage(p.user_stage || "any");
      setPrefNote(p.background_brief || p.preferences_note || "");
    }
    setHydrated(true);
  }, [open, hydrated, settingsQ.data, sourcesQ.isSuccess, sourcesQ.data]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (!launching && e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose, launching]);

  const discoverMut = useMutation({
    mutationFn: () => api.discoverSources(focusTopic || radarName, regionMode),
    onSuccess: (res) => {
      setDiscoverRes(res);
      if (!res.ok) {
        onToast(res.message);
        return;
      }
      const nextSel: Record<string, boolean> = {};
      for (const item of res.auto_collectible) nextSel[item.slug] = true;
      setSelectedDiscovered(nextSel);
      onToast(res.message);
    },
    onError: (e: Error) => onToast(e.message),
  });

  const canContinue = useCustomMode || Boolean(bundleSel.regions.length && bundleSel.tracks.length && bundleSel.selected?.length);
  const handleFinish = async () => {
    if (!canContinue || launching) return;
    setSetupError("");
    if (customUrl.trim() && !/^https?:\/\//i.test(customUrl.trim())) {
      setSetupError("网址需要以 https:// 或 http:// 开头。");
      return;
    }
    setLaunching(true);
    try {
      await api.updateProfile({
        radar_name: radarName.trim() || "机会雷达",
        focus_topic: focusTopic.trim(),
        region_mode: regionMode,
        user_stage: userStage,
        ...(prefNote.trim()!==(settingsQ.data?.profile?.background_brief || settingsQ.data?.profile?.preferences_note || "") ? {preferences_note:prefNote.trim()} : {}),
        ...(prefNote.trim()!==(settingsQ.data?.profile?.background_brief || settingsQ.data?.profile?.preferences_note || "") ? {background_brief:prefNote.trim()} : {}),
      });
      if (!useCustomMode && bundleSel.regions.length > 0 && bundleSel.selected?.length) {
        await api.applyBundleSelection({
          source_slugs: bundleSel.selected,
          regions: bundleSel.regions,
          topics: bundleSel.tracks,
          apply_profile: false,
          replace_existing: false,
        });
      }
      if (discoverRes?.auto_collectible?.length) {
        const chosen = discoverRes.auto_collectible.filter((x) => selectedDiscovered[x.slug]);
        if (chosen.length > 0) {
          await api.createSourcesBatch(
            chosen.map((x) => ({
              slug: x.slug,
              name: x.name,
              platform: x.platform,
              source_type: x.source_type,
              url: x.url,
              config: x.config,
            })),
          );
        }
      }
      if (customUrl.trim()) {
        try {
          const pr = await api.probeSource(customUrl.trim());
          if (pr.ok) {
            await api.createSource({
              slug: pr.suggested_slug,
              name: pr.suggested_name,
              platform: pr.suggested_platform || pr.suggested_name,
              source_type: pr.source_type,
              url: pr.resolved_url || customUrl.trim(),
              config: pr.config || {},
            });
          } else {
            onToast(`自定义网址未直接抓取（${pr.error || "需登录/防爬"}），其余配置已继续同步`);
          }
        } catch (err) {
          onToast(`自定义网址跳过：${(err as Error).message}`);
        }
      }
      const result = await api.syncAll();
      if (!result.results.length) {
        setSetupError("还没有可更新的来源。请选择一个方向或添加网址。");
        return;
      }
      if (result.failed === result.results.length) {
        setSetupError("所有来源都未能更新。设置已保留，请检查网络后重试。");
        return;
      }
      await api.updateProfile({ wizard_completed: true });
      void qc.invalidateQueries({ queryKey: ["briefing"] });
      void qc.invalidateQueries({ queryKey: ["sources"] });
      void qc.invalidateQueries({ queryKey: ["source-packs"] });
      void qc.invalidateQueries({ queryKey: ["starter-bundle-matrix"] });
      void qc.invalidateQueries({ queryKey: ["external-links"] });
      void qc.invalidateQueries({ queryKey: ["settings"] });
      onToast("新增 " + result.inserted + " 条机会。" + (result.failed
        ? result.failed + " 个来源未能更新，可在「来源」中重试。" : ""));
      onClose();
    } catch (e) {
      setSetupError((e as Error).message);
    } finally {
      void qc.invalidateQueries({ queryKey: ["sources"] });
      setLaunching(false);
    }
  };

  if (!open) return null;

  return (
    <div className="modal-backdrop" onClick={launching?undefined:onClose} role="dialog" aria-modal="true">
      <div className="wizard-modal modal-pop" onClick={(e) => e.stopPropagation()}>
        <div className="row-between" style={{ marginBottom: 12 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Compass size={18} color="var(--accent)" />
            <h2 style={{ margin: 0, fontSize: 18 }}>配置来源</h2>
          </div>
          <button type="button" className="btn sm" disabled={launching} onClick={onClose}>
            <X size={14} /> 稍后再说
          </button>
        </div>

        <div className="wizard-steps-bar">
          {[
            [1, "选择来源"],
            [2, "模型（可选）"],
            [3, "确认"],
          ].map(([n, label]) => (
            <button
              key={n}
              type="button"
              className={`wizard-step-pill ${step === n ? "active" : ""}`}
              disabled={launching || (!canContinue && n !== 1)}
              onClick={() => setStep(n as 1 | 2 | 3)}
            >
              {label}
            </button>
          ))}
        </div>

        {step === 1 && (
          <div className="settings-body">
            <div className="row-between" style={{ flexWrap: "wrap", gap: 6 }}>
              <span className="field-label" style={{ margin: 0 }}>
                按地区和主题选择
              </span>
              <button
                type="button"
                className={`subtab-btn ${useCustomMode ? "active" : ""}`}
                onClick={() => setUseCustomMode((v) => !v)}
              >
                {useCustomMode ? "使用推荐来源" : "自定义方向"}
              </button>
            </div>

            {!useCustomMode && (
              <RegionalBundleComposer
                compact
                initialRegions={bundleSel.regions}
                initialTracks={bundleSel.tracks}
                initialHubs={bundleSel.includeGlobalHubs}
                initialExcluded={bundleSel.excluded}
                initialSelectionMap={bundleSel.selection}
                onSelectionChange={handleBundleSelection}
                onToast={onToast}
              />
            )}

            <details open={useCustomMode}>
              <summary style={{cursor: "pointer"}}>名称与申请偏好（选填）</summary>
            <div className="settings-grid-2">
              <div className="field-block">
                <label className="field-label">雷达名称</label>
                <input
                  className="input"
                  value={radarName}
                  onChange={(e) => setRadarName(e.target.value)}
                />
              </div>
              <div className="field-block">
                <label className="field-label">当前阶段</label>
                <select
                  className="input"
                  value={userStage}
                  onChange={(e) => setUserStage(e.target.value as RadarProfile["user_stage"])}
                >
                  <option value="any">不限阶段</option>
                  <option value="undergrad">本科在读</option>
                  <option value="gap_bachelor">本科毕业 / Gap</option>
                  <option value="master">硕士</option>
                  <option value="phd">博士</option>
                  <option value="professional">职场 / 社招</option>
                </select>
              </div>
            </div>

            <div className="field-block">
              <label className="field-label">
                <Globe size={12} /> 地域范围（国内、海外自由切换）
              </label>
              <div className="provider-pills">
                {(
                  [
                    ["global", "全球（含国内）"],
                    ["overseas_only", "仅看海外（排除国内）"],
                    ["china_only", "仅看国内"],
                  ] as const
                ).map(([val, lbl]) => (
                  <button
                    key={val}
                    type="button"
                    className={`subtab-btn ${regionMode === val ? "active" : ""}`}
                    onClick={() => setRegionMode(val)}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>

            <div className="field-block">
              <label className="field-label">关注方向</label>
              <input
                className="input"
                value={focusTopic}
                onChange={(e) => setFocusTopic(e.target.value)}
                placeholder="例如：国内大模型算法暑期实习与开源之夏 / 欧洲生物信息全奖硕士"
              />
            </div>

            <div className="field-block">
              <label className="field-label">其他要求（选填）</label>
              <input
                className="input"
                value={prefNote}
                onChange={(e) => setPrefNote(e.target.value)}
                placeholder="例如：优先带薪/全奖、不卡高 GPA、排除纯博士后或外包"
              />
            </div>

            </details>
            <div className="settings-footer">
              <button type="button" disabled={!canContinue} className="btn primary" onClick={() => setStep(3)}>
                继续 <ArrowRight size={14} />
              </button>
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="settings-body">
            <AIProviderSetup
              llm={settingsQ.data?.llm}
              compact
              submitLabel="保存并进入下一步"
              onSaved={() => setStep(3)}
              onToast={onToast}
            />
            <div className="row-between" style={{ paddingTop: 4 }}>
              <button type="button" className="btn sm" onClick={() => setStep(1)}>
                <ArrowLeft size={13} /> 返回上一步
              </button>
              <button type="button" className="btn sm" onClick={() => setStep(3)}>
                跳过模型设置 <ArrowRight size={13} />
              </button>
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="settings-body">
            {setupError && <p role="alert" className="test-banner">{setupError}</p>}
            {!useCustomMode && bundleSel.regions.length > 0 && (
              <div className="test-banner ok">
                <CheckCircle2 size={14} style={{ verticalAlign: "-2px" }} /> 已选择 <strong>{bundleSel.selected?.length ?? 0}</strong> 个网站
                <span> · {bundleSel.regions.length} 个地区 · {bundleSel.tracks.length} 个主题</span>
              </div>
            )}

            <details open={useCustomMode} className="wizard-options">
              <summary>添加其他网站或查找来源</summary>
            <div className="field-block">
              <label className="field-label">添加网址（选填）</label>
              <input
                className="input"
                value={customUrl}
                onChange={(e) => setCustomUrl(e.target.value)}
                placeholder="粘贴网站或 RSS 地址"
              />
            </div>

            <div className="field-block">
              <div className="row-between">
                <label className="field-label" style={{ margin: 0 }}>
                  查找更多来源（需设置模型）
                </label>
                <button
                  type="button"
                  className="btn sm"
                  disabled={discoverMut.isPending}
                  onClick={() => discoverMut.mutate()}
                >
                  <Sparkles size={12} className={discoverMut.isPending ? "spin" : ""} />
                  {discoverMut.isPending ? "查找中…" : "查找来源"}
                </button>
              </div>
              {discoverRes?.auto_collectible?.length ? (
                <div className="discover-mini-list">
                  {discoverRes.auto_collectible.map((item) => (
                    <label key={item.slug} className="discover-mini-row">
                      <input
                        type="checkbox"
                        checked={Boolean(selectedDiscovered[item.slug])}
                        onChange={(e) =>
                          setSelectedDiscovered((prev) => ({ ...prev, [item.slug]: e.target.checked }))
                        }
                      />
                      <div>
                        <strong>{item.name}</strong>
                        <span className="muted" style={{ fontSize: 12, marginLeft: 6 }}>
                          ({item.source_type})
                        </span>
                        <div className="muted" style={{ fontSize: 11.5 }}>
                          {item.reason || item.url}
                        </div>
                      </div>
                    </label>
                  ))}
                </div>
              ) : null}
            </div>

            </details>
            <p className="muted">确认后会保存偏好并同步来源。你可以在「来源」中暂停或添加网站。</p>
            <div className="settings-footer" style={{ justifyContent: "space-between" }}>
              <button type="button" className="btn" disabled={launching} onClick={() => setStep(1)}>
                <ArrowLeft size={14} /> 上一步
              </button>
              <button
                type="button"
                className="btn primary"
                disabled={launching}
                onClick={() => void handleFinish()}
              >
                <Rocket size={14} className={launching ? "spin" : ""} />
                {launching ? "正在更新来源…" : "保存并同步"}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
