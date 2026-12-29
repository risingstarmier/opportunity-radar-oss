import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ClipboardPaste, ExternalLink, Plus, Sparkles, Trash2, X } from "lucide-react";
import { api } from "../api";
import { safeExternalHref } from "../lib/opportunity";

const RECOMMENDED_LOGIN_PORTALS = [
  {
    name: "国家留学基金委 CSC 申报系统",
    platform: "CSC 留基委",
    url: "https://apply.csc.edu.cn/",
    note: "国家公派留学（攻博/联培/访学）官方网申入口；需实名登录填报。",
    badge: "官方网申 · 需登录",
  },
  {
    name: "中国研究生招生信息网（研招网）",
    platform: "研招网",
    url: "https://yz.chsi.com.cn/",
    note: "国内保研推免服务系统、统考报名与调剂唯一官方入口；需学信网账号登录。",
    badge: "国内升学 · 需登录",
  },
  {
    name: "AcademicJobsOnline 全球学术投递台",
    platform: "AJO",
    url: "https://academicjobsonline.org/ajo",
    note: "天文、物理、数学与计算机高校教职/博后/暑研推荐信与材料统一投递门户。",
    badge: "学术投递 · 需登录",
  },
  {
    name: "ResearchGate Jobs 科研课题组岗位",
    platform: "ResearchGate",
    url: "https://www.researchgate.net/jobs",
    note: "欧美课题组 PI 直接发布的 PhD / Postdoc 招募；登录后可直联作者并剪藏回看板。",
    badge: "科研社区 · 需登录",
  },
  {
    name: "小红书 · 暑研 / 全奖硕博经验与招人帖",
    platform: "小红书",
    url: "https://www.xiaohongshu.com/",
    note: "年轻导师与学长学姐常发一手招生帖；登录后复制正文点「贴入剪藏」即可入库。",
    badge: "社媒检索 · 需登录",
  },
  {
    name: "知乎 · 保研 / 留学 / AI 实验室招募搜索",
    platform: "知乎",
    url: "https://www.zhihu.com/",
    note: "国内实验室招生帖与申请时间线汇总；登录后可将单篇招募贴回看板。",
    badge: "社区经验 · 需登录",
  },
  {
    name: "UCAS 英国高校统一申请平台",
    platform: "UCAS UK",
    url: "https://www.ucas.com/",
    note: "英国高校课程查询与申请进度追踪官方平台。",
    badge: "英国申请 · 需登录",
  },
  {
    name: "The GradCafe 全球硕博录取结果库",
    platform: "GradCafe",
    url: "https://www.thegradcafe.com/",
    note: "查询全球高校历年 PhD / Master 面试与 Offer 发放时间线。",
    badge: "录取参考",
  },
];

export function QuickLinks({
  close,
  onToast,
  onOpenClip,
}: {
  close: () => void;
  onToast: (message: string) => void;
  onOpenClip?: (initialUrl?: string) => void;
}) {
  const qc = useQueryClient();
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = dialog.current!;
    if (!el.open) el.showModal();
    return () => {
      if (el.open) el.close();
    };
  }, []);

  const { data = [], isLoading, isError } = useQuery({
    queryKey: ["external-links"],
    queryFn: api.externalLinks,
  });
  const [notice, setNotice] = useState("");
  const [q, setQ] = useState("");
  const [openUrls, setOpenUrls] = useState<Record<string, boolean>>({});
  const [showAddExt, setShowAddExt] = useState(false);
  const [extName, setExtName] = useState("");
  const [extUrl, setExtUrl] = useState("");
  const [extNote, setExtNote] = useState("");

  const existingUrls = new Set(data.map((d) => d.url.replace(/\/+$/, "").toLowerCase()));
  const availablePresets = RECOMMENDED_LOGIN_PORTALS.filter(
    (p) => !existingUrls.has(p.url.replace(/\/+$/, "").toLowerCase()),
  );

  const links = data.filter((link) =>
    [link.name, link.platform, link.note, link.url, link.badge]
      .join(" ")
      .toLowerCase()
      .includes(q.trim().toLowerCase()),
  );

  const addExtMut = useMutation({
    mutationFn: (payload: { name: string; url: string; note: string; badge?: string; platform?: string }) =>
      api.addExternalLink({
        name: payload.name.trim(),
        platform: payload.platform,
        url: payload.url.trim(),
        note: payload.note.trim() || "手动添加的常用外部入口",
        badge: payload.badge || "快捷外链",
      }),
    onSuccess: (_res, vars) => {
      onToast(`已添加快捷链接「${vars.name.trim()}」`);
      setNotice(`已添加「${vars.name.trim()}」`);
      setExtName("");
      setExtUrl("");
      setExtNote("");
      setShowAddExt(false);
      void qc.invalidateQueries({ queryKey: ["external-links"] });
      void qc.invalidateQueries({ queryKey: ["briefing"] });
    },
    onError: (e: Error) => setNotice(e.message),
  });

  const delExtMut = useMutation({
    mutationFn: (url: string) => api.deleteExternalLink(url),
    onSuccess: () => {
      setNotice("已移除链接");
      void qc.invalidateQueries({ queryKey: ["external-links"] });
      void qc.invalidateQueries({ queryKey: ["briefing"] });
    },
    onError: (e: Error) => setNotice(e.message),
  });

  const toggleDetail = (url: string) =>
    setOpenUrls((prev) => ({ ...prev, [url]: !prev[url] }));

  return (
    <dialog
      className="link-drawer"
      ref={dialog}
      aria-label="快捷链接"
      onCancel={close}
      onClick={(e) => {
        if (e.target === dialog.current) close();
      }}
    >
      <div className="link-content">
        <div className="row-between">
          <h2>快捷链接</h2>
          <button type="button" className="btn sm" onClick={close}>
            <X size={14} /> 关闭
          </button>
        </div>
        <p className="muted" style={{ marginTop: 0, marginBottom: 12, fontSize: 13 }}>
          收录需登录或反爬网站的直达入口。点左侧名称一键直达原网页，点右侧「说明」展开介绍或剪藏。
        </p>

        <div className="row-between" style={{ gap: 8 }}>
          <input
            className="input"
            type="search"
            placeholder="搜索名称、平台或地区…"
            aria-label="搜索快捷链接"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <button
            type="button"
            className="btn primary"
            style={{ flexShrink: 0 }}
            onClick={() => setShowAddExt(!showAddExt)}
          >
            {showAddExt ? "收起" : "添加"}
          </button>
        </div>

        {showAddExt && (
          <div className="ext-add-form fade-in" style={{ marginBottom: 12 }}>
            <input
              className="input"
              value={extName}
              onChange={(e) => setExtName(e.target.value)}
              placeholder="名称（如：CSC 申报系统 / Boss直聘）"
            />
            <input
              className="input"
              value={extUrl}
              onChange={(e) => setExtUrl(e.target.value)}
              placeholder="网址 https://..."
            />
            <input
              className="input"
              value={extNote}
              onChange={(e) => setExtNote(e.target.value)}
              placeholder="简短备注（如：需登录查看岗位）"
            />
            <button
              type="button"
              className="btn primary sm"
              disabled={!extName.trim() || !extUrl.trim().startsWith("http") || addExtMut.isPending}
              onClick={() =>
                addExtMut.mutate({
                  name: extName,
                  url: extUrl,
                  note: extNote,
                })
              }
            >
              {addExtMut.isPending ? "添加中…" : "确认添加"}
            </button>
          </div>
        )}

        {availablePresets.length > 0 && (
          <details className="ql-recommend-box">
            <summary>
              <Sparkles size={13} /> 常见需登录入口推荐（{availablePresets.length}）
            </summary>
            <div className="ql-preset-list">
              {availablePresets.map((p) => (
                <div key={p.url} className="ql-preset-item">
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <div className="ql-preset-title">{p.name}</div>
                    <div className="muted" style={{ fontSize: 12 }}>{p.note}</div>
                  </div>
                  <button
                    type="button"
                    className="btn sm"
                    disabled={addExtMut.isPending}
                    onClick={() => addExtMut.mutate(p)}
                  >
                    <Plus size={12} /> 加入
                  </button>
                </div>
              ))}
            </div>
          </details>
        )}

        {notice && <p role="status" className="ql-notice">{notice}</p>}
        {isLoading ? (
          <p className="muted">正在读取…</p>
        ) : isError ? (
          <p className="muted">无法读取链接，请重新打开。</p>
        ) : !links.length ? (
          <p className="muted">未找到匹配的快捷链接。</p>
        ) : null}

        <div className="ql-list">
          {links.map((link) => {
            const shortLabel = link.custom ? link.name : link.name.split(" · ")[0];
            const expanded = Boolean(openUrls[link.url]);
            const href = safeExternalHref(link.url);
            return (
              <div key={link.url} className={`ql-row ${expanded ? "is-open" : ""}`}>
                <div className="ql-compact-bar">
                  <a
                    href={href}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="ql-direct-link"
                    title={`直达 ${link.name}`}
                  >
                    <span className="ql-short-name">{shortLabel}</span>
                    {link.badge && <span className="ql-mini-badge">{link.badge}</span>}
                    <ExternalLink size={12} className="ql-jump-icon" />
                  </a>
                  <button
                    type="button"
                    className="ql-expand-btn"
                    aria-expanded={expanded}
                    onClick={() => toggleDetail(link.url)}
                  >
                    说明 <ChevronDown size={13} className={expanded ? "rot" : ""} />
                  </button>
                </div>
                {expanded && (
                  <div className="link-note fade-in">
                    <strong>{link.name}</strong>
                    <p>{link.note}</p>
                    <div className="ql-url-line muted">{link.url}</div>
                    <div className="row-between" style={{ marginTop: 10, marginBottom: 0, gap: 8, flexWrap: "wrap" }}>
                      <div style={{ display: "inline-flex", gap: 8, alignItems: "center" }}>
                        <a href={href} target="_blank" rel="noopener noreferrer" className="btn sm primary">
                          打开原地址 <ExternalLink size={12} />
                        </a>
                        {onOpenClip && (
                          <button
                            type="button"
                            className="btn sm"
                            onClick={() => {
                              close();
                              onOpenClip(link.url);
                            }}
                          >
                            <ClipboardPaste size={12} /> 贴入剪藏
                          </button>
                        )}
                      </div>
                      <button
                        type="button"
                        className="btn sm"
                        disabled={delExtMut.isPending}
                        onClick={() => delExtMut.mutate(link.url)}
                      >
                        <Trash2 size={13} /> 移除
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </dialog>
  );
}
