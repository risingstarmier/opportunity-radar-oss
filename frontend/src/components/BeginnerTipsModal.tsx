import { useEffect } from "react";
import { BookOpen, ShieldCheck, X } from "lucide-react";

const BEGINNER_TIPS = [
  {
    "id": 1,
    "tag": "开始",
    "pitfall": "没有模型密钥也能用吗？",
    "solution": "可以。选择方向和地区后，跳过模型设置即可。"
  },
  {
    "id": 2,
    "tag": "来源",
    "pitfall": "怎样关注一个网站？",
    "solution": "在「来源」粘贴列表页的地址，确认预览内容后添加。"
  },
  {
    "id": 3,
    "tag": "更新",
    "pitfall": "网站要求登录怎么办？",
    "solution": "将网址保存到快捷链接，登录后手动查看。"
  },
  {
    "id": 4,
    "tag": "申请",
    "pitfall": "如何跟进一份申请？",
    "solution": "点击书签收藏项目，在详情中标记进度并填写备注。"
  },
  {
    "id": 5,
    "tag": "日期",
    "pitfall": "为什么有些项目没有提醒？",
    "solution": "已过期或日期不明的项目不写入日历。请核对发布网站。"
  },
  {
    "id": 6,
    "tag": "手机",
    "pitfall": "如何在手机上浏览机会？",
    "solution": "点右上角「手机」，可同 Wi-Fi 扫码、配 Tailscale 异地访问，或导出单文件离线网页。"
  },
  {
    "id": 8,
    "tag": "隐私",
    "pitfall": "怎样分享配置？",
    "solution": "导出前检查网址、关键词和自定义参数。请勿分享数据库和备份。"
  },
  {
    "id": 7,
    "tag": "恢复",
    "pitfall": "误删记录怎么办？",
    "solution": "在「数据与备份」中选择删除前的备份。恢复会覆盖当前记录。"
  }
];

interface ModalProps {
  open: boolean;
  onClose: () => void;
  onAction?: (target: "sources" | "llm" | "notify" | "health" | "integrations") => void;
}

export function BeginnerTipsModal({ open, onClose, onAction }: ModalProps) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="modal-backdrop" onClick={onClose} role="dialog" aria-modal="true">
      <div className="tips-modal modal-pop" onClick={(e) => e.stopPropagation()}>
        <div className="row-between" style={{ marginBottom: 12 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <BookOpen size={18} color="var(--accent)" />
            <div>
              <h2 style={{ margin: 0, fontSize: 18 }}>常见问题</h2>
            </div>
          </div>
          <button type="button" className="btn sm" onClick={onClose}>
            <X size={14} /> 关闭
          </button>
        </div>

        <div className="tips-grid">
          {BEGINNER_TIPS.map((t) => (
            <div key={t.id} className="tip-card">
              <div className="row-between" style={{ gap: 6, marginBottom: 4 }}>
                <span className="chip accent">{t.tag}</span>

              </div>
              <div className="tip-card-pitfall">{t.pitfall}</div>
              <p className="tip-card-solution">{t.solution}</p>
            </div>
          ))}
        </div>

        <div className="tips-pro-footer">
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn sm"
              onClick={() => {
                onClose();
                onAction?.("sources");
              }}
            >
              选择来源
            </button>
            <button
              type="button"
              className="btn sm"
              onClick={() => {
                onClose();
                onAction?.("notify");
              }}
            >
              设置通知
            </button>
            <button
              type="button"
              className="btn sm"
              onClick={() => {
                onClose();
                onAction?.("health");
              }}
            >
              <ShieldCheck size={12} /> 数据与备份
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
