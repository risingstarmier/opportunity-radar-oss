import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Command, Compass, LayoutGrid, Lock, Moon, Newspaper, Radar, Rss, ShieldAlert, ShieldCheck, SlidersHorizontal, Smartphone, Sparkles, Sun } from "lucide-react";
import { api } from "./api";
import { QuickLinks } from "./components/QuickLinks";
import { ReadingDesk } from "./components/ReadingDesk";
import { AssistantDrawer } from "./components/AssistantDrawer";
import { BeginnerTipsModal } from "./components/BeginnerTipsModal";
import { BrandMark } from "./components/BrandMark";
import { CommandPalette } from "./components/CommandPalette";
import { DailyReportDrawer } from "./components/DailyReportDrawer";
import { OnboardingWizard } from "./components/OnboardingWizard";
import { OpportunityBoard } from "./components/OpportunityBoard";
import { OpportunityFireflies } from "./components/OpportunityFireflies";
import { QuickClipModal } from "./components/QuickClipModal";
import { MobileLockScreen } from "./components/MobileAccessPanel";
import { SettingsModal } from "./components/SettingsModal";
import { SourceManager } from "./components/SourceManager";
import type { BriefingArticle } from "./types";

type TabKey = "board" | "fireflies" | "sources";

const TABS: Array<{ key: TabKey; label: string; icon: typeof Radar }> = [
  { key: "board", label: "机会看板", icon: LayoutGrid },
  { key: "fireflies", label: "星图", icon: Radar },
  { key: "sources", label: "来源", icon: Rss },
];

export function App() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<TabKey>(() => {
    const t = new URLSearchParams(window.location.search).get("tab");
    return t === "fireflies" || t === "sources" || t === "board" ? t : "board";
  });
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    const qt = new URLSearchParams(window.location.search).get("theme");
    if (qt === "dark" || qt === "light") return qt;
    return window.localStorage.getItem("opp-radar-theme") === "dark" ? "dark" : "light";
  });
  const [reading, setReading] = useState(() => {
    const view = new URLSearchParams(location.search).get("view");
    return view ? !["classic","full"].includes(view) : localStorage.getItem("or-view") !== "full";
  });
  const [links, setLinks] = useState(false);
  const switchView = (simple: boolean) => {
    setReading(simple);
    localStorage.setItem("or-view", simple ? "simple" : "full");
    const url = new URL(location.href);
    url.searchParams.delete("view");
    url.searchParams.delete("tab");
    history.replaceState({}, "", url);
    setTab("board");
    window.scrollTo(0,0);
  };
  const [toast, setToast] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState<"llm" | "voice" | "notify" | "mobile" | "integrations" | "health" | "profile">("llm");
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [dailyOpen, setDailyOpen] = useState(false);
  const [cmdkOpen, setCmdkOpen] = useState(false);
  const [tipsOpen, setTipsOpen] = useState(false);
  const [focusedOpp, setFocusedOpp] = useState<BriefingArticle | null>(null);
  const [assistantInitQ, setAssistantInitQ] = useState<string | null>(null);
  const [externalSelectedId, setExternalSelectedId] = useState<number | null>(null);
  const [externalBoardSearch, setExternalBoardSearch] = useState<string | null>(null);
  const [discoverGoalRequest, setDiscoverGoalRequest] = useState<string | null>(null);
  const [wizardOpen, setWizardOpen] = useState(false);
  const [wizardAutoChecked, setWizardAutoChecked] = useState(false);
  const [clipOpen, setClipOpen] = useState(false);
  const [clipUrl, setClipUrl] = useState("");
  const [clipText, setClipText] = useState("");

  // Handle 1-click Browser Bookmarklet & deep-link modal query params (?clip_url=..., ?modal=...)
  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);
    const u = sp.get("clip_url") || "";
    const t = sp.get("clip_title") || "";
    const txt = sp.get("clip_text") || "";
    const modal = sp.get("modal") || "";
    if (u || txt) {
      setClipUrl(u);
      setClipText([t, txt].filter(Boolean).join("\n\n"));
      setClipOpen(true);
      window.history.replaceState({}, document.title, window.location.pathname);
    } else if (modal) {
      if (modal === "tips") setTipsOpen(true);
      else if (modal === "daily") setDailyOpen(true);
      else if (modal === "cmdk") setCmdkOpen(true);
      else if (modal === "assistant") setAssistantOpen(true);
      else if (modal === "wizard") setWizardOpen(true);
      else if (["llm", "voice", "notify", "mobile", "integrations", "health", "profile"].includes(modal)) {
        setSettingsTab(modal as "llm" | "voice" | "notify" | "mobile" | "integrations" | "health" | "profile");
        setSettingsOpen(true);
      }
    }
  }, []);

  useEffect(() => {
    const onGlobalKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdkOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onGlobalKey);
    return () => window.removeEventListener("keydown", onGlobalKey);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    window.localStorage.setItem("opp-radar-theme", theme);
  }, [theme]);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 3200);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const [unlockModalOpen, setUnlockModalOpen] = useState(false);
  const [unlockPin, setUnlockPin] = useState("");
  const mobileSessionQ = useQuery({
    queryKey: ["mobile-session"],
    queryFn: api.mobileSession,
    staleTime: 30_000,
  });
  const mSess = mobileSessionQ.data;
  const isLockedRemote = Boolean(
    mSess?.is_remote &&
      (mSess.remote_mode === "local_only" || (mSess.remote_mode === "pin_required" && !mSess.authenticated)),
  );
  const isReadonlyVisitor = Boolean(
    mSess?.is_remote && mSess.remote_mode === "readonly" && !mSess.authenticated,
  );

  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);
    const pairTicket = sp.get("pair") || "";
    if (!pairTicket) return;
    const cleanUrl = new URL(window.location.href);
    cleanUrl.searchParams.delete("pair");
    window.history.replaceState({}, document.title, cleanUrl.toString());
    api
      .mobileUnlock({ ticket: pairTicket })
      .then(() => {
        setToast("手机已扫码配对解锁");
        void qc.invalidateQueries({ queryKey: ["mobile-session"] });
        void qc.invalidateQueries({ queryKey: ["briefing"] });
      })
      .catch((e: Error) => setToast(e.message || "配对码已过期"));
  }, [qc]);

  const briefingQ = useQuery({
    queryKey: ["briefing", mSess?.authenticated],
    queryFn: api.briefing,
    enabled: !mobileSessionQ.isLoading && !isLockedRemote,
  });

  useEffect(() => {
    if (mSess?.is_remote !== false) return;
    api.checkAutoSync()
      .then((res) => {
        if (res.ran) {
          void qc.invalidateQueries({ queryKey: ["briefing"] });
          void qc.invalidateQueries({ queryKey: ["sources"] });
          if(res.inserted || res.enriched) setToast(`新增 ${res.inserted ?? 0} 条` + (res.enriched ? `，生成摘要 ${res.enriched} 条` : ""));
        }
      })
      .catch(() => {
        /* ignore */
      });
  }, [qc, mSess?.is_remote]);
  const sourcesQ = useQuery({ queryKey: ["sources"], queryFn: api.sources, enabled: Boolean(mSess) && !isLockedRemote && !isReadonlyVisitor });
  const healthQ = useQuery({ queryKey: ["system-health"], queryFn: api.systemHealth, staleTime: 30_000, enabled: mSess?.is_remote === false });
  const items = briefingQ.data?.opportunities ?? [];
  const radarName = briefingQ.data?.profile?.radar_name || briefingQ.data?.domain_name || "机会雷达";
  const hasKey = Boolean(briefingQ.data?.llm?.has_api_key);
  const healthStatus = healthQ.data?.status || "healthy";

  // Auto-launch 30s wizard ONLY on a truly fresh empty install
  useEffect(() => {
    if (wizardAutoChecked) return;
    if (!briefingQ.isSuccess || !sourcesQ.isSuccess) return;
    setWizardAutoChecked(true);
    if (sourcesQ.data.length === 0) {
      setWizardOpen(true);
    }
  }, [wizardAutoChecked, briefingQ.isSuccess, sourcesQ.isSuccess, sourcesQ.data, briefingQ.data]);

  const openSettings = (initialTab: "llm" | "voice" | "notify" | "mobile" | "integrations" | "health" | "profile" = "llm") => {
    setSettingsTab(initialTab);
    setSettingsOpen(true);
  };

  const openAssistant = (opp: BriefingArticle | null = null, initialQuestion?: string) => {
    setFocusedOpp(opp);
    if (initialQuestion) setAssistantInitQ(initialQuestion);
    setAssistantOpen(true);
  };

  const jumpToDiscoverGoal = (goal: string) => {
    setDiscoverGoalRequest(goal);
    setTab("sources");
  };

  const openClip = (initialUrl = "", initialText = "") => {
    setClipUrl(initialUrl);
    setClipText(initialText);
    setClipOpen(true);
  };

  if (isLockedRemote && mSess) {
    return (
      <MobileLockScreen
        radarName={mSess.radar_name || "机会雷达"}
        mode={mSess.remote_mode === "local_only" ? "local_only" : "pin_required"}
        onUnlocked={() => {
          setToast("已解锁手机访问");
          void qc.invalidateQueries({ queryKey: ["mobile-session"] });
          void qc.invalidateQueries({ queryKey: ["briefing"] });
        }}
      />
    );
  }

  const remoteBadge = isReadonlyVisitor
    ? { readonly: true, hasPin: Boolean(mSess?.has_pin), onUnlock: () => setUnlockModalOpen(true) }
    : null;

  return (
    <div className="app-shell">
      {links && <QuickLinks close={()=>setLinks(false)} onToast={setToast} onOpenClip={(u)=>openClip(u || "")}/>}
      <div hidden={!isReadonlyVisitor && (!reading || tab !== "board")}>
        <ReadingDesk voice={briefingQ.data?.voice} hasApiKey={hasKey} items={items} loading={briefingQ.isLoading} error={briefingQ.isError}
          onClassic={() => switchView(false)} onSettings={() => openSettings("profile")} onMobile={() => openSettings("mobile")} remoteBadge={remoteBadge}
          onLinks={()=>setLinks(true)} onAsk={openAssistant} externalId={reading ? externalSelectedId : null}
          clearExternal={()=>setExternalSelectedId(null)}
          externalSearch={reading ? externalBoardSearch : null}
          clearExternalSearch={()=>setExternalBoardSearch(null)}
          onDiscoverGoal={jumpToDiscoverGoal}
          onSources={() => setTab("sources")} onToast={setToast} onSetup={() => setWizardOpen(true)} />
      </div>
      {!isReadonlyVisitor && (!reading || tab !== "board") && <>
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <BrandMark size={24} />
            <span>{radarName}</span>
          </div>

          <nav className="nav-pills" aria-label="主导航">
            {TABS.map(({ key, label, icon: Icon }) => (
              <button
                key={key}
                type="button"
                className={`nav-pill${tab === key ? " active" : ""}`}
                onClick={() => setTab(key)}
              >
                <Icon size={15} />
                {label}
              </button>
            ))}
          </nav>

          <div className="topbar-actions">
            <button className="btn sm" onClick={() => switchView(true)}>{reading ? "返回简约版" : "简约版"}</button>
            <button className="icon-btn" onClick={()=>setLinks(true)}>快捷链接</button>
            <button
              type="button"
              className="btn sm primary"
              onClick={() => openAssistant(null)}
              title="提问或朗读"
            >
              <Sparkles size={13} /> AI 助理
            </button>
            <button
              type="button"
              className="icon-btn settings-trigger"
              onClick={() => openSettings("llm")}
              title="偏好、模型与通知"
            >
              <span className={`status-dot ${hasKey ? "on" : "off"}`} />
              <SlidersHorizontal size={14} />
              设置
            </button>
            <details className="tool-menu" onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))e.currentTarget.open=false;}}>
              <summary className="btn sm">更多</summary>
              <div onClick={e=>e.currentTarget.closest("details")?.removeAttribute("open")}>
            <button
              type="button"
              className="icon-btn cmdk-trigger"
              onClick={() => setCmdkOpen(true)}
              title="搜索当前看板与操作（Ctrl+K 或 ⌘K）"
            >
              <Command size={13} /> 搜索
            </button>
            <button
              type="button"
              className="icon-btn"
              onClick={() => setDailyOpen(true)}
              title="今日简报"
            >
              <Newspaper size={14} /> 简报
            </button>
            <button
              type="button"
              className="icon-btn"
              onClick={() => setWizardOpen(true)}
              title="更改地区和方向"
            >
              <Compass size={14} /> 选择方向
            </button>
            <button
              type="button"
              className={`icon-btn ${healthStatus !== "healthy" ? "health-alert-pill" : ""}`}
              onClick={() => openSettings("health")}
              title="检查来源、备份与恢复"
            >
              {healthStatus !== "healthy" ? <ShieldAlert size={14} /> : <ShieldCheck size={14} />}
              数据与备份
            </button>
            {!mSess?.is_remote ? (
              <button
                type="button"
                className="icon-btn"
                onClick={() => openSettings("mobile")}
                title="手机扫码与离线移动站"
              >
                <Smartphone size={14} /> 手机访问
              </button>
            ) : isReadonlyVisitor && mSess?.has_pin ? (
              <button
                type="button"
                className="icon-btn"
                onClick={() => setUnlockModalOpen(true)}
                title="输入口令解锁收藏与标记"
              >
                <Lock size={14} /> 解锁编辑
              </button>
            ) : null}
            <button
              type="button"
              className="icon-btn"
              onClick={() => setTheme(theme === "light" ? "dark" : "light")}
              title="切换明暗主题"
            >
              {theme === "light" ? <Moon size={14} /> : <Sun size={14} />}
              切换主题
            </button>
              </div>
            </details>
          </div>
        </div>
      </header>

      <main className="main">
        {briefingQ.isError && tab !== "sources" && (
          <div className="card hero-verdict">
            <div className="card-title">无法连接后端</div>
            <p className="muted">
              请确认已运行 <code>uv run opp-radar serve</code>（默认端口 8010）。
              {(briefingQ.error as Error)?.message ? `（${(briefingQ.error as Error).message}）` : ""}
            </p>
          </div>
        )}

        {tab === "board" && (
          <OpportunityBoard
            domainName={radarName}
            voice={briefingQ.data?.voice}
            items={items}
            loading={briefingQ.isLoading}
            categories={briefingQ.data?.categories}
            profile={briefingQ.data?.profile}
            advisor={briefingQ.data?.advisor}
            hasApiKey={hasKey}
            pendingEnrichment={briefingQ.data?.pending_enrichment ?? 0}
            externalSelectedId={externalSelectedId}
            onClearExternalSelected={() => setExternalSelectedId(null)}
            externalSearch={!reading ? externalBoardSearch : null}
            onClearExternalSearch={() => setExternalBoardSearch(null)}
            onDiscoverGoal={jumpToDiscoverGoal}
            onAskAssistant={(opp, initQ) => openAssistant(opp, initQ)}
            onOpenSettings={openSettings}
            onOpenClip={openClip}
            onToast={setToast}
          />
        )}
        {tab === "fireflies" && <OpportunityFireflies />}
        {tab === "sources" && (
          <SourceManager
            initialDiscoverGoal={discoverGoalRequest}
            onClearInitialGoal={() => setDiscoverGoalRequest(null)}
            onOpenClip={openClip}
            onToast={setToast}
          />
        )}
      </main>
      </>}

      <AssistantDrawer
        open={assistantOpen}
        initialQuestion={assistantInitQ}
        onClearInitialQuestion={() => setAssistantInitQ(null)}
        focusedOpportunity={focusedOpp}
        items={items}
        voice={briefingQ.data?.voice}
        memory={briefingQ.data?.memory}
        onClearFocus={() => setFocusedOpp(null)}
        onSelectOpportunity={(id) => {
          setTab("board");
          setExternalSelectedId(id);
        }}
        onApplyBoardSearch={(q) => {
          setTab("board");
          setExternalBoardSearch(q);
        }}
        onDiscoverGoal={jumpToDiscoverGoal}
        onOpenSettings={(t) => {
          setAssistantOpen(false);
          openSettings(t);
        }}
        onClose={() => setAssistantOpen(false)}
        onToast={setToast}
      />

      <DailyReportDrawer
        open={dailyOpen}
        onSelectOpportunity={(id) => {
          setTab("board");
          setExternalSelectedId(id);
        }}
        onClose={() => setDailyOpen(false)}
        onToast={setToast}
      />

      <CommandPalette voice={briefingQ.data?.voice} onToast={setToast}
        open={cmdkOpen}
        theme={theme}
        items={items}
        onClose={() => setCmdkOpen(false)}
        onSelectOpportunity={(id) => {
          setTab("board");
          setExternalSelectedId(id);
        }}
        onNavigateTab={setTab}
        onOpenAssistant={(initQ) => openAssistant(null, initQ)}
        onOpenDailyReport={() => setDailyOpen(true)}
        onOpenWizard={() => setWizardOpen(true)}
        onOpenTips={() => setTipsOpen(true)}
        onOpenSettings={openSettings}
        onToggleTheme={() => setTheme(theme === "light" ? "dark" : "light")}
      />

      <SettingsModal
        open={settingsOpen}
        initialTab={settingsTab}
        onClose={() => setSettingsOpen(false)}
        onToast={setToast}
      />

      <OnboardingWizard
        open={wizardOpen}
        onClose={() => setWizardOpen(false)}
        onToast={setToast}
      />

      <BeginnerTipsModal
        open={tipsOpen}
        onClose={() => setTipsOpen(false)}
        onAction={(target) => {
          if (target === "sources") setTab("sources");
          else openSettings(target);
        }}
      />

      <QuickClipModal
        open={clipOpen}
        initialUrl={clipUrl}
        initialText={clipText}
        categories={briefingQ.data?.categories}
        onClose={() => setClipOpen(false)}
        onToast={setToast}
      />

      {unlockModalOpen && (
        <div className="modal-backdrop" onClick={() => setUnlockModalOpen(false)} role="dialog" aria-modal="true">
          <div className="mobile-lock-card modal-pop" onClick={(e) => e.stopPropagation()}>
            <h3 style={{ margin: "0 0 6px" }}>解锁手机收藏与跟进</h3>
            <p className="muted" style={{ fontSize: 13, margin: "0 0 12px" }}>
              输入电脑端设置的访问口令，30 天内免重复输入。
            </p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!unlockPin.trim()) return;
                api
                  .mobileUnlock({ pin: unlockPin.trim() })
                  .then(() => {
                    setUnlockPin("");
                    setUnlockModalOpen(false);
                    setToast("已解锁收藏与进度编辑");
                    void qc.invalidateQueries({ queryKey: ["mobile-session"] });
                    void qc.invalidateQueries({ queryKey: ["briefing"] });
                  })
                  .catch((err: Error) => setToast(err.message));
              }}
              style={{ display: "grid", gap: 10 }}
            >
              <input
                className="input"
                type="password"
                autoFocus
                placeholder="输入访问口令"
                value={unlockPin}
                onChange={(e) => setUnlockPin(e.target.value)}
              />
              <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
                <button type="button" className="btn sm" onClick={() => setUnlockModalOpen(false)}>
                  保持只读
                </button>
                <button type="submit" className="btn sm primary" disabled={!unlockPin.trim()}>
                  确认解锁
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </div>
  );
}
