import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Gift, Globe, PackagePlus, Sparkles } from "lucide-react";
import { api } from "../api";
import type { ComposeBundleResponse } from "../types";
import { HelpTip } from "./HelpTip";

export interface BundleSelection {
  regions: string[];
  tracks: string[];
  includeGlobalHubs: boolean;
  excluded?:string[];
  selected?:string[];
  preview?: ComposeBundleResponse | null;
}

interface Props {
  compact?: boolean;
  existingSourcesCount?: number;
  initialRegions?: string[];
  initialTracks?: string[];
  initialHubs?: boolean;
  initialExcluded?:string[];
  onSelectionChange?: (sel: BundleSelection) => void;
  onApplied?: () => void;
  onToast?: (msg: string) => void;
}

const REGION_PRESETS: Array<{ label: string; regions: string[] }> = [
  { label: "大中华（大陆+港澳台）", regions: ["cn-mainland", "hk-mo-tw"] },
  { label: "港澳台 + 英爱 + 俄日韩新", regions: ["hk-mo-tw", "uk-ie", "ru-jp-kr-sg"] },
  { label: "欧洲四区（北/西/中/南欧）", regions: ["eu-north", "eu-west", "eu-central", "eu-south"] },
  {
    label: "全球海外（11区不含大陆）",
    regions: [
      "hk-mo-tw",
      "ru-jp-kr-sg",
      "uk-ie",
      "au-nz",
      "eu-north",
      "eu-west",
      "eu-central",
      "eu-south",
      "north-america",
      "south-america",
      "middle-east",
    ],
  },
];

export function RegionalBundleComposer({
  compact = false,
  existingSourcesCount = 0,
  initialHubs = true,
  initialExcluded = [],
  initialRegions = ["hk-mo-tw", "cn-mainland"],
  initialTracks = ["astronomy", "physics", "cs", "ai", "career"],
  onSelectionChange,
  onApplied,
  onToast,
}: Props) {
  const qc = useQueryClient();
  const matrixQ = useQuery({
    queryKey: ["starter-bundle-matrix"],
    queryFn: api.starterBundleMatrix,
  });

  const [selectedRegions, setSelectedRegions] = useState<string[]>(initialRegions);
  const [selectedTracks, setSelectedTracks] = useState<string[]>(initialTracks);
  const [includeGlobalHubs, setIncludeGlobalHubs] = useState(initialHubs);
  const [excluded,setExcluded]=useState<string[]>(initialExcluded);
  const [applyProfile,setApplyProfile]=useState(false);
  const [replaceExisting, setReplaceExisting] = useState(false);

  const previewQ = useQuery({
    queryKey: ["bundle-preview", selectedRegions.join(","), selectedTracks.join(","), includeGlobalHubs],
    queryFn: () =>
      api.composeStarterBundle({
        regions: selectedRegions,
        tracks: selectedTracks,
        include_global_hubs: includeGlobalHubs,
        dry_run: true,
      }),
    enabled: selectedRegions.length > 0 && selectedTracks.length > 0,
  });

  const options=previewQ.data?.sample_sources??[];
  const selected=options.filter(s=>!excluded.includes(s.slug)).map(s=>s.slug);
  useEffect(() => {
    onSelectionChange?.({
      regions: selectedRegions,
      tracks: selectedTracks,
      includeGlobalHubs,
      preview: previewQ.data ?? null, excluded,selected,
    });
  }, [selectedRegions, selectedTracks, includeGlobalHubs, previewQ.data, excluded, onSelectionChange]);

  const applyMut = useMutation({
    mutationFn: async () => {
      const res = await api.composeStarterBundle({
        regions: selectedRegions,
        tracks: selectedTracks,
        include_global_hubs: includeGlobalHubs,
        selected_slugs:selected,
        apply_profile: applyProfile,
        replace_existing: replaceExisting,
        dry_run: false,
      });
      await api.syncAll();
      return res;
    },
    onSuccess: (res) => {
      onToast?.(`${res.message || "已添加来源"}，已完成同步！`);
      void qc.invalidateQueries({ queryKey: ["sources"] });
      void qc.invalidateQueries({ queryKey: ["briefing"] });
      void qc.invalidateQueries({ queryKey: ["source-packs"] });
      void qc.invalidateQueries({ queryKey: ["starter-bundle-matrix"] });
      void qc.invalidateQueries({ queryKey: ["external-links"] });
      void qc.invalidateQueries({ queryKey: ["settings"] });
      onApplied?.();
    },
    onError: (e: Error) => onToast?.(e.message),
  });

  const toggleRegion = (id: string) => {
    setSelectedRegions((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
  };

  const toggleTrack = (id: string) => {
    setSelectedTracks((prev) => {
      if (prev.includes(id)) {
        return prev.length > 1 ? prev.filter((x) => x !== id) : prev;
      }
      return [...prev, id];
    });
  };

  const regions = matrixQ.data?.regions ?? [];
  const tracks = matrixQ.data?.tracks ?? [];
  const preview = previewQ.data;

  return (
    <div className={compact ? "bundle-composer-compact" : "card starter-bundle-section"}>
      {!compact && (
        <div className="row-between section-head" style={{ flexWrap: "wrap", gap: 10 }}>
          <div>
            <div className="section-title">
              <Gift size={16} color="var(--accent)" /> 按地区和方向选择来源
              <HelpTip title="选择来源" items={[{ text: "同一个网站出现在多个组合中时，只会添加一次。" }]} />
            </div>

          </div>
          <span className="chip accent">
            {matrixQ.data?.total_curated_sources ?? "…"} 个来源
          </span>
        </div>
      )}

      {/* Step A: 12 Global Regions */}
      <div className="composer-step-head">
        <span className="composer-step-title">
          <Globe size={13} color="var(--accent)" /> 地区（已选 {selectedRegions.length} / 12 区，可多选）
        </span>
        <div className="composer-presets">
          {REGION_PRESETS.map((p) => (
            <button
              key={p.label}
              type="button"
              className="composer-preset-chip"
              onClick={() => setSelectedRegions(p.regions)}
            >
              {p.label}
            </button>
          ))}
          {selectedRegions.length > 0 && (
            <button
              type="button"
              className="composer-preset-chip"
              onClick={() => setSelectedRegions([])}
            >
              清空
            </button>
          )}
        </div>
      </div>

      <div className={`region-bundle-grid ${compact ? "compact" : ""}`}>
        {regions.map((r) => {
          const active = selectedRegions.includes(r.id);
          return (
            <button
              key={r.id}
              type="button"
              className={`region-bundle-tile ${active ? "active" : ""} ${r.is_installed ? "installed" : ""}`}
              onClick={() => toggleRegion(r.id)}
              aria-pressed={active}
              title={r.countries}
            >
              <div className="rbt-top">
                <span className="rbt-title">
                  <span>{r.title}</span>
                </span>
                <span className={`rbt-check ${active ? "on" : ""}`}>
                  {active ? <Check size={11} /> : `${r.total_sources_count}源`}
                </span>
              </div>
              {!compact && <div className="rbt-countries">{r.countries}</div>}
              {!compact && r.installed_sources_count > 0 && (
                <span className="rbt-status">已添加 {r.installed_sources_count}/{r.total_sources_count}</span>
              )}
            </button>
          );
        })}
      </div>

      {/* Step B: 4 Research Directions + Career Track */}
      <div className="composer-step-head" style={{ marginTop: 12 }}>
        <span className="composer-step-title">
          <Sparkles size={13} color="var(--accent)" /> 方向（至少选择一项）
        </span>
        <label className="composer-inline-check">
          <input
            type="checkbox"
            checked={includeGlobalHubs}
            onChange={(e) => setIncludeGlobalHubs(e.target.checked)}
          />
          包含跨地区来源
        </label>
      </div>

      <div className="track-pill-grid">
        {tracks.map((t) => {
          const active = selectedTracks.includes(t.id);
          return (
            <button
              key={t.id}
              type="button"
              className={`track-pill-card ${active ? "active" : ""}`}
              aria-pressed={active}
              onClick={() => toggleTrack(t.id)}
            >
              <div className="row-between" style={{ width: "100%", gap: 4 }}>
                <strong>
                  {t.label}
                </strong>
                {active && <Check size={12} color="var(--accent)" />}
              </div>
              {!compact && <span>{t.desc}</span>}
            </button>
          );
        })}
      </div>

      {!!options.length && <details className="guide-line">
        <summary>调整网站名单 · 已选 {selected.length} / {options.length}</summary>
        <div className="source-options">
          <button type="button" className="btn sm" onClick={()=>setExcluded([])}>全选</button>
          <button type="button" className="btn sm" onClick={()=>setExcluded(options.map(s=>s.slug))}>全部取消</button>
        </div>
        <div style={{maxHeight:228,overflowY:"auto"}}>
          {options.map(s=><label key={s.slug} className="check-row" style={{padding:"6px 0"}}>
            <input type="checkbox" checked={!excluded.includes(s.slug)} onChange={()=>setExcluded(prev=>prev.includes(s.slug)?prev.filter(v=>v!==s.slug):[...prev,s.slug])}/>{s.name}
          </label>)}
        </div>
        {!compact && <label className="check-row"><input type="checkbox" checked={applyProfile} onChange={e=>setApplyProfile(e.target.checked)}/>同时更新看板名称、方向和地区偏好</label>}
        <p>已选网站会按包内配置更新并启用。要保留手动调整的网站设置，请取消勾选该网站，并保留其他来源。</p>
      </details>}
      {previewQ.isError && <p role="alert">无法读取名单，请检查服务后重试。</p>}
      {/* Step C: Live Preview & 1-Click Install Bar */}
      <div className="composer-action-bar">
        <div style={{ minWidth: 0, flex: 1 }}>
          {selectedRegions.length === 0 || selectedTracks.length === 0 ? (
            <div className="muted" style={{ fontSize: 12.5 }}>
              请选择至少一个地区和方向
            </div>
          ) : (
            <>
              <div style={{ fontSize: 13, fontWeight: 700 }}>
                已匹配 <span style={{ color: "var(--accent)" }}>{preview?.matched_count ?? "…"}</span> 个来源
                {!compact && applyProfile && preview?.radar_name ? ` · ${preview.radar_name}` : ""}
              </div>
              {preview?.sample_sources && preview.sample_sources.length > 0 && (
                <div className="muted" style={{ fontSize: 11.5, marginTop: 2 }}>
                  涵盖：{preview.sample_sources.filter(s=>selected.includes(s.slug)).slice(0, 5).map((s) => s.platform).join(" · ")}
                  {selected.length > 5 ? " 等" : ""}
                </div>
              )}
            </>
          )}
        </div>

        {!compact && (
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <label
              className="composer-inline-check"
              title="删除其他来源及其关联记录"
            >
              <input
                type="checkbox"
                checked={replaceExisting}
                onChange={(e) => setReplaceExisting(e.target.checked)}
              />
              移除其他来源
            </label>
            <button
              type="button"
              className="btn primary"
              disabled={!selectedRegions.length || !selectedTracks.length || !selected.length || applyMut.isPending}
              onClick={() => {
                if (
                  replaceExisting &&
                  existingSourcesCount > 0 &&
                  !window.confirm(
                    `确定添加所选 ${selectedRegions.length} 个地区并删除其他来源及关联机会、收藏和备注？手动添加的单条机会保留。`,
                  )
                ) {
                  return;
                }
                applyMut.mutate();
              }}
            >
              <PackagePlus size={14} />
              {applyMut.isPending
                ? "正在添加…"
                : `添加并同步 (${selected.length})`}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
