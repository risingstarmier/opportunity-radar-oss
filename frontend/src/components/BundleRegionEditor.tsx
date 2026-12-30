import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { ListChecks, Plus, RotateCcw, Save, Trash2, X } from "lucide-react";
import { api } from "../api";
import type {
  BundleCatalogItem,
  BundleRegionBlock,
  BundleRegionUpdatePayload,
} from "../types";
import { BundleSourcePicker } from "./BundleSourcePicker";

interface Props {
  open: boolean;
  mode: "edit" | "create";
  block?: BundleRegionBlock | null;
  defaultBoard?: "cn" | "overseas";
  catalog: BundleCatalogItem[];
  onClose: () => void;
  onSaved: () => void;
  onToast?: (msg: string) => void;
  onCatalogChanged?: () => void;
}

interface DraftTopic {
  key: string;
  id: string;
  emoji: string;
  label: string;
  desc: string;
  builtin: boolean;
  hidden: boolean;
  isNew: boolean;
  source_slugs: string[];
  default_source_slugs: string[];
  initial_custom_list: boolean;
  custom_list: boolean;
}

export function BundleRegionEditor({
  open,
  mode,
  block = null,
  defaultBoard = "cn",
  catalog,
  onClose,
  onSaved,
  onToast,
  onCatalogChanged,
}: Props) {
  const [title, setTitle] = useState("");
  const [emoji, setEmoji] = useState("📍");
  const [countries, setCountries] = useState("");
  const [subtitle, setSubtitle] = useState("");
  const [board, setBoard] = useState<"cn" | "overseas">("cn");
  const [topics, setTopics] = useState<DraftTopic[]>([]);
  const [pickerKey, setPickerKey] = useState<string | null>(null);
  const [localError, setLocalError] = useState("");
  const newSeq = useRef(0);
  const wasOpen = useRef(false);

  const makeNewTopic = (): DraftTopic => {
    newSeq.current += 1;
    return {
      key: `new-${newSeq.current}`,
      id: "",
      emoji: "✨",
      label: "",
      desc: "",
      builtin: false,
      hidden: false,
      isNew: true,
      source_slugs: [],
      default_source_slugs: [],
      initial_custom_list: false,
      custom_list: true,
    };
  };

  useEffect(() => {
    if (open && !wasOpen.current) {
      setLocalError("");
      setPickerKey(null);
      if (mode === "edit" && block) {
        setTitle(block.title);
        setEmoji(block.emoji);
        setCountries(block.countries);
        setSubtitle(block.subtitle);
        setBoard(block.board);
        setTopics(
          block.topics.map((t, idx) => ({
            key: t.id || `k-${idx}`,
            id: t.id,
            emoji: t.emoji,
            label: t.label,
            desc: t.desc ?? "",
            builtin: !!t.builtin,
            hidden: !!t.hidden,
            isNew: false,
            source_slugs: [...t.source_slugs],
            default_source_slugs: [...(t.default_source_slugs ?? [])],
            initial_custom_list: !!t.is_custom_list,
            custom_list: !!t.is_custom_list,
          })),
        );
      } else {
        setTitle("");
        setEmoji("📍");
        setCountries("");
        setSubtitle("");
        setBoard(defaultBoard);
        setTopics([makeNewTopic()]);
      }
    }
    wasOpen.current = open;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, mode, block, defaultBoard]);

  useEffect(() => {
    if (!open || pickerKey) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose, pickerKey]);

  const catalogBySlug = useMemo(() => {
    const map = new Map<string, BundleCatalogItem>();
    for (const item of catalog) map.set(item.slug, item);
    return map;
  }, [catalog]);

  const updateTopic = (key: string, patch: Partial<DraftTopic>) => {
    setTopics((prev) => prev.map((t) => (t.key === key ? { ...t, ...patch } : t)));
  };

  const addTopic = () => setTopics((prev) => [...prev, makeNewTopic()]);

  const removeOrHideTopic = (topic: DraftTopic) => {
    if (topic.builtin) {
      updateTopic(topic.key, { hidden: !topic.hidden });
    } else {
      setTopics((prev) => prev.filter((t) => t.key !== topic.key));
    }
  };

  const pickerTopic = topics.find((t) => t.key === pickerKey) ?? null;

  const buildEditPayload = (target: BundleRegionBlock): BundleRegionUpdatePayload => {
    const visible = topics.filter((t) => !t.hidden);
    if (!target.builtin) {
      return {
        title: title.trim(),
        emoji: emoji.trim() || "📍",
        countries: countries.trim(),
        subtitle: subtitle.trim(),
        topics: visible.map((t) => ({
          ...(t.isNew ? {} : { id: t.id }),
          label: t.label.trim(),
          emoji: t.emoji.trim() || "✨",
          desc: t.desc.trim(),
          source_slugs: t.source_slugs,
        })),
      };
    }
    const topic_lists: Record<string, string[] | null> = {};
    for (const t of topics) {
      if (!t.builtin) continue;
      if (t.custom_list) topic_lists[t.id] = t.source_slugs;
      else if (t.initial_custom_list) topic_lists[t.id] = null;
    }
    return {
      title: title.trim(),
      emoji: emoji.trim() || target.emoji,
      countries: countries.trim(),
      subtitle: subtitle.trim(),
      hidden_topics: topics.filter((t) => t.builtin && t.hidden).map((t) => t.id),
      topic_lists,
      extra_topics: topics
        .filter((t) => !t.builtin && !t.hidden)
        .map((t) => ({
          ...(t.isNew ? {} : { id: t.id }),
          label: t.label.trim(),
          emoji: t.emoji.trim() || "✨",
          desc: t.desc.trim(),
          source_slugs: t.source_slugs,
        })),
    };
  };

  const saveMut = useMutation({
    mutationFn: async () => {
      if (mode === "create") {
        return api.createBundleRegion({
          board,
          title: title.trim(),
          emoji: emoji.trim() || "📍",
          countries: countries.trim(),
          subtitle: subtitle.trim(),
          topics: topics
            .filter((t) => !t.hidden)
            .map((t) => ({
              label: t.label.trim(),
              emoji: t.emoji.trim() || "✨",
              desc: t.desc.trim(),
              source_slugs: t.source_slugs,
            })),
        });
      }
      if (!block) throw new Error("未找到地区");
      return api.updateBundleRegion(block.id, buildEditPayload(block));
    },
    onSuccess: () => {
      onToast?.(mode === "create" ? "已创建地区组合" : "已保存地区配置");
      onSaved();
      onClose();
    },
    onError: (e: Error) => setLocalError(e.message),
  });

  const deleteMut = useMutation({
    mutationFn: async () => {
      if (!block) throw new Error("未找到地区");
      return api.deleteBundleRegion(block.id);
    },
    onSuccess: () => {
      onToast?.(
        block?.builtin
          ? `已删除「${block?.title}」，可在板块下方恢复或「恢复初始组合」`
          : `已删除自定义地区「${block?.title}」`,
      );
      onSaved();
      onClose();
    },
    onError: (e: Error) => setLocalError(e.message),
  });

  const handleSave = () => {
    if (!title.trim()) {
      setLocalError("请填写地区名称。");
      return;
    }
    const visible = topics.filter((t) => !t.hidden);
    if (!visible.length) {
      setLocalError("请至少保留一个领域主题。");
      return;
    }
    if (visible.some((t) => !t.label.trim())) {
      setLocalError("请填写每个主题的领域名称。");
      return;
    }
    setLocalError("");
    saveMut.mutate();
  };

  if (!open) return null;

  const busy = saveMut.isPending || deleteMut.isPending;

  return (
    <>
      <div
        className="modal-backdrop"
        role="dialog"
        aria-modal="true"
        aria-label={mode === "create" ? "新建地区组合" : `配置地区：${block?.title ?? ""}`}
        onClick={busy ? undefined : onClose}
      >
        <div className="wizard-modal modal-pop bw-editor-modal" onClick={(e) => e.stopPropagation()}>
          <div className="row-between bw-modal-head">
            <div className="bw-modal-title">
              <ListChecks size={15} color="var(--accent)" />
              <strong>{mode === "create" ? "新建地区组合" : `配置地区 · ${block?.title ?? ""}`}</strong>
            </div>
            <button type="button" className="btn sm" disabled={busy} onClick={onClose} aria-label="关闭">
              <X size={13} />
            </button>
          </div>

          <div className="bw-form-grid">
            {mode === "create" && (
              <div className="field-block bw-field-full">
                <label className="field-label">所属板块</label>
                <div className="bw-seg" role="group" aria-label="所属板块">
                  <button
                    type="button"
                    className={board === "cn" ? "active" : ""}
                    aria-pressed={board === "cn"}
                    onClick={() => setBoard("cn")}
                  >
                    🏮 国内
                  </button>
                  <button
                    type="button"
                    className={board === "overseas" ? "active" : ""}
                    aria-pressed={board === "overseas"}
                    onClick={() => setBoard("overseas")}
                  >
                    🌍 海外
                  </button>
                </div>
              </div>
            )}
            <div className="field-block bw-title-field">
              <label className="field-label" htmlFor="bw-ed-title">
                地区名称
              </label>
              <input
                id="bw-ed-title"
                className="input"
                value={title}
                maxLength={40}
                placeholder="例如：江浙沪 AI 圈"
                onChange={(e) => setTitle(e.target.value)}
              />
            </div>
            <div className="field-block bw-emoji-field">
              <label className="field-label" htmlFor="bw-ed-emoji">
                图标
              </label>
              <input
                id="bw-ed-emoji"
                className="input"
                value={emoji}
                maxLength={8}
                onChange={(e) => setEmoji(e.target.value)}
              />
            </div>
            <div className="field-block">
              <label className="field-label" htmlFor="bw-ed-countries">
                地区范围说明
              </label>
              <input
                id="bw-ed-countries"
                className="input"
                value={countries}
                maxLength={160}
                placeholder="例如：上海 / 杭州 / 南京"
                onChange={(e) => setCountries(e.target.value)}
              />
            </div>
            <div className="field-block">
              <label className="field-label" htmlFor="bw-ed-subtitle">
                简介（可选）
              </label>
              <textarea
                id="bw-ed-subtitle"
                className="input bw-textarea"
                rows={2}
                value={subtitle}
                maxLength={400}
                placeholder="一句话说明这个地区组合适合谁"
                onChange={(e) => setSubtitle(e.target.value)}
              />
            </div>
          </div>

          <div className="bw-editor-topics-head">
            <span className="composer-step-title">
              <Plus size={13} color="var(--accent)" /> 领域主题与名单
            </span>
            <button type="button" className="btn sm" disabled={busy} onClick={addTopic}>
              <Plus size={13} /> 添加主题 / 领域
            </button>
          </div>

          <div className="bw-editor-topics">
            {topics.map((t) => {
              const sampleNames = t.source_slugs.slice(0, 4).map((slug) => {
                const item = catalogBySlug.get(slug);
                return (item?.name ?? slug).replace(/哨兵/g, "");
              });
              return (
                <div
                  key={t.key}
                  className={`bw-editor-topic ${t.hidden ? "hidden-topic" : ""}`}
                >
                  <div className="bw-editor-topic-head">
                    {t.builtin ? (
                      <span className="bw-editor-topic-label">
                        {t.emoji} {t.label}
                        <small>内置</small>
                      </span>
                    ) : (
                      <span className="bw-editor-topic-inputs">
                        <input
                          className="input bw-emoji-input"
                          aria-label="主题图标"
                          value={t.emoji}
                          maxLength={8}
                          disabled={t.hidden || busy}
                          onChange={(e) => updateTopic(t.key, { emoji: e.target.value })}
                        />
                        <input
                          className="input"
                          aria-label="领域名称"
                          placeholder="领域 / 主题名称，如 机器人"
                          value={t.label}
                          maxLength={40}
                          disabled={t.hidden || busy}
                          onChange={(e) => updateTopic(t.key, { label: e.target.value })}
                        />
                      </span>
                    )}
                    <span className="bw-editor-topic-count muted">{t.source_slugs.length} 源</span>
                  </div>

                  {!t.hidden && (
                    <>
                      <div className="bw-topic-sources muted">
                        {sampleNames.length
                          ? sampleNames.join(" · ") + (t.source_slugs.length > 4 ? ` 等 ${t.source_slugs.length} 个` : "")
                          : "暂无来源，点击「选择名单」勾选。"}
                      </div>
                      <div className="bw-editor-topic-actions">
                        {t.builtin && t.custom_list && (
                          <button
                            type="button"
                            className="source-link"
                            disabled={busy}
                            onClick={() =>
                              updateTopic(t.key, {
                                source_slugs: [...t.default_source_slugs],
                                custom_list: false,
                              })
                            }
                          >
                            <RotateCcw size={11} style={{ verticalAlign: "-1px" }} /> 恢复默认名单
                          </button>
                        )}
                        <button
                          type="button"
                          className="source-link"
                          disabled={busy}
                          onClick={() => setPickerKey(t.key)}
                        >
                          <ListChecks size={12} style={{ verticalAlign: "-2px" }} /> 选择名单
                        </button>
                        <button
                          type="button"
                          className="source-link bw-danger-link"
                          disabled={busy}
                          onClick={() => removeOrHideTopic(t)}
                        >
                          <Trash2 size={12} style={{ verticalAlign: "-2px" }} />{" "}
                          {t.builtin ? "删除主题" : "移除主题"}
                        </button>
                      </div>
                    </>
                  )}
                  {t.hidden && (
                    <div className="bw-editor-topic-actions">
                      <span className="muted">已删除，该主题不会出现在地区块中。</span>
                      <button
                        type="button"
                        className="source-link"
                        disabled={busy}
                        onClick={() => updateTopic(t.key, { hidden: false })}
                      >
                        <RotateCcw size={11} style={{ verticalAlign: "-1px" }} /> 恢复主题
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {localError && (
            <p role="alert" className="bw-error">
              {localError}
            </p>
          )}

          <div className="bw-modal-foot">
            {mode === "edit" && block && (
              <button
                type="button"
                className="btn sm danger"
                disabled={busy}
                onClick={() => {
                  const msg = block.builtin
                    ? `确定删除「${block.title}」地区组合？可在「已删除的地区」或「恢复初始组合」中恢复。`
                    : `确定删除自定义地区「${block.title}」？已添加的来源不会被移除。`;
                  if (window.confirm(msg)) deleteMut.mutate();
                }}
              >
                <Trash2 size={13} /> 删除整个地区
              </button>
            )}
            <div className="bw-foot-actions">
              <button type="button" className="btn sm" disabled={busy} onClick={onClose}>
                取消
              </button>
              <button
                type="button"
                className="btn sm primary"
                disabled={busy}
                onClick={handleSave}
              >
                <Save size={13} /> {saveMut.isPending ? "保存中…" : mode === "create" ? "创建组合" : "保存配置"}
              </button>
            </div>
          </div>
        </div>
      </div>

      <BundleSourcePicker
        open={!!pickerTopic}
        title={
          pickerTopic
            ? `选择名单 · ${pickerTopic.label || "新主题"}`
            : "选择名单"
        }
        catalog={catalog}
        selected={pickerTopic?.source_slugs ?? []}
        onClose={() => setPickerKey(null)}
        onConfirm={(slugs) => {
          if (!pickerKey) return;
          const cur = topics.find((t) => t.key === pickerKey);
          if (!cur) return;
          const a = [...slugs].sort().join(",");
          const b = [...cur.source_slugs].sort().join(",");
          if (a === b) return;
          updateTopic(pickerKey, { source_slugs: slugs, custom_list: true });
        }}
        onToast={onToast}
        onCatalogChanged={onCatalogChanged}
      />
    </>
  );
}
