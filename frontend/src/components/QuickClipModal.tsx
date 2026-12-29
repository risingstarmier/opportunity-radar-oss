import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bookmark, ClipboardPaste, Copy, Link2, Sparkles, X } from "lucide-react";
import { api } from "../api";

interface Props {
  open: boolean;
  initialUrl?: string;
  initialText?: string;
  categories?: Array<{ key: string; label: string }>;
  onClose: () => void;
  onToast: (msg: string) => void;
}

export function buildBookmarkletCode(origin: string): string {
  const base = origin.replace(/\/+$/, "");
  return (
    `javascript:(function(){` +
    `var s=String(window.getSelection&&window.getSelection()||'').trim();` +
    `if(!s){s=(document.body&&document.body.innerText||'').replace(/\\s+/g,' ').slice(0,1800);}` +
    `var u='${base}/?clip_url='+encodeURIComponent(location.href)+'&clip_title='+encodeURIComponent(document.title||'')+'&clip_text='+encodeURIComponent(s.slice(0,1800));` +
    `window.open(u,'_blank');})();`
  );
}

export function QuickClipModal({ open, initialUrl = "", initialText = "", categories, onClose, onToast }: Props) {
  const qc = useQueryClient();
  const [url, setUrl] = useState(initialUrl);
  const [rawText, setRawText] = useState(initialText);
  const [catHint, setCatHint] = useState("");

  useEffect(() => {
    if (open) {
      setUrl(initialUrl);
      if (initialText) setRawText(initialText);
    }
  }, [open, initialUrl, initialText]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const clipMut = useMutation({
    mutationFn: () =>
      api.clipOpportunity({
        url: url.trim(),
        raw_text: rawText.trim(),
        category_hint: catHint,
      }),
    onSuccess: (res) => {
      onToast(res.message);
      setUrl("");
      setRawText("");
      void qc.invalidateQueries({ queryKey: ["briefing"] });
      void qc.invalidateQueries({ queryKey: ["sources"] });
      onClose();
    },
    onError: (e: Error) => onToast(e.message),
  });

  if (!open) return null;

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="settings-modal modal-pop" onClick={(e) => e.stopPropagation()}>
        <div className="row-between" style={{ marginBottom: 12 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 18, display: "flex", alignItems: "center", gap: 8 }}>
              <ClipboardPaste size={18} color="var(--accent)" /> 添加机会
            </h2>
            <div className="muted" style={{ fontSize: 12.5, marginTop: 2 }}>
              粘贴公开网页地址或招募正文，整理为机会卡片（适合公众号、社交帖子或需登录页面）。
            </div>
          </div>
          <button type="button" className="btn sm" onClick={onClose}>
            <X size={14} /> 关闭
          </button>
        </div>

        <div className="settings-body">
          <div className="field-block">
            <label className="field-label">
              <Link2 size={12} /> 官方链接（可选）
            </label>
            <input
              className="input"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://...（如为需登录页面，同时把正文贴到下方效果最佳）"
            />
          </div>

          <div className="field-block">
            <label className="field-label">招募 / 申请正文（可直接 Ctrl+V 粘贴一整段）</label>
            <textarea
              className="input"
              rows={6}
              value={rawText}
              onChange={(e) => setRawText(e.target.value)}
              placeholder="把网页、公众号、邮件里的项目介绍、截止日期、资助说明粘贴在这里…"
            />
          </div>

          {categories && categories.length > 0 && (
            <div className="field-block">
              <label className="field-label">项目类别（可选）</label>
              <select
                className="input"
                value={catHint}
                onChange={(e) => setCatHint(e.target.value)}
              >
                <option value="">自动识别</option>
                {categories.map((c) => (
                  <option key={c.key} value={c.key}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>
          )}

          <details className="adv-details">
            <summary className="muted" style={{ cursor: "pointer", fontSize: 12 }}>
              <Bookmark size={12} style={{ verticalAlign: "-2px", marginRight: 4 }} />
              浏览器书签 · 拖到书签栏后点击即可添加当前页面
            </summary>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 8, flexWrap: "wrap" }}>
              <a
                className="bookmarklet-btn"
                href={buildBookmarkletCode(window.location.origin)}
                onClick={(e) => {
                  e.preventDefault();
                  onToast("请把此按钮直接「拖拽」到浏览器书签栏，或点右侧复制代码新建书签");
                }}
                title="按住拖到浏览器顶部书签栏即可永久使用"
              >
                剪藏到机会雷达
              </a>
              <button
                type="button"
                className="btn sm"
                onClick={() => {
                  void navigator.clipboard.writeText(buildBookmarkletCode(window.location.origin));
                  onToast("已复制书签代码！在浏览器新建书签把网址粘贴为此代码即可");
                }}
              >
                <Copy size={12} /> 复制书签代码
              </button>
            </div>
          </details>

          <div className="settings-footer">
            <button type="button" className="btn" onClick={onClose}>
              取消
            </button>
            <button
              type="button"
              className="btn primary"
              disabled={clipMut.isPending || (!url.trim() && !rawText.trim())}
              onClick={() => clipMut.mutate()}
            >
              <Sparkles size={14} className={clipMut.isPending ? "spin" : ""} />
              {clipMut.isPending ? "正在保存…" : "保存项目"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
