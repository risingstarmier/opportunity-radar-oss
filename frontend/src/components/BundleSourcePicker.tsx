import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Check, Link2, Search, X } from "lucide-react";
import { api } from "../api";
import type { BundleCatalogItem } from "../types";

interface Props {
  open: boolean;
  title: string;
  catalog: BundleCatalogItem[];
  selected: string[];
  onClose: () => void;
  onConfirm: (slugs: string[]) => void;
  onToast?: (msg: string) => void;
  onCatalogChanged?: () => void;
}

const TRACK_LABELS: Record<string, string> = {
  astronomy: "天文",
  physics: "物理",
  cs: "计算机",
  ai: "人工智能",
  career: "就业",
};

export function BundleSourcePicker({
  open,
  title,
  catalog,
  selected,
  onClose,
  onConfirm,
  onToast,
  onCatalogChanged,
}: Props) {
  const [picked, setPicked] = useState<string[]>(selected);
  const [query, setQuery] = useState("");
  const [url, setUrl] = useState("");
  const [added, setAdded] = useState<BundleCatalogItem[]>([]);
  const [localError, setLocalError] = useState("");
  const searchRef = useRef<HTMLInputElement>(null);
  const selectedKey = selected.join(",");

  useEffect(() => {
    if (!open) return;
    setPicked(selectedKey ? selectedKey.split(",") : []);
    setQuery("");
    setUrl("");
    setAdded([]);
    setLocalError("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, selectedKey]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const allItems = useMemo(() => {
    const known = new Set(catalog.map((c) => c.slug));
    return [...catalog, ...added.filter((a) => !known.has(a.slug))];
  }, [catalog, added]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const base = !q
      ? allItems
      : allItems.filter((item) =>
          [
            item.name,
            item.platform,
            item.slug,
            item.location,
            item.pack_name,
            ...item.tracks.map((t) => TRACK_LABELS[t] ?? t),
          ]
            .join(" ")
            .toLowerCase()
            .includes(q),
        );
    const pickedSet = new Set(picked);
    return [
      ...base.filter((i) => pickedSet.has(i.slug)),
      ...base.filter((i) => !pickedSet.has(i.slug)),
    ];
  }, [allItems, query, picked]);

  const probe = useMutation({
    mutationFn: (target: string) => api.probeSource(target),
    onSuccess: async (r, target) => {
      if (!r.ok || !r.suggested_slug) {
        setLocalError(r.error || "未识别到公开内容，请尝试粘贴列表页。");
        return;
      }
      const existing = allItems.find((i) => i.slug === r.suggested_slug);
      if (existing) {
        setPicked((prev) => (prev.includes(existing.slug) ? prev : [...prev, existing.slug]));
        setUrl("");
        setLocalError("");
        return;
      }
      try {
        await api.createSource({
          slug: r.suggested_slug,
          name: r.suggested_name || r.resolved_url,
          platform: r.suggested_platform,
          source_type: r.source_type,
          url: r.resolved_url || target,
          config: r.config,
          lifecycle_status: "PAUSED",
        });
        const item: BundleCatalogItem = {
          slug: r.suggested_slug,
          name: r.suggested_name || r.resolved_url,
          platform: r.suggested_platform || r.suggested_name || "",
          url: r.resolved_url || target,
          pack_name: "",
          location: "",
          tracks: [],
          regions: [],
          china_geo: [],
          installed: true,
          builtin: false,
        };
        setAdded((prev) => [...prev, item]);
        setPicked((prev) => (prev.includes(item.slug) ? prev : [...prev, item.slug]));
        setUrl("");
        setLocalError("");
        onToast?.("已创建来源并加入名单，应用后启用");
        onCatalogChanged?.();
      } catch (e) {
        setLocalError((e as Error).message);
      }
    },
    onError: (e: Error) => setLocalError(e.message),
  });

  if (!open) return null;

  const toggle = (slug: string) =>
    setPicked((prev) => (prev.includes(slug) ? prev.filter((s) => s !== slug) : [...prev, slug]));
  const selectAllFiltered = () =>
    setPicked((prev) => Array.from(new Set([...prev, ...filtered.map((i) => i.slug)])));
  const clearAll = () => setPicked([]);

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={onClose}
    >
      <div className="wizard-modal modal-pop bw-picker-modal" onClick={(e) => e.stopPropagation()}>
        <div className="row-between bw-modal-head">
          <div className="bw-modal-title">
            <Search size={15} color="var(--accent)" />
            <strong>{title}</strong>
          </div>
          <button type="button" className="btn sm" onClick={onClose} aria-label="关闭">
            <X size={13} />
          </button>
        </div>

        <div className="bw-picker-search">
          <input
            ref={searchRef}
            className="input"
            type="search"
            placeholder="搜索来源名称、平台、地点或主题"
            aria-label="搜索来源"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <span className="muted">共 {filtered.length} 个可选</span>
        </div>

        <div className="bw-picker-legend muted">
          请勾选该主题的名单（已选来源置顶）。内置来源未安装时会随名单一并安装，已添加来源会保持启用。
        </div>

        <div className="bw-picker-list" role="group" aria-label="候选来源">
          {filtered.map((item) => {
            const on = picked.includes(item.slug);
            const meta = [
              item.location,
              item.tracks.length
                ? item.tracks.map((t) => TRACK_LABELS[t] ?? t).join("/")
                : "",
            ]
              .filter(Boolean)
              .join(" · ");
            return (
              <label className={`bw-pick-row ${on ? "on" : ""}`} key={item.slug}>
                <input
                  type="checkbox"
                  checked={on}
                  onChange={() => toggle(item.slug)}
                />
                <span className="bw-pick-main">
                  <span className="bw-pick-name">
                    {item.name.replace(/哨兵/g, "")}
                    {item.installed && <small>已添加</small>}
                  </span>
                  {meta && <span className="bw-pick-meta">{meta}</span>}
                </span>
              </label>
            );
          })}
          {!filtered.length && (
            <p className="muted bw-pick-empty">没有匹配的来源，可换个关键词或粘贴网址新增。</p>
          )}
        </div>

        <div className="bw-picker-url">
          <Link2 size={13} color="var(--muted)" />
          <input
            className="input"
            type="url"
            placeholder="粘贴任意网站网址，识别后创建来源并加入名单"
            aria-label="粘贴网址新增来源"
            value={url}
            disabled={probe.isPending}
            onChange={(e) => setUrl(e.target.value)}
          />
          <button
            type="button"
            className="btn sm"
            disabled={probe.isPending || !/^https?:[/][/]/i.test(url.trim())}
            onClick={() => probe.mutate(url.trim())}
          >
            {probe.isPending ? "识别中…" : "识别并加入"}
          </button>
        </div>
        {localError && (
          <p role="alert" className="bw-error">
            {localError}
          </p>
        )}

        <div className="bw-modal-foot">
          <span className="muted">已选 {picked.length} 个来源</span>
          <div className="bw-foot-actions">
            <button
              type="button"
              className="btn sm"
              disabled={!filtered.length}
              onClick={selectAllFiltered}
            >
              全选当前
            </button>
            <button type="button" className="btn sm" disabled={!picked.length} onClick={clearAll}>
              清空
            </button>
            <button type="button" className="btn sm" onClick={onClose}>
              取消
            </button>
            <button
              type="button"
              className="btn sm primary"
              onClick={() => {
                onConfirm(picked);
                onClose();
              }}
            >
              <Check size={13} /> 确定名单
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
