import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronRight, ChevronLeft, Moon, Sun, Bell, Globe, KeyRound, Plug, ShieldCheck, Smartphone, Volume2, X } from "lucide-react";
import { api } from "../api";
import type { RadarProfile } from "../types";
import { AIProviderSetup } from "./AIProviderSetup";
import { IntegrationsPanel } from "./IntegrationsPanel";
import { MobileAccessPanel } from "./MobileAccessPanel";
import { NotifySetup } from "./NotifySetup";
import { SystemHealthPanel } from "./SystemHealthPanel";
import { VoiceSetup } from "./VoiceSetup";

interface Props {
  theme: string;
  onTheme: ()=>void;
  onWizard: ()=>void;
  open: boolean;
  initialTab?: "home" | "llm" | "voice" | "notify" | "mobile" | "integrations" | "health" | "profile";
  onClose: () => void;
  onToast: (msg: string) => void;
}

const REGION_OPTIONS: Array<{
  value: RadarProfile["region_mode"];
  label: string;
  desc: string;
}> = [
  { value: "global", label: "全球（含国内）", desc: "国内与海外机会全部保留" },
  { value: "overseas_only", label: "仅看海外", desc: "自动排除中国大陆及港澳台" },
  { value: "china_only", label: "仅看国内", desc: "聚焦国内与港澳台机会" },
];

const STAGE_OPTIONS: Array<{ value: RadarProfile["user_stage"]; label: string }> = [
  { value: "any", label: "不限阶段" },
  { value: "undergrad", label: "本科在读" },
  { value: "gap_bachelor", label: "本科毕业 / Gap" },
  { value: "master", label: "硕士在读 / 毕业" },
  { value: "phd", label: "博士在读 / 申请" },
  { value: "postdoc", label: "博士后" },
  { value: "professional", label: "职场 / 社招" },
];

const groups = [
  { title: "日常使用", items: [
    { id: "profile", title: "偏好与同步", hint: "方向、地区、刷新频率", icon: Globe, color: "#0879ed" },
    { id: "notify", title: "简报与通知", hint: "时间、邮箱、群聊推送", icon: Bell, color: "#ee494d" },
    { id: "mobile", title: "手机访问", hint: "设备配对、访问权限", icon: Smartphone, color: "#169f73" },
  ] },
  { title: "智能服务", items: [
    { id: "llm", title: "AI 模型", hint: "服务商、密钥、连接测试", icon: KeyRound, color: "#7453d9" },
    { id: "voice", title: "语音", hint: "语音输入与朗读", icon: Volume2, color: "#dc4880" },
  ] },
  { title: "系统", items: [
    { id: "integrations", title: "应用集成", hint: "连接外部工具", icon: Plug, color: "#60748c" },
    { id: "health", title: "数据与备份", hint: "运行状态、备份与恢复", icon: ShieldCheck, color: "#248386" },
  ] },
] as const;
type Panel = Exclude<NonNullable<Props["initialTab"]>, "home">;
const panels = groups.flatMap(group => [...group.items]);

export function SettingsModal({ theme, onTheme, onWizard, open, initialTab = "llm", onClose, onToast }: Props) {
  const qc = useQueryClient();
  const [tab, setTab] = useState<Panel>("profile");
  const [menu, setMenu] = useState(false);
  const [visited, setVisited] = useState<Panel[]>([]);
  const dialog = useRef<HTMLDivElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const choose = (id: Panel) => {
    setVisited(prev => prev.includes(id) ? prev : [...prev, id]);
    setTab(id);
    setMenu(false);
  };
  const settingsQ = useQuery({
    queryKey: ["settings"],
    queryFn: api.settings,
    enabled: open,
  });

  const [radarName, setRadarName] = useState("机会雷达");
  const [focusTopic, setFocusTopic] = useState("");
  const [regionMode, setRegionMode] = useState<RadarProfile["region_mode"]>("global");
  const [excludeRegionsText, setExcludeRegionsText] = useState("");
  const [excludeKeywordsText, setExcludeKeywordsText] = useState("");
  const [userStage, setUserStage] = useState<RadarProfile["user_stage"]>("any");
  const [prefNote, setPrefNote] = useState("");
  const [autoSyncHours, setAutoSyncHours] = useState(24);

  useEffect(() => {
    if (!open) return;
    const first = initialTab === "home" ? "profile" : initialTab;
    setTab(first);
    setMenu(initialTab === "home");
    setVisited([first]);
    const prior = document.activeElement;
    const previousScroll = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previousScroll;
      if (prior instanceof HTMLElement) prior.focus({ preventScroll: true });
    };
  }, [open, initialTab]);

  useEffect(() => {
    if (!open) return;
    const frame = requestAnimationFrame(() => {
      content.current?.scrollTo(0,0);
      const narrow = matchMedia("(max-width: 740px)").matches;
      dialog.current?.querySelector<HTMLElement>(menu && narrow ? ".pref-entry" : ".pref-title")?.focus({preventScroll:true});
    });
    return () => cancelAnimationFrame(frame);
  }, [open, tab, menu]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented) return;
      if (e.key === "Escape") onClose();
      if (e.key !== "Tab" || !dialog.current) return;
      const controls = Array.from(dialog.current.querySelectorAll<HTMLElement>(
        "button, a[href], input, select, textarea, summary, [tabindex='0']"
      )).filter(el => el.getClientRects().length && !el.matches(":disabled"));
      const first = controls[0], last = controls[controls.length - 1];
      if (e.shiftKey && (document.activeElement === first || !controls.includes(document.activeElement as HTMLElement))) {
        e.preventDefault(); last?.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault(); first?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  useEffect(() => {
    const p = settingsQ.data?.profile;
    if (!p) return;
    setRadarName(p.radar_name);
    setFocusTopic(p.focus_topic);
    setRegionMode(p.region_mode);
    setExcludeRegionsText((p.exclude_regions || []).join(", "));
    setExcludeKeywordsText((p.exclude_keywords || []).join(", "));
    setUserStage(p.user_stage);
    setPrefNote(p.background_brief || p.preferences_note || "");
    setAutoSyncHours(p.auto_sync_hours ?? 24);
  }, [settingsQ.data?.profile, open]);

  const saveProfileMut = useMutation({
    mutationFn: () =>
      api.updateProfile({
        radar_name: radarName.trim() || "机会雷达",
        focus_topic: focusTopic.trim(),
        region_mode: regionMode,
        exclude_regions: excludeRegionsText
          .split(/[,，、\n]/)
          .map((x) => x.trim())
          .filter(Boolean),
        exclude_keywords: excludeKeywordsText
          .split(/[,，、\n]/)
          .map((x) => x.trim())
          .filter(Boolean),
        user_stage: userStage,
        background_brief: prefNote.trim(),
        preferences_note: prefNote.trim(),
        auto_sync_hours: autoSyncHours,
      }),
    onSuccess: () => {
      onToast("设置已保存");
      void qc.invalidateQueries({ queryKey: ["settings"] });
      void qc.invalidateQueries({ queryKey: ["briefing"] });
    },
    onError: (e: Error) => onToast(e.message),
  });

  if (!open) return null;
  const current = panels.find(item => item.id === tab)!;
  const close = <button type="button" className="pref-x" aria-label="关闭设置" onClick={onClose}><X size={18}/></button>;
  return (
    <div className="modal-backdrop pref-backdrop" onClick={onClose}>
      <div ref={dialog} role="dialog" aria-label="设置" aria-modal="true" className={`pref-window modal-pop ${menu ? "pref-menu" : ""}`} onClick={e => e.stopPropagation()}>
        <nav aria-label="设置分类" className="pref-sidebar">
          <div className="pref-top"><h2>设置</h2>{close}</div>
          {groups.map(group => <div key={group.title} className="pref-group">
            <h3>{group.title}</h3>
            {group.items.map(({ id, title, hint, icon: Icon, color }) =>
              <button type="button" key={id} onClick={() => choose(id)} aria-current={tab===id ? "page" : undefined}
                className={`pref-entry ${tab===id ? "selected":""}`}>
                <i style={{background:color}}><Icon size={16}/></i>
                <span>{title}<small>{hint}</small></span>
                {id==="llm" && settingsQ.data?.llm.has_api_key && <b title="已保存密钥" aria-label="已保存密钥"/>}
                <ChevronRight size={16}/>
              </button>)}
          </div>)}
          {qc.getQueryData<{is_remote:boolean}>(["mobile-session"])?.is_remote===false && <button type="button" className="pref-theme" onClick={()=>window.dispatchEvent(new Event("or-about"))}>关于机会雷达与更新</button>}
          <button className="pref-theme" onClick={onTheme} role="switch" aria-checked={theme==="dark"}>
            {theme==="dark" ? <Moon size={17}/> : <Sun size={17}/>} 深色模式<span/>
          </button>
        </nav>
        <section className="pref-pane">
          <header className="pref-top">
            <button className="pref-back" onClick={()=>setMenu(true)} aria-label="返回设置"><ChevronLeft size={21}/></button>
            <h2 className="pref-title" tabIndex={-1}>{current.title}</h2>
            {close}
          </header>
          <div ref={content} className="pref-scroll">
          {visited.includes("llm") && <div hidden={tab!=="llm"}><AIProviderSetup llm={settingsQ.data?.llm} onToast={onToast}/></div>}
          {visited.includes("voice") && <div hidden={tab!=="voice"}><VoiceSetup voice={settingsQ.data?.voice} onToast={onToast}/></div>}
          {visited.includes("notify") && <div hidden={tab!=="notify"}><NotifySetup notify={settingsQ.data?.notify} onToast={onToast}/></div>}
          {visited.includes("mobile") && <div hidden={tab!=="mobile"}><MobileAccessPanel onToast={onToast}/></div>}
          {visited.includes("integrations") && <div hidden={tab!=="integrations"}><IntegrationsPanel onToast={onToast}/></div>}
          {visited.includes("health") && <div hidden={tab!=="health"}><SystemHealthPanel onToast={onToast}/></div>}
        {tab === "profile" && (settingsQ.isError ? <button className="btn" onClick={()=>void settingsQ.refetch()}>读取偏好失败，重新加载</button> : !settingsQ.data ? <p>正在加载偏好…</p> : (
          <div className="settings-body">
            <div className="settings-grid-2">
              <div className="field-block">
                <label htmlFor="pref-radarName" className="field-label">雷达名称</label>
                <input
                  className="input"
                  id="pref-radarName" value={radarName}
                  onChange={(e) => setRadarName(e.target.value)}
                />
              </div>
              <div className="field-block">
                <label htmlFor="pref-userStage" className="field-label">当前申请阶段</label>
                <select
                  className="input"
                  id="pref-userStage" value={userStage}
                  onChange={(e) => setUserStage(e.target.value as RadarProfile["user_stage"])}
                >
                  {STAGE_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="field-block">
              <label htmlFor="pref-focusTopic" className="field-label">关注方向</label>
              <input
                className="input"
                id="pref-focusTopic" value={focusTopic}
                onChange={(e) => setFocusTopic(e.target.value)}
                placeholder="例如：AI 实习、天文全奖博士"
              />
            </div>

            <div className="field-block">
              <label className="field-label">地区范围</label>
              <div className="region-cards">
                {REGION_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    className={`region-card ${regionMode === opt.value ? "active" : ""}`}
                    onClick={() => setRegionMode(opt.value)}
                  >
                    <strong>{opt.label}</strong>
                    <span>{opt.desc}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="settings-grid-2">
              <div className="field-block">
                <label htmlFor="pref-excludeKeywordsText" className="field-label">降低优先级的关键词</label>
                <input
                  className="input"
                  id="pref-excludeKeywordsText" value={excludeKeywordsText}
                  onChange={(e) => setExcludeKeywordsText(e.target.value)}
                  placeholder="例如：博后, 外包, 自费, 仅限公民"
                />
              </div>
              <div className="field-block">
                <label htmlFor="pref-excludeRegionsText" className="field-label">排除地区（逗号分隔）</label>
                <input
                  className="input"
                  id="pref-excludeRegionsText" value={excludeRegionsText}
                  onChange={(e) => setExcludeRegionsText(e.target.value)}
                  placeholder="例如：俄罗斯, 印度（可选）"
                />
              </div>
            </div>

            <div className="field-block">
              <label htmlFor="pref-autoSyncHours" className="field-label">打开时自动刷新（距上次同步）</label>
              <select
                className="input"
                id="pref-autoSyncHours" value={autoSyncHours}
                onChange={(e) => setAutoSyncHours(Number(e.target.value))}
              >
                <option value={0}>仅手动刷新</option>
                <option value={12}>12 小时</option>
                <option value={24}>24 小时</option>
                <option value={72}>3 天</option>
              </select>
            </div>

            <div className="field-block">
              <label htmlFor="pref-prefNote" className="field-label">背景与偏好（选填）</label>
              <textarea
                className="input"
                rows={2}
                id="pref-prefNote" value={prefNote}
                onChange={(e) => setPrefNote(e.target.value)}
                placeholder="例如：优先全额资助，标注在校生限制"
              />
            </div>

            <div className="settings-footer pref-save">
              <button className="btn sm" onClick={onWizard}>重新选择方向</button>
              <button
                type="button"
                className="btn primary"
                disabled={saveProfileMut.isPending}
                onClick={() => saveProfileMut.mutate()}
              >
                {saveProfileMut.isPending ? "保存中…" : "保存偏好"}
              </button>
            </div>
          </div>
        ))}
          </div>
        </section>
      </div>
    </div>
  );
}
