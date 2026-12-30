import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  MapPin,
  PackagePlus,
  Plus,
  RotateCcw,
  Settings2,
  Sparkles,
  Trash2,
} from "lucide-react";
import { api } from "../api";
import type {
  BundleCatalogItem,
  BundleRegionBlock,
  BundleTopicItem,
  ComposeBundleResponse,
  ProbeResponse,
} from "../types";
import { HelpTip } from "./HelpTip";
import { BundleRegionEditor } from "./BundleRegionEditor";

// Restricted during the December 2026 public endpoint review. Keep opt-in access.
const restricted = ["au-canva-careers-watch", "pi-mit-csail-jobs", "aps-physics-careers", "iop-physics-world-jobs", "icfo-spain-jobs"];

export interface BundleSelection {
  regions: string[];
  tracks: string[];
  includeGlobalHubs: boolean;
  excluded?: string[];
  selected?: string[];
  selection?: Record<string, string[]>;
  preview?: ComposeBundleResponse | null;
}

interface Props {
  compact?: boolean;
  installed?: string[];
  existingSourcesCount?: number;
  initialRegions?: string[];
  initialTracks?: string[];
  initialHubs?: boolean;
  initialExcluded?: string[];
  initialSelectionMap?: Record<string, string[]>;
  onSelectionChange?: (sel: BundleSelection) => void;
  onApplied?: () => void;
  onToast?: (msg: string) => void;
}

const DRAFT_KEY = "or-starter-selection-v3";

function sanitizeSelection(
  sel: Record<string, string[]>,
  blockById: Map<string, BundleRegionBlock>,
): Record<string, string[]> {
  let changed = false;
  const next: Record<string, string[]> = {};
  for (const [rid, tids] of Object.entries(sel)) {
    const block = blockById.get(rid);
    if (!block) {
      changed = true;
      continue;
    }
    const valid = new Set(block.topics.filter((t) => !t.hidden).map((t) => t.id));
    const raw = Array.isArray(tids) ? tids : [];
    const kept = raw.filter((id) => valid.has(id));
    if (kept.length !== raw.length) changed = true;
    if (kept.length) next[rid] = kept;
  }
  return changed ? next : sel;
}

function initialSelection(
  blockById: Map<string, BundleRegionBlock>,
  regionIds: string[],
  trackIds: string[],
  includeHubs: boolean,
): Record<string, string[]> {
  const out: Record<string, string[]> = {};
  for (const rid of regionIds) {
    const block = blockById.get(rid);
    if (!block) continue;
    const visible = block.topics.filter((t) => !t.hidden);
    const wanted = trackIds.length ? visible.filter((t) => trackIds.includes(t.id)) : visible;
    const chosen = (wanted.length ? wanted : visible).map((t) => t.id);
    if (chosen.length) out[block.id] = chosen;
  }
  if (includeHubs) {
    const g = blockById.get("global");
    if (g) {
      const ids = g.topics.filter((t) => !t.hidden).map((t) => t.id);
      if (ids.length) out[g.id] = ids;
    }
  }
  return out;
}

export function RegionalBundleComposer({
  compact = false,
  installed = [],
  existingSourcesCount = 0,
  initialRegions = ["hk-mo-tw", "cn-mainland"],
  initialTracks = ["astronomy", "ai"],
  initialHubs = false,
  initialExcluded = [],
  initialSelectionMap,
  onSelectionChange,
  onApplied,
  onToast,
}: Props) {
  const qc = useQueryClient();
  const matrixQ = useQuery({
    queryKey: ["starter-bundle-matrix"],
    queryFn: api.starterBundleMatrix,
  });
  const data = matrixQ.data;
  const blocks = useMemo(() => data?.blocks ?? [], [data]);

  const catalog = useMemo(() => data?.catalog ?? [], [data]);
  const catalogBySlug = useMemo(() => {
    const map = new Map<string, BundleCatalogItem>();
    for (const item of catalog) map.set(item.slug, item);
    return map;
  }, [catalog]);
  const blockById = useMemo(() => {
    const map = new Map<string, BundleRegionBlock>();
    for (const b of blocks) map.set(b.id, b);
    return map;
  }, [blocks]);

  const draftKey = initialTracks.includes("career") ? DRAFT_KEY + "-jobs" : DRAFT_KEY;
  const [draft] = useState<{ selection?: Record<string, string[]>; excluded?: string[] } | null>(() => {
    try {
      return compact ? null : JSON.parse(localStorage.getItem(draftKey) || "null");
    } catch {
      return null;
    }
  });
  const [selection, setSelection] = useState<Record<string, string[]>>(
    draft?.selection && typeof draft.selection === "object" ? draft.selection : {},
  );
  const [excluded, setExcluded] = useState<string[]>(
    Array.isArray(draft?.excluded) ? draft.excluded : [...new Set([...initialExcluded, ...restricted])],
  );
  const [group,setGroup]=useState<"city"|"area"|"hk"|"world"|"custom">("city");
  const [manage,setManage]=useState(false);
  const [siteScope,setSiteScope]=useState("all");
  const [activeBoard, setActiveBoard] = useState<"cn" | "overseas">("cn");
  const [showSites, setShowSites] = useState(!compact);
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const [website, setWebsite] = useState("");
  const [extras, setExtras] = useState<ProbeResponse[]>([]);
  const [applyProfile, setApplyProfile] = useState(false);
  const [replaceExisting, setReplaceExisting] = useState(false);
  const [editorBlockId, setEditorBlockId] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [ready, setReady] = useState(false);

  const initialRegionsKey = initialRegions.join(",");
  const initialTracksKey = initialTracks.join(",");
  const selectionRef = useRef(selection);
  selectionRef.current = selection;
  const hydrated = useRef(false);

  // Hydrate defaults / saved draft once blocks arrive, then reconcile after edits.
  useEffect(() => {
    if (!blocks.length) return;
    if (!hydrated.current) {
      hydrated.current = true;
      const hasDraft = draft !== null && typeof draft?.selection === "object";
      const fromDraft = sanitizeSelection(selectionRef.current, blockById);
      const next = hasDraft
        ? fromDraft
        : initialSelectionMap !== undefined
          ? sanitizeSelection(initialSelectionMap, blockById)
          : initialSelection(
              blockById,
              initialRegionsKey.split(",").filter(Boolean),
              initialTracksKey.split(",").filter(Boolean),
              initialHubs,
            );
      setSelection(next);
      setReady(true);
      const ids = Object.keys(next);
      const firstCn = ids.find((id) => blockById.get(id)?.board === "cn");
      const first = firstCn ?? ids[0];
      const boardOfFirst = first ? blockById.get(first)?.board : null;
      if (boardOfFirst) setActiveBoard(boardOfFirst);
    } else {
      setSelection((prev) => sanitizeSelection(prev, blockById));
    }
  }, [blocks, blockById, initialRegionsKey, initialTracksKey, initialHubs]);

  useEffect(() => {
    if (compact || !ready) return;
    try {
      localStorage.setItem(draftKey, JSON.stringify({ selection, excluded }));
    } catch {
      /* ignore quota errors */
    }
  }, [compact, ready, draftKey, selection, excluded]);

  const selectedBlocks = useMemo(
    () => blocks.filter((b) => (selection[b.id]?.length ?? 0) > 0),
    [blocks, selection],
  );
  const selectedPairs = useMemo(() => {
    const out: Array<{ block: BundleRegionBlock; topic: BundleTopicItem }> = [];
    for (const b of blocks) {
      const tids = selection[b.id];
      if (!tids?.length) continue;
      const set = new Set(tids);
      for (const t of b.topics) {
        if (set.has(t.id) && !t.hidden) out.push({ block: b, topic: t });
      }
    }
    return out;
  }, [blocks, selection]);
  const candidateSlugs = useMemo(() => {
    const seen = new Set<string>();
    const out: string[] = [];
    for (const { topic } of selectedPairs) {
      for (const s of topic.source_slugs) {
        if (!seen.has(s)) {
          seen.add(s);
          out.push(s);
        }
      }
    }
    return out;
  }, [selectedPairs]);
  const options = useMemo(
    () =>
      candidateSlugs.map((slug) => {
        const item = catalogBySlug.get(slug);
        return (
          item ?? {
            slug,
            name: slug,
            platform: slug,
            url: "",
            pack_name: "",
            location: "",
            tracks: [],
            regions: [],
            china_geo: [],
            installed: false,
            builtin: false,
          }
        );
      }),
    [candidateSlugs, catalogBySlug],
  );
  const selected = useMemo(
    () => candidateSlugs.filter((s) => !excluded.includes(s)),
    [candidateSlugs, excluded],
  );

  const regionMode = useMemo<"global" | "overseas_only" | "china_only">(() => {
    const tags = new Set<string>();
    for (const b of selectedBlocks) {
      if (b.board === "cn") tags.add("cn");
      else if (b.id === "hk-mo-tw") tags.add("hk");
      else tags.add("os");
    }
    if (!tags.size) return "global";
    if (tags.size === 1 && tags.has("cn")) return "china_only";
    if (tags.has("cn") || tags.has("hk")) return "global";
    return "overseas_only";
  }, [selectedBlocks]);

  const selectedTopicKeys = useMemo(() => {
    const out: string[] = [];
    for (const { topic } of selectedPairs) {
      const key = topic.builtin ? topic.id : topic.label;
      if (!out.includes(key)) out.push(key);
    }
    return out;
  }, [selectedPairs]);

  const preview = useMemo<ComposeBundleResponse | null>(() => {
    if (!selectedBlocks.length) return null;
    const regionLabels = selectedBlocks.map((b) => b.title);
    const topicLabels: string[] = [];
    for (const { topic } of selectedPairs) {
      if (!topicLabels.includes(topic.label)) topicLabels.push(topic.label);
    }
    if (!topicLabels.length) return null;
    const regShort =
      regionLabels.slice(0, 3).join(" · ") +
      (regionLabels.length > 3 ? ` 等${regionLabels.length}区` : "");
    const trkShort =
      topicLabels.slice(0, 3).join("/") +
      (topicLabels.length > 3 ? ` 等${topicLabels.length}域` : "");
    return {
      ok: true,
      dry_run: true,
      regions: selectedBlocks.map((b) => b.id),
      tracks: selectedTopicKeys,
      region_mode: regionMode,
      radar_name: `${regShort} · ${trkShort}雷达`.slice(0, 44),
      focus_topic: `${regionLabels.join("、")}地区的${topicLabels.join("、")}机会`,
      matched_count: candidateSlugs.length,
      sample_sources: options.map((s) => ({
        slug: s.slug,
        name: s.name,
        platform: s.platform,
        pack_name: s.pack_name,
      })),
    };
  }, [selectedBlocks, selectedPairs, selectedTopicKeys, regionMode, candidateSlugs, options]);

  useEffect(() => {
    if (!ready) return;
    onSelectionChange?.({
      regions: selectedBlocks.map((b) => b.id),
      tracks: selectedTopicKeys,
      includeGlobalHubs: !!selection["global"]?.length,
      excluded,
      selected,
      selection,
      preview,
    });
  }, [ready, selectedBlocks, selectedTopicKeys, selection, excluded, selected, preview, onSelectionChange]);

  const isInstalled=(slug:string)=>installed.includes(slug)||!!catalogBySlug.get(slug)?.installed;
  const updating = selected.filter(isInstalled).length;
  const matched = options.filter((s) =>
    (siteScope==="all" || (siteScope==="new"?!isInstalled(s.slug):siteScope==="chosen"?!excluded.includes(s.slug):isInstalled(s.slug))) &&
    [s.name, s.platform, s.slug, s.location]
      .join(" ")
      .toLowerCase()
      .includes(query.trim().toLowerCase()),
  );
  const pages = Math.ceil(matched.length / 6);
  useEffect(() => setPage(0), [query, candidateSlugs, siteScope]);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (page > 0 && page >= pages) setPage(Math.max(0, pages - 1));
  }, [pages, page]);

  const quickDelete = useMutation({
    mutationFn: (id: string) => api.deleteBundleRegion(id),
    onSuccess: (_d, id) => {
      const b = blockById.get(id);
      onToast?.(b ? `已删除「${b.title}」，可在板块下方恢复` : "已删除地区组合");
      void qc.invalidateQueries({ queryKey: ["starter-bundle-matrix"] });
    },
    onError: (e: Error) => onToast?.(e.message),
  });
  const restoreRegion = useMutation({
    mutationFn: (id: string) => api.updateBundleRegion(id, { hidden: false }),
    onSuccess: () => {
      onToast?.("已恢复地区组合");
      void qc.invalidateQueries({ queryKey: ["starter-bundle-matrix"] });
    },
    onError: (e: Error) => onToast?.(e.message),
  });
  const resetMut = useMutation({
    mutationFn: () => api.resetBundleCustomizations(),
    onSuccess: () => {
      onToast?.("已恢复初始地区与主题组合");
      void qc.invalidateQueries({ queryKey: ["starter-bundle-matrix"] });
    },
    onError: (e: Error) => onToast?.(e.message),
  });

  const probe = useMutation({
    mutationFn: () => api.probeSource(website.trim()),
    onSuccess: (r) => {
      if (!r.ok || !r.suggested_slug) {
        return onToast?.(r.error || "未识别到公开内容，请尝试添加列表页。");
      }
      if (extras.some((x) => x.suggested_slug === r.suggested_slug || x.resolved_url === r.resolved_url)) {
        return onToast?.("这个网站已在名单或我的来源中");
      }
      if (candidateSlugs.includes(r.suggested_slug)) {
        setExcluded((old) => old.filter((x) => x !== r.suggested_slug));
        setQuery(r.suggested_slug);
      } else if (installed.includes(r.suggested_slug) || catalogBySlug.get(r.suggested_slug)?.installed) {
        return onToast?.("已在我的来源中");
      } else {
        setExtras((prev) => [...prev, r]);
      }
      setWebsite("");
    },
    onError: (e: Error) => onToast?.(e.message),
  });

  const applyMut = useMutation({
    mutationFn: async () => {
      const res = selected.length
        ? await api.applyBundleSelection({
            source_slugs: selected,
            regions: selectedBlocks.map((b) => b.id),
            topics: selectedTopicKeys,
            apply_profile: applyProfile,
            replace_existing: replaceExisting,
          })
        : null;
      for (const extra of extras) {
        if (selected.includes(extra.suggested_slug)) {
          setExtras((prev) => prev.filter((x) => x !== extra));
          continue;
        }
        await api.createSource({
          slug: extra.suggested_slug,
          name: extra.suggested_name || extra.resolved_url,
          url: extra.resolved_url,
          platform: extra.suggested_platform,
          source_type: extra.source_type,
          config: extra.config,
        });
        setExtras((prev) => prev.filter((x) => x !== extra));
      }
      const sync = await api.syncAll();
      return { res, failed: sync.failed };
    },
    onSuccess: ({ res, failed }) => {
      setReplaceExisting(false);
      onToast?.(
        failed ? `已添加，${failed} 个来源同步失败，请查看「需检查」` : res?.message || "已添加并同步",
      );
      void qc.invalidateQueries({ queryKey: ["sources"] });
      void qc.invalidateQueries({ queryKey: ["briefing"] });
      void qc.invalidateQueries({ queryKey: ["source-packs"] });
      void qc.invalidateQueries({ queryKey: ["starter-bundle-matrix"] });
      void qc.invalidateQueries({ queryKey: ["external-links"] });
      void qc.invalidateQueries({ queryKey: ["settings"] });
      onApplied?.();
    },
    onError: (e: Error) => {
      void qc.invalidateQueries({ queryKey: ["sources"] });
      onToast?.("未全部完成，请在我的来源核对。" + e.message);
    },
  });

  const toggleBlock = (id: string) => {
    setSelection((prev) => {
      if (prev[id]?.length) {
        const next = { ...prev };
        delete next[id];
        return next;
      }
      const block = blockById.get(id);
      if (!block) return prev;
      const populated=block.topics.filter(t=>!t.hidden && t.source_count>0);
      const tids=(populated.length?populated:block.topics.filter(t=>!t.hidden)).map(t=>t.id);
      if (!tids.length) return prev;
      const next={...prev, [id]:tids};
      if(block.board==="cn" && id!=="cn-mainland" && block.builtin) delete next["cn-mainland"];
      if(id==="cn-mainland") for(const b of blocks) if(b.builtin && b.board==="cn" && b.id!==id) delete next[b.id];
      return next;
    });
  };

  const toggleTopic = (blockId: string, topicId: string) => {
    setSelection((prev) => {
      const cur = prev[blockId] ?? [];
      const nextTids = cur.includes(topicId) ? cur.filter((x) => x !== topicId) : [...cur, topicId];
      const next = { ...prev };
      if (nextTids.length) next[blockId] = nextTids;
      else delete next[blockId];
      return next;
    });
  };

  const applyBlockSet = (ids: string[]) => {
    setSelection(() => {
      const next: Record<string, string[]> = {};
      for (const id of ids) {
        const block = blockById.get(id);
        if (!block) continue;
        const populated=block.topics.filter(t=>!t.hidden && t.source_count>0);
        const tids=(populated.length?populated:block.topics.filter(t=>!t.hidden)).map(t=>t.id);
        if (tids.length) next[id] = tids;
      }
      return next;
    });
  };

  const toggleGlobalHubs = (checked: boolean) => {
    setSelection((prev) => {
      if (!checked) {
        if (!prev["global"]) return prev;
        const next = { ...prev };
        delete next["global"];
        return next;
      }
      const g = blockById.get("global");
      if (!g) return prev;
      const ids = g.topics.filter((t) => !t.hidden).map((t) => t.id);
      if (!ids.length) return prev;
      return { ...prev, global: ids };
    });
  };

  const presetDefs = useMemo(() => {
    const overseasIds = blocks
      .filter((b) => b.board === "overseas" && b.builtin && !["global","hk-mo-tw"].includes(b.id))
      .map((b) => b.id);
    const europe = ["eu-north", "eu-west", "eu-central", "eu-south"].filter((id) => blockById.has(id));
    const cnAll = blockById.has("cn-mainland") ? ["cn-mainland"] : blocks.filter((b) => b.board === "cn" && b.group === "地理大区").map((b) => b.id);
    return [
      { label: "中国大陆", ids: cnAll },
      { label: "大陆与港澳台", ids: [...cnAll, ...(blockById.has("hk-mo-tw") ? ["hk-mo-tw"] : [])] },
      { label: "欧洲", ids: europe },
      { label: "全部海外", ids: overseasIds },
    ];
  }, [blocks, blockById]);

  const deletedForBoard = (data?.deleted_regions ?? []).filter((d) => d.board === activeBoard);
  const globalSelected = !!selection["global"]?.length;
  const tabs = [
    ["city","热门城市"],["area","大区与全国"],["hk","港澳台"],["world","海外"],["custom","自定义"]
  ] as const;
  const groupOf=(b:BundleRegionBlock)=>!b.builtin?"custom":b.id==="hk-mo-tw"?"hk":b.id.startsWith("city-")?"city":b.board==="cn"?"area":"world";
  const visible=blocks.filter(b=>groupOf(b)===group);
  const editing=!compact && manage;


  const startEdit = (id: string) => setEditorBlockId(id);
  const closeEditor = () => {
    setCreating(false);
    setEditorBlockId(null);
  };
  const handleRegionSaved = () => {
    if (creating) setGroup("custom");
    void qc.invalidateQueries({ queryKey: ["starter-bundle-matrix"] });
    void qc.invalidateQueries({ queryKey: ["sources"] });
    void qc.invalidateQueries({ queryKey: ["source-packs"] });
  };

  return (
    <div className={compact ? "bundle-composer-compact atlas" : "card starter-bundle-section bw-composer atlas"}>
      {!compact && (
        <div className="row-between section-head bw-head" style={{ flexWrap: "wrap", gap: 10 }}>
          <div>
            <div className="section-title">
              <MapPin size={17} color="var(--accent)" /> 按地区和领域选来源
              <HelpTip title="组合来源" items={[
                {text:"城市和大区按来源覆盖范围归类。跨城市机构可能发布其他地点的岗位。"},
                {text:"选择具体城市或大区后，会取消「中国大陆（全部）」。各地区的领域可单独调整，重复来源只加入一次。"},
                {text:"编辑地区可以增删自定义领域与网站。移除地区不会卸载来源。"}
              ]}/>
            </div>
          </div>
          <div className="bw-head-actions">
            <button className="btn sm" aria-pressed={manage} onClick={()=>setManage(!manage)}>{manage?"完成":"编辑地区"}</button>
            <button type="button" className="btn sm" onClick={() => setCreating(true)}>
              <Plus size={13} /> 新建组合
            </button>
            {editing && data?.has_customizations && (
              <button
                type="button"
                className="btn sm"
                disabled={resetMut.isPending}
                onClick={() => {
                  if (
                    window.confirm(
                      "确定恢复初始地区、主题与名单？你新建的自定义地区会被移除，内置地区会回到默认。",
                    )
                  ) {
                    resetMut.mutate();
                  }
                }}
              >
                <RotateCcw size={13} /> 恢复初始组合
              </button>
            )}
          </div>
        </div>
      )}

      {/* Board switcher: 国内 / 海外 */}
      <div className="atlas-tabs" role="group" aria-label="地区分组">
        {tabs.map(([id,label])=><button type="button" key={id} aria-pressed={group===id}
          onClick={()=>{setGroup(id);setActiveBoard(id==="world"||id==="hk"?"overseas":"cn")}}>{label}</button>)}
      </div>
      <div className="atlas-picked">
        <strong>{selectedBlocks.length} 个地区 · {selected.length} 个来源</strong>
        {selectedBlocks.map(b=><button key={b.id} aria-label={"移除 "+b.title} onClick={()=>toggleBlock(b.id)}>{b.title} ×</button>)}
        {selectedBlocks.length>0 && <button className="source-link" onClick={()=>setSelection({})}>清空</button>}
      </div>
      {matrixQ.isError && <button className="btn" onClick={()=>void matrixQ.refetch()}>加载失败，点此重试</button>}
      {/* Quick presets */}
      <div className="composer-presets bw-presets">
        <span className="bw-presets-label">快速切换</span>
        {presetDefs.map((p) => (
          <button
            key={p.label}
            type="button"
            className="composer-preset-chip"
            disabled={!p.ids.length}
            onClick={() => {applyBlockSet(p.ids);setExcluded([...restricted]);setGroup(p.ids.includes("cn-mainland")?"area":"world");setActiveBoard(p.ids.includes("cn-mainland")?"cn":"overseas")}}
          >
            {p.label}
          </button>
        ))}
      </div>

      {/* Sections of the active board */}
      {visible.length ? (
          <div key={group} className="bw-section">
            <div
              className={`region-bundle-grid ${compact ? "compact" : ""} ${
                editing ? "atlas-editing" : ""
              }`}
            >
              {visible.map((b) => {
                const active = (selection[b.id]?.length ?? 0) > 0;

                return (
                  <div
                    key={b.id}
                    className={`region-bundle-tile bw-tile ${active ? "active" : ""} ${
                      b.installed_count > 0 && b.installed_count >= b.source_count && b.source_count > 0
                        ? "installed"
                        : ""
                    }`}
                  >
                    <button
                      type="button"
                      className="rbt-main"
                      onClick={() => toggleBlock(b.id)}
                      aria-pressed={active}
                      title={b.subtitle || b.countries}
                    >
                      <div className="rbt-top">
                        <span className="rbt-title">
                          <span>{b.title}</span>
                        </span>
                        <span className="atlas-total">{active && <Check size={14}/>} {b.source_count}</span>
                      </div>
                      {["area","world","hk"].includes(group) && <small>{b.countries}</small>}
                    </button>
                    {editing && (
                      <div className="rbt-actions">
                        <button
                          type="button"
                          className="rbt-act"
                          title="编辑名单"
                          aria-label={`配置 ${b.title} 的主题与名单`}
                          onClick={() => startEdit(b.id)}
                        >
                          <Settings2 size={12} />
                        </button>
                        <button
                          type="button"
                          className="rbt-act danger"
                          title="删除该地区组合"
                          aria-label={`删除 ${b.title} 地区组合`}
                          disabled={quickDelete.isPending}
                          onClick={() => {
                            const msg = b.builtin
                              ? `确定删除「${b.title}」地区组合？可在板块下方「已删除的地区」中恢复。`
                              : `确定删除自定义地区「${b.title}」？已添加的来源不会被移除。`;
                            if (window.confirm(msg)) quickDelete.mutate(b.id);
                          }}
                        >
                          <Trash2 size={12} />
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
      ) : (
        <p className="muted bw-empty-board">
          {matrixQ.isLoading ? "正在加载地区组合…" : "点击「新建组合」，为常用地区保存一份网站名单。"}
        </p>
      )}

      {deletedForBoard.length > 0 && !compact && (
        <div className="bw-deleted-row">
          <span className="muted">已删除的地区：</span>
          {deletedForBoard.map((d) => (
            <button
              key={d.id}
              type="button"
              className="bw-restore-chip"
              disabled={restoreRegion.isPending}
              title="点击恢复该地区组合"
              onClick={() => restoreRegion.mutate(d.id)}
            >
              {d.emoji} {d.title} · 恢复
            </button>
          ))}
        </div>
      )}

      {/* Selected regions with per-topic toggles */}
      <div className="composer-step-head bw-selected-head" style={{ marginTop: 14 }}>
        <span className="composer-step-title">
          <Sparkles size={13} color="var(--accent)" /> 各地区关注的领域
          {!compact && <span className="muted bw-step-hint"></span>}
        </span>
        <label className="composer-inline-check">
          <input
            type="checkbox"
            checked={globalSelected}
            onChange={(e) => toggleGlobalHubs(e.target.checked)}
          />
          包含跨地区来源
        </label>
      </div>

      {selectedBlocks.length === 0 ? (
        <p className="muted bw-no-selection">
          选一个地区，再挑选你感兴趣的领域。
        </p>
      ) : (
        <div className="bw-selected-panel">
          {selectedBlocks.map((b) => {
            const tids = selection[b.id] ?? [];
            const visibleTopics = b.topics.filter((t) => !t.hidden && (t.source_count>0 || tids.includes(t.id)));
            return (
              <div className="bw-sel-block" key={b.id}>
                <div className="bw-sel-head">
                  <span className="bw-sel-title">
                    <strong>{b.title}</strong>
                  </span>
                  {b.board !== activeBoard && b.id !== "hk-mo-tw" && (
                    <span className="bw-board-tag">
                      {b.id==="hk-mo-tw"?"港澳台":b.board==="cn"?"大陆":"海外"}
                    </span>
                  )}
                  {!compact && b.countries !== b.title && <span className="muted bw-sel-range">{b.countries}</span>}
                  <span className="bw-sel-spacer" />
                  {!compact && (
                    <button type="button" className="source-link" onClick={() => startEdit(b.id)}>
                      编辑名单
                    </button>
                  )}
                  <button type="button" className="source-link" onClick={() => toggleBlock(b.id)}>
                    移除
                  </button>
                </div>
                <div className="bw-topic-chips">
                  {visibleTopics.map((t) => {
                    const on = tids.includes(t.id);
                    return (
                      <button
                        key={t.id}
                        type="button"
                        className={`bw-topic-chip ${on ? "on" : ""}`}
                        aria-pressed={on}
                        title={`${t.label} · ${t.source_count} 个来源${
                          t.is_custom_list ? " · 自定义名单" : ""
                        }`}
                        onClick={() => toggleTopic(b.id, t.id)}
                      >
                        {on && <Check size={11} />} {t.label}{" "}
                        <small>{t.source_count}</small>
                      </button>
                    );
                  })}
                  {!compact && (
                    <button
                      type="button"
                      className="bw-topic-chip add"
                      onClick={() => startEdit(b.id)}
                    >
                      + 添加 / 编辑主题
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {compact && (
        <button
          className="wizard-sites"
          aria-expanded={showSites}
          onClick={() => setShowSites(!showSites)}
        >
          <span>已选 {selected.length} 个网站</span>
          {showSites ? "收起" : "核对名单"}
        </button>
      )}
      <div hidden={!showSites} className="site-editor">
        {!compact && <div className="atlas-tabs scopes" role="group" aria-label="名单范围">
          {[["all","全部"],["new","未添加"],["installed","已添加"],["chosen","本次勾选"]].map(([id,text])=>
            <button key={id} aria-pressed={siteScope===id} onClick={()=>setSiteScope(id)}>{text}</button>)}
        </div>}
        <div className="site-line">
          <strong>网站名单 · 已选 {selected.length + extras.length}</strong>
          {!compact && updating > 0 && !replaceExisting && (
            <button className="source-link" onClick={() => setExcluded(old => [...new Set([...old, ...candidateSlugs.filter(isInstalled)])])}>
              只保留未添加的网站
            </button>
          )}
          {!compact && (
            <button
              className="source-link"
              onClick={() => {
                setSelection(
                  initialSelection(
                    blockById,
                    initialRegionsKey.split(",").filter(Boolean),
                    initialTracksKey.split(",").filter(Boolean),
                    initialHubs,
                  ),
                );
                setExcluded([...restricted]);
                setSiteScope("all");
                setQuery("");
                setReplaceExisting(false);
                setApplyProfile(false);
              }}
            >
              恢复默认筛选
            </button>
          )}
        </div>
        <div className="site-line">
          <input
            className="input"
            type="search"
            placeholder="搜索网站或机构"
            aria-label="搜索网站或机构"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button
            className="source-link"
            disabled={!matched.length}
            onClick={() => setExcluded((old) => old.filter((x) => !matched.some((s) => s.slug === x)))}
          >
            选中{query || siteScope!=="all" ? "结果" : "全部"}
          </button>
          <button
            className="source-link"
            disabled={!matched.length}
            onClick={() =>
              setExcluded((old) => Array.from(new Set([...old, ...matched.map((s) => s.slug)])))
            }
          >
            取消{query || siteScope!=="all" ? "结果" : "全部"}
          </button>
        </div>
        {matched.slice(page * 6, page * 6 + 6).map((s) => (
          <label className="site-row" key={s.slug}>
            <input
              type="checkbox"
              checked={!excluded.includes(s.slug)}
              onChange={() =>
                setExcluded((old) =>
                  old.includes(s.slug) ? old.filter((x) => x !== s.slug) : [...old, s.slug],
                )
              }
            />
            <span>{restricted.includes(s.slug) && <small title="上次检查返回 403，建议先在浏览器打开">访问受限 · </small>}{s.name.replace(/哨兵/g, "")}<small className="atlas-host">{s.url.split("/")[2]}{s.location?" · "+s.location:""}</small></span>
            {(installed.includes(s.slug) || catalogBySlug.get(s.slug)?.installed) && (
              <small>已添加</small>
            )}
          </label>
        ))}
        {!matched.length && (
          <p className="muted">
            {matrixQ.isLoading
              ? "正在加载…"
              : query
                ? "没有匹配的网站"
                : selectedBlocks.length
                  ? "当前选择没有匹配来源"
                  : "请先选择地区与主题"}
          </p>
        )}
        {pages > 1 && (
          <div className="site-line">
            <span className="muted">{matched.length} 个网站</span>
            <button className="source-link" disabled={!page} onClick={() => setPage(page - 1)}>
              上一页
            </button>
            <span>
              {page + 1} / {pages}
            </span>
            <button
              className="source-link"
              disabled={page + 1 >= pages}
              onClick={() => setPage(page + 1)}
            >
              下一页
            </button>
          </div>
        )}
        {!compact && (
          <>
            {extras.map((x) => (
              <div className="site-row" key={x.suggested_slug}>
                <span>
                  {x.suggested_name} · {x.resolved_url}
                </span>
                <button
                  className="source-link"
                  disabled={applyMut.isPending}
                  onClick={() => setExtras((old) => old.filter((v) => v !== x))}
                >
                  移除
                </button>
              </div>
            ))}
            <div className="site-line">
              <input
                className="input"
                type="url"
                aria-label="自定义网址"
                placeholder="粘贴其他网站的网址"
                value={website}
                disabled={probe.isPending}
                onChange={(e) => setWebsite(e.target.value)}
              />
              <button
                className="btn sm"
                disabled={
                  probe.isPending ||
                  applyMut.isPending ||
                  !/^https?:[/][/]/i.test(website.trim())
                }
                onClick={() => probe.mutate()}
              >
                {probe.isPending ? "识别中…" : "识别并加入"}
              </button>
            </div>
            <p className="muted">
              勾选进度保存在当前浏览器。要长期保存这份名单，请用「新建组合」。
            </p>
            <details className="guide-line">
              <summary>高级选项</summary>
              <label className="check-row">
                <input
                  type="checkbox"
                  checked={applyProfile}
                  onChange={(e) => setApplyProfile(e.target.checked)}
                />
                更新看板名称和偏好
              </label>
              <label className="check-row">
                <input
                  type="checkbox"
                  checked={replaceExisting}
                  onChange={(e) => setReplaceExisting(e.target.checked)}
                />
                删除其他来源、关联机会与备注
              </label>
            </details>
            {replaceExisting && (
              <p role="alert" style={{ color: "var(--danger)" }}>
                将删除未选来源及其关联记录。
              </p>
            )}
          </>
        )}
      </div>
      {matrixQ.isError && <p role="alert">无法读取地区与主题配置，请检查服务后重试。</p>}
      {!compact && (
        <p className="muted" style={{ fontSize: 12 }}>
          {updating ? `将更新并启用 ${updating} 个已有来源。取消勾选可保留手动设置。` : "保留已有来源和手动设置。"}
        </p>
      )}

      {/* Live preview & apply bar */}
      <div className="composer-action-bar">
        <div style={{ minWidth: 0, flex: 1 }}>
          {selectedBlocks.length === 0 ? (
            <div className="muted" style={{ fontSize: 12.5 }}>
              请选择至少一个地区和主题
            </div>
          ) : (
            <>
              <div style={{ fontSize: 13, fontWeight: 700 }}>
                匹配 <span style={{ color: "var(--accent)" }}>{candidateSlugs.length}</span> 个来源
                <span className="muted" style={{ fontWeight: 500 }}>
                  {" "}
                  · 已勾选 {selected.length}
                </span>
                {!compact && applyProfile && preview?.radar_name ? ` · ${preview.radar_name}` : ""}
              </div>
              {selected.length > 0 && (
                <div className="muted" style={{ fontSize: 11.5, marginTop: 2 }}>
                  涵盖：
                  {selected
                    .slice(0, 5)
                    .map((slug) => catalogBySlug.get(slug)?.platform || slug)
                    .join(" · ")}
                  {selected.length > 5 ? " 等" : ""}
                </div>
              )}
            </>
          )}
        </div>

        {!compact && (
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn primary"
              disabled={
                (!selectedBlocks.length && !extras.length) ||
                (!selected.length && (!extras.length || replaceExisting || applyProfile)) ||
                applyMut.isPending ||
                probe.isPending
              }
              onClick={() => {
                if (
                  replaceExisting &&
                  !window.confirm(
                    `现有 ${existingSourcesCount} 个来源。将删除未勾选的来源及关联机会、收藏和备注。手动添加的单条机会保留。确定继续？`,
                  )
                ) {
                  return;
                }
                if (!replaceExisting && updating && !window.confirm(
                  `已选的 ${updating} 个已有来源将重新启用，内置来源会恢复包内配置。要保留手动修改，请取消并选择「只保留未添加的网站」。继续吗？`
                )) return;
                applyMut.mutate();
              }}
            >
              <PackagePlus size={14} />
              {applyMut.isPending ? "正在添加…" : `添加并同步 (${selected.length + extras.length})`}
            </button>
          </div>
        )}
      </div>

      {!compact && (
        <BundleRegionEditor
          open={!!editorBlockId || creating}
          mode={creating ? "create" : "edit"}
          block={editorBlockId ? blockById.get(editorBlockId) ?? null : null}
          defaultBoard={activeBoard}
          catalog={catalog}
          onClose={closeEditor}
          onSaved={handleRegionSaved}
          onToast={onToast}
          onCatalogChanged={() => {
            void qc.invalidateQueries({ queryKey: ["starter-bundle-matrix"] });
          }}
        />
      )}
    </div>
  );
}
