import { Dictation } from "./Dictation";
import type { VoiceSettingsPublic } from "../types";
import { useEffect, useMemo, useRef, useState } from "react";
import { smartFilterAndRankArticles } from "../lib/smartSearch";
import {
  ArrowRight,
  Bell,
  BookOpen,
  Compass,
  LayoutGrid,
  Moon,
  Newspaper,
  Plug,
  Radar,
  Rss,
  Search,
  ShieldCheck,
  Sparkles,
  Sun,
} from "lucide-react";
import type { BriefingArticle } from "../types";

interface CommandAction {
  id: string;
  label: string;
  hint: string;
  icon: typeof Sparkles;
  run: () => void;
}

interface Props {
  open: boolean;
  theme: "light" | "dark";
  voice?:VoiceSettingsPublic;
  onToast:(s:string)=>void;
  items: BriefingArticle[];
  onClose: () => void;
  onSelectOpportunity: (id: number) => void;
  onNavigateTab: (tab: "applications" | "board" | "fireflies" | "sources") => void;
  onOpenAssistant: (initialQuestion?: string) => void;
  onOpenDailyReport: () => void;
  onWelcome: () => void;
  onOpenWizard: () => void;
  onOpenTips?: () => void;
  onOpenSettings: (tab: "llm" | "voice" | "notify" | "mobile" | "integrations" | "health" | "profile") => void;
  onToggleTheme: () => void;
}

export function CommandPalette({
  open,
  voice,onToast,
  theme,
  items,
  onClose,
  onSelectOpportunity,
  onNavigateTab,
  onOpenAssistant,
  onOpenDailyReport,
  onWelcome, onOpenWizard,
  onOpenTips,
  onOpenSettings,
  onToggleTheme,
}: Props) {
  const [query, setQuery] = useState("");
  const [activeIdx, setActiveIdx] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    setActiveIdx(0);
    window.setTimeout(() => inputRef.current?.focus(), 20);
  }, [open]);

  const actions: CommandAction[] = useMemo(
    () => [
      { id:"applications", label:"我的申请",hint:"收藏与投递",icon:LayoutGrid,run:()=>onNavigateTab("applications") },
      { id: "daily", label: "打开今日简报", hint: "来源与更新", icon: Newspaper, run: onOpenDailyReport },
      { id: "assistant", label: "打开助理", hint: "问答与朗读", icon: Sparkles, run: onOpenAssistant },
      { id: "mobile", label: "手机访问与扫码", hint: "局域网 / 5G 隧道 / 离线快照", icon: Plug, run: () => onOpenSettings("mobile") },
      { id: "integrations", label: "连接其他应用", hint: "MCP / RSS / API", icon: Plug, run: () => onOpenSettings("integrations") },
      { id: "notify", label: "设置通知", hint: "渠道与时间", icon: Bell, run: () => onOpenSettings("notify") },
      { id: "health", label: "数据与备份", hint: "检查与恢复", icon: ShieldCheck, run: () => onOpenSettings("health") },
      { id: "fireflies", label: "查看星图", hint: "时间与地区", icon: Radar, run: () => onNavigateTab("fireflies") },
      { id: "sources", label: "管理来源", hint: "网站与订阅", icon: Rss, run: () => onNavigateTab("sources") },
      { id: "tips", label: "常见问题", hint: "使用帮助", icon: BookOpen, run: () => onOpenTips?.() },
      { id: "board", label: "返回机会看板", hint: "浏览与筛选", icon: LayoutGrid, run: () => onNavigateTab("board") },
      { id: "welcome", label: "新手引导", hint:"配置科研与就业推荐", icon:Compass, run:onWelcome },
      { id: "wizard", label: "调整关注方向", hint: "地区与主题", icon: Compass, run: onOpenWizard },
      { id: "theme", label: theme === "light" ? "切换到深色模式" : "切换到浅色模式", hint: "外观", icon: theme === "light" ? Moon : Sun, run: onToggleTheme },
    ],
    [onOpenDailyReport, onOpenAssistant, onOpenSettings, onNavigateTab, onWelcome, onOpenWizard, onOpenTips, onToggleTheme, theme],
  );

  const filteredActions = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return actions.slice(0, 7);
    return actions.filter((a) => `${a.label} ${a.hint}`.toLowerCase().includes(q));
  }, [actions, query]);

  const filteredOpps = useMemo(() => {
    const q = query.trim();
    if (!q) return items.slice(0, 5);
    return smartFilterAndRankArticles(items, q).items.slice(0, 8);
  }, [items, query]);

  const askAssistantAction: CommandAction | null = useMemo(() => {
    const q = query.trim();
    if (q.length < 2) return null;
    return {
      id: "ask-ai-direct",
      label: `问 AI 助理：「${q.slice(0, 28)}」`,
      hint: "在助理中深入检索与对比",
      icon: Sparkles,
      run: () => onOpenAssistant(q),
    };
  }, [query, onOpenAssistant]);

  const effectiveActions = useMemo(() => {
    return askAssistantAction ? [...filteredActions, askAssistantAction] : filteredActions;
  }, [askAssistantAction, filteredActions]);

  const flatList = useMemo(() => {
    return [
      ...filteredOpps.map((o) => ({ kind: "opp" as const, key: `opp-${o.id}`, opp: o })),
      ...effectiveActions.map((a) => ({ kind: "action" as const, key: `act-${a.id}`, action: a })),
    ];
  }, [effectiveActions, filteredOpps]);

  useEffect(() => {
    setActiveIdx(0);
  }, [query]);
  useEffect(()=>{if(open)document.querySelector(".cmdk-row.active")?.scrollIntoView({block:"nearest"})},[open,activeIdx,query]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.isComposing) return;
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        setActiveIdx((i) => (flatList.length ? (i + 1) % flatList.length : 0));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setActiveIdx((i) => (flatList.length ? (i - 1 + flatList.length) % flatList.length : 0));
      } else if (e.key === "Enter" && flatList[activeIdx]) {
        e.preventDefault();
        const picked = flatList[activeIdx];
        onClose();
        if (picked.kind === "action") picked.action.run();
        else onSelectOpportunity(picked.opp.id);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, flatList, activeIdx, onClose, onSelectOpportunity]);

  if (!open) return null;

  return (
    <div className="modal-backdrop cmdk-backdrop" onClick={onClose} role="dialog" aria-modal="true">
      <div className="cmdk-dialog modal-pop" onClick={(e) => e.stopPropagation()}>
        <div className="cmdk-input-row">
          <Search size={16} color="var(--muted)" />
          <input
            ref={inputRef}
            className="cmdk-input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜索科研、就业或功能"
          />
          <Dictation voice={voice} mode="search" onText={setQuery} onToast={onToast} label="语音搜索"/>
          <kbd className="cmdk-kbd">ESC</kbd>
        </div>

        <div className="cmdk-body">
          {filteredOpps.length > 0 && (
            <div className="cmdk-section">
              <div className="cmdk-sec-label">直达机会（{filteredOpps.length}）</div>
              {filteredOpps.map((o, idx) => {
                const flatPos = idx;
                return (
                  <button
                    key={o.id}
                    type="button"
                    className={`cmdk-row ${activeIdx === flatPos ? "active" : ""}`}
                    onMouseEnter={() => setActiveIdx(flatPos)}
                    onClick={() => {
                      onClose();
                      onSelectOpportunity(o.id);
                    }}
                  >
                    <ArrowRight size={13} className="cmdk-icon" />
                    <span className="cmdk-label">{o.zh_title || o.title}</span>
                    <span className="cmdk-hint">
                      {o.subfield_label ? `${o.subfield_label} · ` : ""}
                      {o.opportunity?.location} · {o.match_score == null ? "未评分" : o.match_score + " 分"}
                    </span>
                  </button>
                );
              })}
            </div>
          )}

          {effectiveActions.length > 0 && (
            <div className="cmdk-section">
              <div className="cmdk-sec-label">快捷指令</div>
              {effectiveActions.map((a, idx) => {
                const Icon = a.icon;
                return (
                  <button
                    key={a.id}
                    type="button"
                    className={`cmdk-row ${activeIdx === filteredOpps.length + idx ? "active" : ""}`}
                    onMouseEnter={() => setActiveIdx(filteredOpps.length + idx)}
                    onClick={() => {
                      onClose();
                      a.run();
                    }}
                  >
                    <Icon size={14} className="cmdk-icon" />
                    <span className="cmdk-label">{a.label}</span>
                    <span className="cmdk-hint">{a.hint}</span>
                  </button>
                );
              })}
            </div>
          )}

          {flatList.length === 0 && (
            <div className="muted" style={{ padding: "24px 12px", textAlign: "center", fontSize: 13 }}>
              未找到匹配「{query}」的指令或机会
            </div>
          )}
        </div>

        <div className="cmdk-footer">
          <span>↑↓ 选择</span>
          <span>↵ 确认</span>
          <span>⌘ K / Ctrl K</span>
        </div>
      </div>
    </div>
  );
}
