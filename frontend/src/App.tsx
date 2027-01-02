import { Suspense, lazy, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, LayoutGrid, Link2, ListChecks, Newspaper, Radar, Rss, Search, SlidersHorizontal, Sparkles } from "lucide-react";
import { api } from "./api";
import type { BoardMode } from "./components/BoardHeader";
import { BrandMark } from "./components/BrandMark";
import { DesktopAbout } from "./components/DesktopAbout";
import { MobileLockScreen } from "./components/MobileAccessPanel";
import { OpportunityBoard } from "./components/OpportunityBoard";
import { ReadingDesk } from "./components/ReadingDesk";
import { Welcome } from "./components/Taste";
import type { BriefingArticle } from "./types";

const Applications = lazy(() => import("./components/Applications").then((m) => ({ default: m.Applications })));
const AssistantDrawer = lazy(() => import("./components/AssistantDrawer").then((m) => ({ default: m.AssistantDrawer })));
const BeginnerTipsModal = lazy(() => import("./components/BeginnerTipsModal").then((m) => ({ default: m.BeginnerTipsModal })));
const CommandPalette = lazy(() => import("./components/CommandPalette").then((m) => ({ default: m.CommandPalette })));
const DailyReportDrawer = lazy(() => import("./components/DailyReportDrawer").then((m) => ({ default: m.DailyReportDrawer })));
const OnboardingWizard = lazy(() => import("./components/OnboardingWizard").then((m) => ({ default: m.OnboardingWizard })));
const OpportunityFireflies = lazy(() => import("./components/OpportunityFireflies").then((m) => ({ default: m.OpportunityFireflies })));
const QuickClipModal = lazy(() => import("./components/QuickClipModal").then((m) => ({ default: m.QuickClipModal })));
const QuickLinks = lazy(() => import("./components/QuickLinks").then((m) => ({ default: m.QuickLinks })));
const SettingsModal = lazy(() => import("./components/SettingsModal").then((m) => ({ default: m.SettingsModal })));
const SourceManager = lazy(() => import("./components/SourceManager").then((m) => ({ default: m.SourceManager })));

type TabKey = "applications" | "board" | "fireflies" | "sources";

const TABS: Array<{ key: TabKey; label: string; icon: typeof Radar }> = [
  { key: "board", label: "机会看板", icon: LayoutGrid },
  { key: "applications", label: "我的申请", icon: ListChecks },
  { key: "fireflies", label: "星图", icon: Radar },
  { key: "sources", label: "来源", icon: Rss },
];

export function App() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<TabKey>(() => {
    const t = new URLSearchParams(window.location.search).get("tab");
    return t === "applications" || t === "fireflies" || t === "sources" || t === "board" ? t : "board";
  });
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    const qt = new URLSearchParams(window.location.search).get("theme");
    if (qt === "dark" || qt === "light") return qt;
    return window.localStorage.getItem("opp-radar-theme") === "dark" ? "dark" : "light";
  });
  const [sourceSlug, setSourceSlug] = useState("");
  const [sourceFocus, setSourceFocus] = useState<"research" | "employment" | null>(null);
  const [reading, setReading] = useState(() => {
    const view = new URLSearchParams(location.search).get("view");
    if (tab === "applications") return false;
    if (view) return !["classic","full"].includes(view);
    if (["jobs", "employment", "research"].includes(new URLSearchParams(location.search).get("mode") || "")) return false;
    return localStorage.getItem("or-view") === "simple";
  });
  useEffect(() => {
    const url = new URL(location.href);
    if (tab === "board") url.searchParams.delete("tab");
    else url.searchParams.set("tab", tab);
    history.replaceState({}, "", url);
  }, [tab]);
  const [links, setLinks] = useState(false);
  const switchView = (simple: boolean) => {
    setReading(simple);
    localStorage.setItem("or-view", simple ? "simple" : "full");
    const url = new URL(location.href);
    if (simple) url.searchParams.set("view", "reading");
    else url.searchParams.delete("view");
    url.searchParams.delete("tab");
    history.replaceState({}, "", url);
    setTab("board");
    window.scrollTo(0,0);
  };
  const openJobs = (id?: number) => {
    if (id !== undefined) setExternalSelectedId(id);
    const url = new URL(location.href);
    localStorage.setItem("or-board-mode","employment");
    url.searchParams.set("mode", "jobs");
    history.replaceState({}, "", url);
    switchView(false);
  };
  const [toast, setToast] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState<"home" | "llm" | "voice" | "notify" | "mobile" | "integrations" | "health" | "profile">("llm");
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
  const [welcome,setWelcome]=useState(false);
  const [startMode,setStartMode]=useState<BoardMode>(()=>new URLSearchParams(location.search).get("mode")==="jobs"?"employment":"research");
  const [generation,setGeneration]=useState(0);
  function dismissWelcome(){
    const url=new URL(location.href);
    url.searchParams.delete("welcome");
    history.replaceState({},"",url);
    localStorage.setItem("or-welcomed","1");
    setWelcome(false);
  }
  useEffect(()=>{
    const onImport=()=>{dismissWelcome();setWizardOpen(false);setGeneration(n=>n+1)};
    window.addEventListener("or-imported",onImport);
    return ()=>window.removeEventListener("or-imported",onImport);
  },[]);
  function finishWelcome(mode:BoardMode){
    dismissWelcome();
    setStartMode(mode);
    const url=new URL(location.href);
    url.searchParams.set("mode",mode==="employment"?"jobs":"research");
    history.replaceState({},"",url);
    localStorage.setItem("or-board-mode",mode);
    setGeneration(n=>n+1);
    switchView(false);
    if(!sourcesQ.data?.length) setWizardOpen(true);
  }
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
      if (document.querySelector("dialog[open]")) return;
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
    if (new URLSearchParams(location.search).has("welcome") ||
        (!sourcesQ.data.length && !localStorage.getItem("or-welcomed") && !briefingQ.data?.profile?.wizard_completed)) {
      setWelcome(true);
    }
  }, [wizardAutoChecked, briefingQ.isSuccess, sourcesQ.isSuccess, sourcesQ.data, briefingQ.data]);

  const openSettings = (initialTab: "home" | "llm" | "voice" | "notify" | "mobile" | "integrations" | "health" | "profile" = "llm") => {
    setSettingsTab(initialTab);
    setSettingsOpen(true);
  };

  const openAssistant = (opp: BriefingArticle | null = null, initialQuestion?: string) => {
    setFocusedOpp(opp);
    if (initialQuestion) setAssistantInitQ(initialQuestion);
    setAssistantOpen(true);
  };

  const jumpToDiscoverGoal = (goal: string) => {
    setSourceFocus(null);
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
      {!mSess?.is_remote && <DesktopAbout/>}
      <Suspense fallback={null}>
        {links && <QuickLinks close={()=>setLinks(false)} onToast={setToast} onOpenClip={(u)=>openClip(u || "")}/>}
      </Suspense>
      <div hidden={!isReadonlyVisitor && (!reading || tab !== "board")}>
        <ReadingDesk onSearch={()=>setCmdkOpen(true)} voice={briefingQ.data?.voice} hasApiKey={hasKey} items={items} loading={briefingQ.isLoading} error={briefingQ.isError}
          onJobs={openJobs} onClassic={() => switchView(false)} onSettings={() => openSettings("home")} onMobile={() => openSettings("mobile")} remoteBadge={remoteBadge}
          onLinks={()=>setLinks(true)} onAsk={openAssistant} externalId={reading ? externalSelectedId : null}
          clearExternal={()=>setExternalSelectedId(null)}
          externalSearch={reading ? externalBoardSearch : null}
          clearExternalSearch={()=>setExternalBoardSearch(null)}
          onDiscoverGoal={jumpToDiscoverGoal}
          onSources={() => { setSourceFocus(null); setTab("sources"); }} onToast={setToast} onSetup={() => setWizardOpen(true)} />
      </div>
      {!isReadonlyVisitor && (!reading || tab !== "board") && <>
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <BrandMark size={24} />
            <span>{radarName}</span><small className="beta-mark">Beta</small>
          </div>

          <nav className="nav-pills" aria-label="主导航">
            {TABS.map(({ key, label, icon: Icon }) => (
              <button
                key={key}
                type="button"
                aria-current={tab === key ? "page" : undefined} className={`nav-pill${tab === key ? " active" : ""}`}
                onClick={() => { if (key !== "board" && key !== tab) setSourceFocus(null); setTab(key); window.scrollTo(0, 0); }}
              >
                <Icon size={15} />
                {label}
              </button>
            ))}
          </nav>

          <div className="topbar-actions">
            <button className="icon-btn search-launch" onClick={()=>setCmdkOpen(true)} title="全局搜索 (Ctrl K / ⌘ K)" aria-label="全局搜索"><Search size={16}/>搜索</button>
            <button className="icon-btn" onClick={()=>setDailyOpen(true)}><Newspaper size={15}/>简报</button>
            <button className="btn sm" onClick={() => switchView(true)}><BookOpen size={15}/>{reading ? "返回简约版" : "简约版"}</button>
            <button className="icon-btn" onClick={()=>setLinks(true)}><Link2 size={15}/>快捷链接</button>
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
              onClick={() => openSettings("home")}
              title="偏好、模型与通知"
            >
              {healthStatus !== "healthy" && <span className="status-dot off" title="请检查数据与备份"/>}
              <SlidersHorizontal size={14} />
              设置
            </button>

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

        {!reading && (
          <div hidden={tab !== "board"}>
            <OpportunityBoard key={generation}
              onSources={(mode, slug) => {
                setSourceSlug(slug || "");
                setSourceFocus(mode);
                setTab("sources");
                window.scrollTo(0, 0);
              }}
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
          </div>
        )}
        {tab === "applications" && <Suspense fallback={<div className="editorial-sheet muted" style={{ textAlign: "center" }}>正在加载申请记录…</div>}><Applications onBrowse={() => {setTab("board");window.scrollTo(0,0)}} onToast={setToast} /></Suspense>}
        {tab === "fireflies" && <Suspense fallback={<div className="editorial-sheet muted" style={{ textAlign: "center" }}>正在加载星图…</div>}><OpportunityFireflies /></Suspense>}
        {tab === "sources" && (
          <Suspense fallback={<div className="editorial-sheet muted" style={{ textAlign: "center" }}>正在加载来源管理…</div>}>
            <SourceManager
              focus={sourceFocus}
              initialSlug={sourceFocus ? sourceSlug : ""}
              onReturn={() => { setSourceFocus(null); setTab("board"); window.scrollTo(0, 0); }}
              initialDiscoverGoal={discoverGoalRequest}
              onClearInitialGoal={() => setDiscoverGoalRequest(null)}
              onOpenClip={openClip}
              onToast={setToast}
            />
          </Suspense>
        )}
      </main>
      </>}

      <Suspense fallback={null}>
      {assistantOpen && <AssistantDrawer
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
      />}

      {dailyOpen && <DailyReportDrawer
        open={dailyOpen}
        onSelectOpportunity={(id) => {
          setTab("board");
          setExternalSelectedId(id);
        }}
        onClose={() => setDailyOpen(false)}
        onToast={setToast}
      />}

      {cmdkOpen && <CommandPalette voice={briefingQ.data?.voice} onToast={setToast}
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
        onWelcome={()=>{setStartMode(new URLSearchParams(location.search).get("mode")==="jobs"?"employment":"research");setWelcome(true)}}
        onOpenWizard={() => setWizardOpen(true)}
        onOpenTips={() => setTipsOpen(true)}
        onOpenSettings={openSettings}
        onToggleTheme={() => setTheme(theme === "light" ? "dark" : "light")}
      />}

      {settingsOpen && <SettingsModal
        open={settingsOpen}
        initialTab={settingsTab}
        theme={theme} onTheme={()=>setTheme(theme==="light"?"dark":"light")}
        onWizard={()=>{setSettingsOpen(false);setWizardOpen(true)}}
        onClose={() => setSettingsOpen(false)}
        onToast={setToast}
      />}

      {welcome && !isReadonlyVisitor && <Welcome mode={startMode} welcome empty={!sourcesQ.data?.length} close={dismissWelcome} finish={finishWelcome}/>}
      {wizardOpen && <OnboardingWizard key={startMode} employment={startMode==="employment"}
        open={wizardOpen}
        onClose={() => setWizardOpen(false)}
        onToast={setToast}
      />}

      {tipsOpen && <BeginnerTipsModal
        open={tipsOpen}
        onClose={() => setTipsOpen(false)}
        onAction={(target) => {
          if (target === "sources") setTab("sources");
          else openSettings(target);
        }}
      />}

      {clipOpen && <QuickClipModal
        open={clipOpen}
        initialUrl={clipUrl}
        initialText={clipText}
        categories={briefingQ.data?.categories}
        onClose={() => setClipOpen(false)}
        onToast={setToast}
      />}
      </Suspense>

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

      {toast && createPortal(
        <div className="toast" role="status">
          {toast}
        </div>,document.querySelector("dialog.or-sheet[open]") || document.body
      )}
    </div>
  );
}
