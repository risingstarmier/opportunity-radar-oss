import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Building2,
  CheckCircle2,
  ClipboardPaste,
  Copy,
  Database,
  Download,
  ExternalLink,
  Globe,
  GraduationCap,
  Link2,
  Pencil,
  PauseCircle,
  PlayCircle,
  Plus,
  Radar,
  RefreshCw,
  Search,
  Sparkles,
  PackageMinus,
  PackagePlus,
  Settings2,
  Trash2,
  Upload,
  Wrench,
} from "lucide-react";
import { api } from "../api";
import type { DiscoverResponse, ProbeResponse, SourceItem } from "../types";
import { buildBookmarkletCode } from "./QuickClipModal";
import { HelpTip } from "./HelpTip";
import { RegionalBundleComposer } from "./RegionalBundleComposer";

interface Props {
  initialSlug?: string;
  focus?: "research" | "employment" | null;
  onReturn: () => void;
  initialDiscoverGoal?: string | null;
  onClearInitialGoal?: () => void;
  onOpenClip?: (initialUrl?: string) => void;
  onToast: (msg: string) => void;
}

const LIFECYCLE_LABEL: Record<string, string> = {
  ACTIVE: "启用",
  PROBATION: "试用",
  PAUSED: "暂停",
  ARCHIVED: "归档",
};

const LIFECYCLE_CLASS: Record<string, string> = {
  ACTIVE: "chip ok",
  PROBATION: "chip accent",
  PAUSED: "chip warn",
  ARCHIVED: "chip",
};

const TRACK_LABEL: Record<string, string> = {
  ai: "人工智能",
  cs: "计算机",
  physics: "物理",
  astronomy: "天文",
  career: "就业 / 实习",
};

const TRACK_OPTIONS: Array<{ id: string; label: string }> = [
  { id: "all", label: "全部" },
  { id: "ai", label: "人工智能" },
  { id: "cs", label: "计算机" },
  { id: "physics", label: "物理" },
  { id: "astronomy", label: "天文" },
  { id: "career", label: "就业 / 实习" },
];

const HEALTH_BADGE: Record<string, { label: string; cls: string }> = {
  excellent: { label: "信噪比优秀", cls: "chip ok" },
  good: { label: "运行稳定", cls: "chip accent" },
  noisy: { label: "噪音偏高", cls: "chip warn" },
  empty: { label: "暂空", cls: "chip" },
  error: { label: "异常", cls: "chip warn" },
};

const SOURCE_TYPE_LABELS: Record<string, string> = {
  rss: "RSS / 社媒订阅",
  web_list: "通用网页列表",
  page_watch: "单页更新",
  pi_watch: "课题组主页",
  greenhouse: "Greenhouse 直招",
  lever: "Lever 直招",
  ashby: "Ashby 直招",
  manual_clip: "手动剪藏",
  ajo_rss: "AJO 订阅",
  inspire_jobs: "INSPIRE 职位",
  inspire_conf: "INSPIRE 会议",
  astro_web: "官方目录",
};

const TIER_LABELS: Record<string, { label: string; cls: string }> = {
  L1_protocol: { label: "RSS 或 API", cls: "chip ok" },
  L2_web_list: { label: "网页列表", cls: "chip ok" },
  L3_page_watch: { label: "单页更新", cls: "chip accent" },
  L4_blocked: { label: "访问受限，可手动收藏", cls: "chip warn" },
  error: { label: "无法识别网址", cls: "chip" },
};

function formatTime(iso: string | null): string {
  if (!iso) return "尚未同步";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function slugify(input: string): string {
  return input
    .toLowerCase()
    .replace(/^https?:\/\//, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 48);
}

export function SourceManager({ focus, initialSlug, onReturn, initialDiscoverGoal, onClearInitialGoal, onOpenClip, onToast }: Props) {
  const qc = useQueryClient();
  const sourcesQ = useQuery({ queryKey: ["sources"], queryFn: api.sources });
  const packsQ = useQuery({ queryKey: ["source-packs"], queryFn: api.sourcePacks });
  const settingsQ = useQuery({ queryKey: ["settings"], queryFn: api.settings });

  const params = new URLSearchParams(window.location.search);
  const jobs = focus ? focus === "employment" : params.has("mode")
    ? params.get("mode") === "jobs"
    : localStorage.getItem("or-board-mode") === "employment";
  const [section, setSection] = useState(focus && !initialSlug ? "packs" :
    params.get("section") === "starter" && !initialSlug ? "starter" : "mine");
  const [scope,setScope] = useState("全部");
  const [packGroup,setPackGroup] = useState(focus === "employment" ? "就业" : focus === "research" ? "科研" : "全部");
  const [packQuery,setPackQuery] = useState("");
  const [include,setInclude] = useState("");
  const [exclude,setExclude] = useState("");
  const [editInclude,setEditInclude] = useState("");
  const [editExclude,setEditExclude] = useState("");
  const keywords = (s:string) => s.split(/[,，\n]/).map(v=>v.trim()).filter(Boolean);
  const asText = (v:unknown) => Array.isArray(v) ? v.join(", ") : "";
  const [hubTab, setHubTab] = useState<"paste" | "multisource" | "discover" | "recipe">("paste");
  const [atsType, setAtsType] = useState<"greenhouse" | "ashby" | "lever">("greenhouse");
  const [atsCompany, setAtsCompany] = useState("");
  const [atsFilterKw, setAtsFilterKw] = useState("intern, summer, research, ml, ai, graduate");
  const [piUrl, setPiUrl] = useState("");
  const [socialPlatform, setSocialPlatform] = useState<"bluesky" | "reddit" | "rsshub_xhs" | "rsshub_bili" | "rsshub_zhihu" | "rsshub_x">("bluesky");
  const [socialTarget, setSocialTarget] = useState("");
  const [rsshubBase, setRsshubBase] = useState("");
  const [filter, setFilter] = useState(initialSlug || "");
  const [trackFilter, setTrackFilter] = useState("all");
  const [editingSlug, setEditingSlug] = useState<string | null>(null);
  const [expandedPack, setExpandedPack] = useState<string | null>(null);
  const [packAddUrl, setPackAddUrl] = useState("");
  const [showNewPack, setShowNewPack] = useState(false);
  const [newPackName, setNewPackName] = useState("");
  const [newPackTitle, setNewPackTitle] = useState("");
  const [newPackDesc, setNewPackDesc] = useState("");
  const [newPackCopyActive, setNewPackCopyActive] = useState(true);
  const [editName, setEditName] = useState("");
  const [editPlatform, setEditPlatform] = useState("");
  const [editUrl, setEditUrl] = useState("");

  // Paste URL state
  const [url, setUrl] = useState("");
  const [probe, setProbe] = useState<ProbeResponse | null>(null);
  const [name, setName] = useState("");
  const [platform, setPlatform] = useState("");
  const [slug, setSlug] = useState("");
  const [sourceType, setSourceType] = useState("rss");
  const [topicTags, setTopicTags] = useState("");
  const [configText, setConfigText] = useState("{}");

  // AI Discover state
  const [goal, setGoal] = useState("");
  const [discoverRegion, setDiscoverRegion] = useState<"" | "global" | "overseas_only" | "china_only">("");
  const [discoverRes, setDiscoverRes] = useState<DiscoverResponse | null>(null);
  const [selectedDisc, setSelectedDisc] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (!initialDiscoverGoal) return;
    setSection("add");
    setHubTab("discover");
    setGoal(initialDiscoverGoal);
    onClearInitialGoal?.();
  }, [initialDiscoverGoal, onClearInitialGoal]);

  // Recipe share/import state
  const [recipeYaml, setRecipeYaml] = useState("");
  const [applyRecipeProfile, setApplyRecipeProfile] = useState(true);

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ["sources"] });
    void qc.invalidateQueries({ queryKey: ["briefing"] });
    void qc.invalidateQueries({ queryKey: ["source-packs"] });
    void qc.invalidateQueries({ queryKey: ["starter-bundle-matrix"] });
    void qc.invalidateQueries({ queryKey: ["external-links"] });
    void qc.invalidateQueries({ queryKey: ["settings"] });
    void qc.invalidateQueries({ queryKey: ["system-health"] });
  };

  const repairSourceMut = useMutation({
    mutationFn: ({ slug: s, fallback }: { slug: string; fallback: boolean }) =>
      api.repairSource(s, fallback),
    onSuccess: (res) => {
      onToast(res.message);
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const healAllMut = useMutation({
    mutationFn: () => api.systemRepair({ remove_offtopic_sources: true, resync_errored: true }),
    onSuccess: (res) => {
      onToast(res.message);
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const probeMut = useMutation({
    mutationFn: ({ targetUrl, mode }: { targetUrl: string; mode?: "auto" | "web_list" | "page_watch" | "pi_watch" }) =>
      api.probeSource(targetUrl, mode || "auto"),
    onSuccess: (res) => {
      setProbe(res);
      setHubTab("paste");
      if (res.ok) {
        setSlug(res.suggested_slug || slugify(res.resolved_url || url));
        setName(res.suggested_name || url);
        setPlatform(res.suggested_platform || res.suggested_name || url);
        setSourceType(res.source_type);
        setUrl(res.resolved_url || url);
        setConfigText(JSON.stringify(res.config || {}, null, 2));
        onToast(`识别为「${SOURCE_TYPE_LABELS[res.source_type] || res.source_type}」`);
      } else if (res.route_tier === "L4_blocked") {
        onToast("该站点需登录或防爬，可直接加入「快捷链接」或粘贴正文剪藏");
      } else {
        onToast(res.error || "无法识别网址");
      }
    },
    onError: (e: Error) => onToast(e.message),
  });

  const saveRsshubMut = useMutation({
    mutationFn: (val: string) => api.updateProfile({ rsshub_base_url: val.trim() }),
    onSuccess: () => {
      onToast("已保存你的 RSSHub 桥接地址");
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const probeCompanyAts = () => {
    const token = atsCompany.trim().toLowerCase().replace(/[^a-z0-9_-]/g, "");
    if (!token) return;
    const base =
      atsType === "greenhouse"
        ? `https://boards.greenhouse.io/${token}`
        : atsType === "ashby"
          ? `https://jobs.ashbyhq.com/${token}`
          : `https://jobs.lever.co/${token}`;
    setUrl(base);
    probeMut.mutate(
      { targetUrl: base, mode: "auto" },
      {
        onSuccess: (res) => {
          if (res.ok && atsFilterKw.trim()) {
            const kws = atsFilterKw
              .split(/[,，]/)
              .map((k) => k.trim())
              .filter(Boolean);
            setConfigText(JSON.stringify({ ...(res.config || {}), include_keywords: kws }, null, 2));
          }
        },
      },
    );
  };

  const probeSocialSource = () => {
    const t = socialTarget.trim();
    if (!t) return;
    const effectiveRsshub = (rsshubBase.trim() || settingsQ.data?.profile?.rsshub_base_url || "").replace(/\/+$/, "");
    let builtUrl = "";
    if (socialPlatform === "bluesky") {
      const handle = t.replace(/^@/, "").replace(/^https?:\/\/bsky\.app\/profile\//, "").replace(/\/.*$/, "");
      builtUrl = `https://bsky.app/profile/${handle}`;
    } else if (socialPlatform === "reddit") {
      const sub = t.replace(/^r\//i, "").replace(/^https?:\/\/(?:www\.)?reddit\.com\/r\//i, "").replace(/\/.*$/, "");
      builtUrl = `https://www.reddit.com/r/${sub}/`;
    } else {
      if (!effectiveRsshub) {
        onToast("请先在下方填写你的 RSSHub 地址（如 https://rsshub.app 或自建地址），即可生成社媒订阅源");
        return;
      }
      if (socialPlatform === "rsshub_xhs") builtUrl = `${effectiveRsshub}/xiaohongshu/user/${encodeURIComponent(t)}/notes`;
      else if (socialPlatform === "rsshub_bili") builtUrl = `${effectiveRsshub}/bilibili/user/dynamic/${encodeURIComponent(t)}`;
      else if (socialPlatform === "rsshub_zhihu") builtUrl = `${effectiveRsshub}/zhihu/people/activities/${encodeURIComponent(t)}`;
      else builtUrl = `${effectiveRsshub}/twitter/user/${encodeURIComponent(t.replace(/^@/, ""))}`;
    }
    setUrl(builtUrl);
    probeMut.mutate({ targetUrl: builtUrl, mode: "auto" });
  };

  const addAndSyncMut = useMutation({
    mutationFn: async () => {
      let config: Record<string, unknown> = {};
      try {
        config = configText.trim() ? (JSON.parse(configText) as Record<string, unknown>) : {};
      } catch {
        throw new Error("高级配置不是合法 JSON");
      }
      if (include.trim()) config.include_keywords = keywords(include);
      if (exclude.trim()) config.exclude_keywords = keywords(exclude);
      const created = await api.createSource({
        slug: (slug.trim() || slugify(name || url)).slice(0, 60),
        name: name.trim() || url.trim(),
        platform: platform.trim() || name.trim() || url.trim(),
        source_type: sourceType,
        url: url.trim(),
        topic_tags: topicTags
          .split(/[,，]/)
          .map((t) => t.trim())
          .filter(Boolean),
        config,
      });
      const syncRes = await api.syncSource(created.slug);
      return { created, syncRes };
    },
    onSuccess: ({ created, syncRes }) => {
      onToast(
        syncRes.status==="failed" ? "已添加，首次同步失败。请在「需检查」中查看。":
        `已添加「${created.name}」，新增 ${syncRes.inserted} 条机会`,
      );
      setProbe(null);
      setUrl("");
      setSlug("");
      setName("");
      setPlatform("");
      setTopicTags("");
      setConfigText("{}");
      setInclude(""); setExclude(""); setSection("mine"); setScope(syncRes.status==="failed"?"需检查":"全部"); setFilter("");
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const addExternalMut = useMutation({
    mutationFn: (payload: { name: string; platform?: string; url: string; note?: string; badge?: string }) =>
      api.addExternalLink(payload),
    onSuccess: () => {
      onToast("已加入看板「快捷链接」");
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const discoverMut = useMutation({
    mutationFn: () => api.discoverSources(goal.trim(), discoverRegion || undefined),
    onSuccess: (res) => {
      setDiscoverRes(res);
      const sel: Record<string, boolean> = {};
      for (const it of res.auto_collectible) sel[it.slug] = true;
      setSelectedDisc(sel);
      onToast(res.message);
    },
    onError: (e: Error) => onToast(e.message),
  });

  const batchAddMut = useMutation({
    mutationFn: async () => {
      const chosen = (discoverRes?.auto_collectible || []).filter((x) => selectedDisc[x.slug]);
      if (!chosen.length) throw new Error("请至少勾选 1 个来源");
      const batch = await api.createSourcesBatch(
        chosen.map((x) => ({
          slug: x.slug,
          name: x.name,
          platform: x.platform,
          source_type: x.source_type,
          url: x.url,
          config: x.config,
        })),
      );
      await api.syncAll();
      return batch;
    },
    onSuccess: (res) => {
      onToast(`已批量加入 ${res.created} 个新源（更新 ${res.updated} 个）并完成同步！`);
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const exportMut = useMutation({
    mutationFn: api.exportRecipe,
    onSuccess: (res) => {
      setRecipeYaml(res.yaml);
      const blob = new Blob([res.yaml], { type: "text/yaml;charset=utf-8" });
      const dlUrl = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = dlUrl;
      a.download = "opportunity-radar-recipe.yaml";
      a.click();
      URL.revokeObjectURL(dlUrl);
      onToast("配置已导出。分享前请检查网址和参数。");
    },
    onError: (e: Error) => onToast(e.message),
  });

  const importMut = useMutation({
    mutationFn: () =>
      api.importRecipe({
        yaml_text: recipeYaml,
        apply_profile: applyRecipeProfile,
        replace_sources: false,
      }),
    onSuccess: (res) => {
      onToast(res.message);
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const syncAllMut = useMutation({
    mutationFn: api.syncAll,
    onSuccess: (res) => {
      onToast(
        `同步完成：抓取 ${res.fetched}，新增 ${res.inserted}，更新 ${res.updated}` +
          (res.deduped ? `，去重 ${res.deduped}` : "") +
          (res.failed ? `，失败 ${res.failed}` : ""),
      );
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const syncProgressQ = useQuery({
    queryKey: ["tasks-progress-src"],
    queryFn: api.tasksProgress,
    enabled: syncAllMut.isPending,
    refetchInterval: syncAllMut.isPending ? 800 : false,
  });
  const liveSync = syncProgressQ.data?.sync;

  const syncOneMut = useMutation({
    mutationFn: (s: SourceItem) => api.syncSource(s.slug),
    onSuccess: (res) => {
      onToast(
        res.error
          ? `同步失败：${res.error}`
          : `${res.slug}：抓取 ${res.fetched}，新增 ${res.inserted}，更新 ${res.updated}`,
      );
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const toggleMut = useMutation({
    mutationFn: (s: SourceItem) => {
      const isActive = s.enabled && ["ACTIVE", "PROBATION"].includes(s.lifecycle_status);
      return api.updateSource(s.slug, {
        lifecycle_status: isActive ? "PAUSED" : "ACTIVE",
      });
    },
    onSuccess: (src) => {
      onToast(`${src.name} → ${LIFECYCLE_LABEL[src.lifecycle_status] ?? src.lifecycle_status}`);
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const bulkMut = useMutation({
    mutationFn: (payload: { action: "pause" | "enable" | "uninstall"; tracks?: string[] }) =>
      api.bulkSources(payload),
    onSuccess: (res) => {
      onToast(res.message + (res.backup ? `（备份：${res.backup}）` : ""));
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const editMut = useMutation({
    mutationFn: (slugVal: string) =>
      api.updateSource(slugVal, {
        name: editName.trim(),
        platform: editPlatform.trim(),
        url: editUrl.trim(),
        config: {...sources.find(s=>s.slug===slugVal)?.config,
          include_keywords:keywords(editInclude), exclude_keywords:keywords(editExclude)},
      }),
    onSuccess: (src) => {
      onToast(`已更新来源「${src.name}」`);
      setEditingSlug(null);
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const deleteMut = useMutation({
    mutationFn: (s: SourceItem) => api.deleteSource(s.slug),
    onSuccess: () => {
      onToast("来源已删除，其机会记录一并移除");
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const applyPackMut = useMutation({
    mutationFn: async (packName: string) => {
      const res = await api.applySourcePack(packName, "ACTIVE");
      await api.syncAll();
      return res;
    },
    onSuccess: (res) => {
      onToast(`安装并同步完成：新建 ${res.created} 个、更新 ${res.updated} 个来源`);
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const uninstallPackMut = useMutation({
    mutationFn: (packName: string) => api.uninstallSourcePack(packName),
    onSuccess: (res) => {
      onToast(`已卸载「${res.pack_name}」（移除 ${res.removed_sources} 个来源及其机会）`);
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const createPackMut = useMutation({
    mutationFn: () =>
      api.createSourcePack({
        name: newPackName.trim().slice(0, 48),
        title: newPackTitle.trim(),
        description: newPackDesc.trim(),
        include_active_sources: newPackCopyActive,
      }),
    onSuccess: () => {
      onToast(`已创建自定义来源包「${newPackTitle.trim()}」`);
      setShowNewPack(false);
      setNewPackName("");
      setNewPackTitle("");
      setNewPackDesc("");
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const deletePackMut = useMutation({
    mutationFn: (packName: string) => api.deleteSourcePack(packName),
    onSuccess: (res) => {
      onToast(`已删除自定义来源包「${res.deleted_pack}」`);
      setExpandedPack(null);
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const addPackUrlMut = useMutation({
    mutationFn: async ({ packName, targetUrl }: { packName: string; targetUrl: string }) => {
      const pr = await api.probeSource(targetUrl);
      if (!pr.ok) {
        throw new Error(pr.error || "该网址无法自动抓取，建议加入快捷链接");
      }
      const res = await api.addSourceToPack(packName, {
        slug: pr.suggested_slug,
        name: pr.suggested_name,
        platform: pr.suggested_platform || pr.suggested_name,
        source_type: pr.source_type,
        url: pr.resolved_url || targetUrl,
        config: pr.config || {},
      });
      if (res.synced_db) {
        try {
          await api.syncSource(res.slug);
        } catch {
          /* non-fatal */
        }
      }
      return res;
    },
    onSuccess: (res) => {
      onToast(
        `已向来源包新增 1 个源（当前共 ${res.sources_count} 源）` +
          (res.synced_db ? "，并已自动拉取同步" : ""),
      );
      setPackAddUrl("");
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const removePackSrcMut = useMutation({
    mutationFn: ({ packName, srcSlug }: { packName: string; srcSlug: string }) =>
      api.removeSourceFromPack(packName, srcSlug),
    onSuccess: (res) => {
      onToast(`已从来源包移除 ${res.removed_slug}`);
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const sources = sourcesQ.data ?? [];
  const filtered = useMemo(() => {
    const q = filter.trim().toLowerCase();
    return sources.filter(s=>{
      const active = s.enabled && ["ACTIVE","PROBATION"].includes(s.lifecycle_status);
      const needsAttention = !!s.last_error || ["noisy","error"].includes(s.signal_health || "");
      if (trackFilter !== "all" && !(s.tracks || []).includes(trackFilter)) return false;
      if ((scope==="已启用" && !active) || (scope==="已暂停" && active) ||
          (scope==="需检查" && !needsAttention) || (scope==="暂无结果" && s.doc_count>0)) return false;
      return [s.name,s.slug,s.platform,s.source_type,s.pack_name,s.url,SOURCE_TYPE_LABELS[s.source_type]]
        .some(v=>String(v || "").toLowerCase().includes(q));
    });
  }, [sources, filter, scope, trackFilter]);

  const groups:Record<string,string> = {
    "ai-astro-pi-labs-watch":"天文与物理","astronomy-apac-mena-south":"天文与物理",
    "astronomy-opportunities":"天文与物理","china-astro-physics-research":"天文与物理",
    "physics-global-research":"天文与物理","ai-tech-opportunities":"计算机与 AI",
    "cn-academic-careers":"高校与院所","china-ai-tech-careers":"计算机与 AI","top-ai-companies-ats":"计算机与 AI",
    "tech-science-social-media":"媒体与期刊",
  };
  const packs = (packsQ.data ?? []).map(p=>({...p,group:p.builtin===false?"自定义":groups[p.name]||"地区综合"}));
  const employmentPacks = ["cn-academic-careers", "china-ai-tech-careers", "top-ai-companies-ats", "ai-tech-opportunities", "tech-science-social-media"];
  const researchPacks = ["高校与院所", "天文与物理", "地区综合", "媒体与期刊"];
  const visiblePacks = packs.filter(p=>(packGroup==="全部" || packGroup===p.group ||
      (packGroup==="就业" && employmentPacks.includes(p.name)) ||
      (packGroup==="科研" && (researchPacks.includes(p.group) || p.name==="ai-tech-opportunities")) ||
      (packGroup==="已添加" && !!p.installed_count)) &&
      [p.title,p.description,...p.sources.map(s=>s.name)].join(" ").toLowerCase().includes(packQuery.trim().toLowerCase()))
    .sort((a,b) => packGroup === "就业"
      ? employmentPacks.indexOf(a.name) - employmentPacks.indexOf(b.name)
      : a.group.localeCompare(b.group,"zh") || a.title.localeCompare(b.title,"zh"));
  const activeCount = sources.filter(
    (s) => s.enabled && ["ACTIVE", "PROBATION"].includes(s.lifecycle_status),
  ).length;
  const docsCount = sources.reduce((sum, s) => sum + s.doc_count, 0);
  const trackCounts = useMemo(() => {
    const counts: Record<string, number> = { all: sources.length };
    for (const track of TRACK_OPTIONS) {
      if (track.id === "all") continue;
      counts[track.id] = sources.filter((s) => (s.tracks || []).includes(track.id)).length;
    }
    return counts;
  }, [sources]);
  const bulkScoped = useMemo(
    () => (trackFilter === "all" ? sources : sources.filter((s) => (s.tracks || []).includes(trackFilter))),
    [sources, trackFilter],
  );
  const bulkActiveCount = bulkScoped.filter(
    (s) => s.enabled && ["ACTIVE", "PROBATION"].includes(s.lifecycle_status),
  ).length;
  const bulkPausedCount = bulkScoped.filter((s) => s.lifecycle_status === "PAUSED").length;
  const bulkScopeLabel = trackFilter === "all" ? "全部来源" : `${TRACK_LABEL[trackFilter] || trackFilter}类`;
  const bulkTrackPayload = trackFilter === "all" ? undefined : [trackFilter];

  return (
    <div className="source-manager">
      {focus && <button className="source-return" onClick={onReturn}>← 返回{focus==="employment" ? "就业" : "科研"}看板</button>}
      <div className="source-heading">
        <h1>来源</h1><span className="muted">{activeCount} 个启用 · 累计收录 {docsCount} 条</span>
      </div>
      <div className="source-tabs" role="group" aria-label="来源管理">
        {[["mine","我的来源"],["add","添加来源"],["starter","初始组合"],["packs","来源包"]].map(([key,label])=>
          <button key={key} aria-pressed={section===key} onClick={()=>setSection(key)}>{label}</button>)}
      </div>
      <div hidden={section !== "add"}>
      {/* Zero-Code Universal Source Hub */}
      <div className="card hub-card">
        <div className="row-between" style={{ marginBottom: 12, flexWrap: "wrap", gap: 8 }}>
          <div>
            <div className="section-title">
              <Sparkles size={16} color="var(--accent)" /> 添加来源
              <HelpTip title="网址" items={[{ text: "粘贴招聘列表或订阅地址，先预览再添加。" }]} />
            </div>

          </div>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            <button
              type="button"
              className={`subtab-btn ${hubTab === "paste" ? "active" : ""}`}
              onClick={() => setHubTab("paste")}
            >
              <Link2 size={13} /> 粘贴网址
            </button>
            <button
              type="button"
              className={`subtab-btn ${hubTab === "multisource" ? "active" : ""}`}
              onClick={() => setHubTab("multisource")}
            >
              <Building2 size={13} /> 公司、课题组和社交平台
            </button>
            <button
              type="button"
              className={`subtab-btn ${hubTab === "discover" ? "active" : ""}`}
              onClick={() => setHubTab("discover")}
            >
              <Sparkles size={13} /> 查找来源
            </button>
            <button
              type="button"
              className={`subtab-btn ${hubTab === "recipe" ? "active" : ""}`}
              onClick={() => setHubTab("recipe")}
            >
              <Upload size={13} /> 配置导出 / 导入
            </button>
            <button
              type="button"
              className="btn sm"
              onClick={() => onOpenClip?.("")}
            >
              <ClipboardPaste size={13} /> 贴入单条文案
            </button>
          </div>
        </div>

        {/* Tab 1: Smart Paste URL (4-Tier Router) */}
        <p className="guide-line">{{
          paste:"粘贴高校、学院、地区申请网、招聘网站或聚合站的列表页。识别后核对样例，再保存并同步。需要登录的网页可存为快捷链接。",
          multisource:"选择公司招聘系统、导师主页或社交媒体。优先使用网站提供的订阅地址或公开接口。只有一则公告时，选「贴入单条文案」。",
          discover:"写下方向、地区和关键词，例如「香港，计算机视觉，暑研」。将调用已配置的模型 API 查找候选网站，再检查能否读取。勾选结果后才添加。",
          recipe:"选择对方分享的 YAML 文件，检查网址后点「导入配置」。只想添加来源时，取消勾选下方的个人设置选项。",
        }[hubTab]}</p>
        <details className="guide-line" style={{ marginTop: -4, marginBottom: 12 }}>
          <summary>支持哪些来源？怎么配出稳定的高质量信源？（6 类渠道速查）</summary>
          <ul style={{ margin: "8px 0 4px", paddingLeft: 18, fontSize: 12.5, lineHeight: 1.7 }}>
            <li><strong>学术与招聘聚合站</strong>（如 INSPIRE-HEP、EURAXESS、jobs.ac.uk）：在「粘贴网址」贴入搜索列表或 RSS 地址即可自动轮询。</li>
            <li><strong>高校 / 学院 / 研究所官网</strong>：直接贴招生公告栏或 Open Positions 列表页，识别后在下方填写「包含关键词」过滤无关通知。</li>
            <li><strong>地区官方申请门户</strong>：公开通知栏可直接添加监控；需实名登录填报的系统（如 CSC、研招网）点右上角存入「快捷链接」。</li>
            <li><strong>名企公开招聘系统</strong>：切到「公司、课题组和社交平台」，选 Greenhouse / Ashby / Lever 填入企业代号直连官方接口。</li>
            <li><strong>课题组主页</strong>　粘贴实验室主页，选择「导师主页」跟踪招募信息。</li>
            <li><strong>社交媒体与宣传媒体</strong>：支持 Bluesky / Reddit 直连及小红书、知乎、B站 RSSHub 桥接；也可在「查找来源」调用模型 API 按关键词搜集候选站，或在「配置导出 / 导入」一键共享 YAML 信源配方。</li>
          </ul>
        </details>
        {hubTab === "paste" && (
          <div className="hub-panel fade-in">
            <div className="probe-row">
              <input
                className="input"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && url.trim()) {
                    probeMut.mutate({ targetUrl: url.trim() });
                  }
                }}
                placeholder="粘贴任意官网网址：高校招生页 / 招聘列表 / 开源项目页 / RSS / GitHub 仓库…"
              />
              <button
                type="button"
                className="btn primary"
                disabled={!url.trim() || probeMut.isPending}
                onClick={() => probeMut.mutate({ targetUrl: url.trim() })}
              >
                <Search size={14} className={probeMut.isPending ? "spin" : ""} />
                {probeMut.isPending ? "识别网址中…" : "识别网址"}
              </button>
            </div>

            {probe && (
              <div className={`probe-box ${probe.ok ? "" : "failed"}`} style={{ marginTop: 12 }}>
                <div className="row-between" style={{ flexWrap: "wrap", gap: 8 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <span className={TIER_LABELS[probe.route_tier || "error"]?.cls || "chip"}>
                      {TIER_LABELS[probe.route_tier || "error"]?.label || probe.source_type}
                    </span>
                    <code style={{ fontSize: 12 }}>{probe.resolved_url || probe.input_url}</code>
                  </div>
                  {probe.ok && probe.alt_mode && (
                    <button
                      type="button"
                      className="btn sm"
                      disabled={probeMut.isPending}
                      onClick={() =>
                        probeMut.mutate({
                          targetUrl: probe.resolved_url || url.trim(),
                          mode: probe.alt_mode as "web_list" | "page_watch" | "pi_watch",
                        })
                      }
                    >
                      切换为
                      {probe.alt_mode === "page_watch"
                        ? "单页更新"
                        : probe.alt_mode === "pi_watch"
                          ? "课题组主页"
                          : "网页列表模式"}
                    </button>
                  )}
                </div>

                {probe.ok ? (
                  <>
                    {probe.samples.length > 0 && (
                      <ul className="probe-samples" style={{ marginTop: 8 }}>
                        {probe.samples.slice(0, 4).map((sample, i) => (
                          <li key={i} title={sample.url}>
                            {sample.title}
                            {sample.deadline ? `（${sample.deadline}）` : ""}
                          </li>
                        ))}
                      </ul>
                    )}

                    <div className="settings-grid-2" style={{ marginTop: 12 }}>
                      <div className="field-block">
                        <label className="field-label">来源名称（看板展示用）</label>
                        <input
                          className="input"
                          value={name}
                          onChange={(e) => setName(e.target.value)}
                        />
                      </div>
                      <div className="field-block">
                        <label className="field-label">平台简称</label>
                        <input
                          className="input"
                          value={platform}
                          onChange={(e) => setPlatform(e.target.value)}
                        />
                      </div>
                    </div>

                    <div className="settings-grid-2" style={{marginTop:12}}>
                      <label>包含任一关键词（可选）<input className="input" value={include} onChange={e=>setInclude(e.target.value)} placeholder="例如，暑研, internship"/></label>
                      <label>排除关键词（可选）<input className="input" value={exclude} onChange={e=>setExclude(e.target.value)} placeholder="例如，已结束, closed"/></label>
                    </div>
                    <p className="muted">逗号分隔。以上条件在同步时生效，填入后会替代对应的高级关键词规则。</p>
                    <details className="adv-details" style={{ marginTop: 10 }}>
                      <summary className="muted" style={{ cursor: "pointer", fontSize: 12 }}>
                        高级设置（开发者选项：Slug / 采集器类型 / JSON 规则）
                      </summary>
                      <div className="settings-grid-2" style={{ marginTop: 8 }}>
                        <div className="field-block">
                          <label className="field-label">Slug 标识</label>
                          <input
                            className="input"
                            value={slug}
                            onChange={(e) => setSlug(e.target.value)}
                          />
                        </div>
                        <div className="field-block">
                          <label className="field-label">采集器类型</label>
                          <select
                            className="input"
                            value={sourceType}
                            onChange={(e) => setSourceType(e.target.value)}
                          >
                            {Object.entries(SOURCE_TYPE_LABELS)
                              .filter(([k]) => k !== "manual_clip")
                              .map(([val, lbl]) => (
                                <option key={val} value={val}>
                                  {lbl} ({val})
                                </option>
                              ))}
                          </select>
                        </div>
                      </div>
                      <div className="field-block" style={{ marginTop: 8 }}>
                        <label className="field-label">标签（逗号分隔）</label>
                        <input
                          className="input"
                          value={topicTags}
                          onChange={(e) => setTopicTags(e.target.value)}
                          placeholder="例如：china, ai, intern"
                        />
                      </div>
                      <div className="field-block" style={{ marginTop: 8 }}>
                        <label className="field-label">采集规则 JSON</label>
                        <textarea
                          className="input"
                          rows={3}
                          value={configText}
                          onChange={(e) => setConfigText(e.target.value)}
                        />
                      </div>
                    </details>

                    <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 12 }}>
                      <button
                        type="button"
                        className="btn primary"
                        disabled={addAndSyncMut.isPending}
                        onClick={() => addAndSyncMut.mutate()}
                      >
                        <Plus size={14} />
                        {addAndSyncMut.isPending ? "加入并首次同步中…" : "添加并同步"}
                      </button>
                    </div>
                  </>
                ) : (
                  <div style={{ marginTop: 8 }}>
                    <div style={{ fontSize: 13 }}>{probe.error}</div>
                    {probe.route_tier === "L4_blocked" && (
                      <div style={{ display: "flex", gap: 8, marginTop: 10, flexWrap: "wrap" }}>
                        <button
                          type="button"
                          className="btn sm primary"
                          disabled={addExternalMut.isPending}
                          onClick={() =>
                            addExternalMut.mutate({
                              name: probe.suggested_name || url.trim(),
                              platform: probe.suggested_platform || "外部入口",
                              url: probe.resolved_url || url.trim(),
                              note: `HTTP ${probe.http_status || 403} 需登录或手动浏览`,
                              badge: "需登录 · 外链",
                            })
                          }
                        >
                          <ExternalLink size={12} /> 加入快捷链接
                        </button>
                        <button
                          type="button"
                          className="btn sm"
                          onClick={() => onOpenClip?.(probe.resolved_url || url.trim())}
                        >
                          <ClipboardPaste size={12} /> 粘贴正文
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* Tab 1.5: Multi-Source Quick Builder (Company ATS / PI Watch / Social & RSSHub / Bookmarklet) */}
        {hubTab === "multisource" && (
          <div className="hub-panel fade-in multi-source-grid">
            {/* 1. Company ATS */}
            <div className="multi-source-card">
              <div className="section-title" style={{ fontSize: 14, marginBottom: 4 }}>
                <Building2 size={14} color="var(--accent)" /> 公司招聘页
              </div>
              <p className="muted" style={{ fontSize: 12, margin: "0 0 8px" }}>
                直连 Greenhouse / Ashby / Lever 公开招聘接口（如 anthropic、openai、stripe、linear、perplexity）
              </p>
              <div className="probe-row">
                <select
                  className="input"
                  value={atsType}
                  onChange={(e) => setAtsType(e.target.value as "greenhouse" | "ashby" | "lever")}
                >
                  <option value="greenhouse">Greenhouse</option>
                  <option value="ashby">Ashby</option>
                  <option value="lever">Lever</option>
                </select>
                <input
                  className="input"
                  value={atsCompany}
                  onChange={(e) => setAtsCompany(e.target.value)}
                  placeholder="公司英文标识（如 anthropic / openai）"
                />
                <button
                  type="button"
                  className="btn sm primary"
                  disabled={!atsCompany.trim() || probeMut.isPending}
                  onClick={probeCompanyAts}
                >
                  检查连接
                </button>
              </div>
              <input
                className="input"
                style={{ marginTop: 7, fontSize: 12, padding: "6px 10px" }}
                value={atsFilterKw}
                onChange={(e) => setAtsFilterKw(e.target.value)}
                placeholder="岗位过滤关键词（逗号分隔，留空抓全部）"
              />
            </div>

            {/* 2. PI / Lab Semantic Diff Sentinel */}
            <div className="multi-source-card">
              <div className="section-title" style={{ fontSize: 14, marginBottom: 4 }}>
                <GraduationCap size={14} color="var(--accent)" /> 关注导师或实验室
              </div>
              <p className="muted" style={{ fontSize: 12, margin: "0 0 8px" }}>
                同步时检查主页上是否有新的招募信息。
              </p>
              <div className="probe-row">
                <input
                  className="input"
                  value={piUrl}
                  onChange={(e) => setPiUrl(e.target.value)}
                  placeholder="粘贴导师或实验室的主页链接"
                />
                <button
                  type="button"
                  className="btn sm primary"
                  disabled={!piUrl.trim().startsWith("http") || probeMut.isPending}
                  onClick={() => {
                    setUrl(piUrl.trim());
                    probeMut.mutate({ targetUrl: piUrl.trim(), mode: "pi_watch" });
                  }}
                >
                  检查主页
                </button>
              </div>
            </div>

            {/* 3. Open Social + RSSHub Bridge */}
            <div className="multi-source-card">
              <div className="section-title" style={{ fontSize: 14, marginBottom: 4 }}>
                <Globe size={14} color="var(--accent)" /> 盯社媒博主 / 社区（Bluesky · Reddit · RSSHub）
              </div>
              <p className="muted" style={{ fontSize: 12, margin: "0 0 8px" }}>
                Bluesky 与 Reddit 免登录直连；小红书 / B站 / 知乎 / X 可配置自建或公共 RSSHub 桥接
              </p>
              <div className="probe-row">
                <select
                  className="input"
                  value={socialPlatform}
                  onChange={(e) =>
                    setSocialPlatform(
                      e.target.value as "bluesky" | "reddit" | "rsshub_xhs" | "rsshub_bili" | "rsshub_zhihu" | "rsshub_x",
                    )
                  }
                >
                  <option value="bluesky">Bluesky 博主/PI</option>
                  <option value="reddit">Reddit 板块</option>
                  <option value="rsshub_xhs">小红书（RSSHub）</option>
                  <option value="rsshub_bili">B站 UP（RSSHub）</option>
                  <option value="rsshub_zhihu">知乎（RSSHub）</option>
                  <option value="rsshub_x">X / Twitter（RSSHub）</option>
                </select>
                <input
                  className="input"
                  value={socialTarget}
                  onChange={(e) => setSocialTarget(e.target.value)}
                  placeholder={
                    socialPlatform === "bluesky"
                      ? "如 nasa.gov 或教授 handle"
                      : socialPlatform === "reddit"
                        ? "如 MachineLearning / Astronomy"
                        : "博主 ID / 用户名"
                  }
                />
                <button
                  type="button"
                  className="btn sm primary"
                  disabled={!socialTarget.trim() || probeMut.isPending}
                  onClick={probeSocialSource}
                >
                  生成并检查
                </button>
              </div>
              {socialPlatform.startsWith("rsshub_") && (
                <div style={{ display: "flex", gap: 6, marginTop: 7 }}>
                  <input
                    className="input"
                    style={{ fontSize: 12, padding: "6px 10px" }}
                    value={rsshubBase || settingsQ.data?.profile?.rsshub_base_url || ""}
                    onChange={(e) => setRsshubBase(e.target.value)}
                    placeholder="填写你的 RSSHub 地址（如 https://rsshub.app 或自建域名）"
                  />
                  <button
                    type="button"
                    className="btn sm"
                    disabled={saveRsshubMut.isPending}
                    onClick={() => saveRsshubMut.mutate(rsshubBase)}
                  >
                    保存地址
                  </button>
                </div>
              )}
            </div>

            {/* 4. 1-Click Browser Bookmarklet */}
            <div className="multi-source-card">
              <div className="section-title" style={{ fontSize: 14, marginBottom: 4 }}>
                <ClipboardPaste size={14} color="var(--accent)" /> 浏览器书签
              </div>
              <p className="muted" style={{ fontSize: 12, margin: "0 0 10px" }}>
                将按钮拖到书签栏。在目标网页点击书签，可添加当前页面。
              </p>
              <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                <a
                  className="bookmarklet-btn"
                  href={buildBookmarkletCode(window.location.origin)}
                  onClick={(e) => {
                    e.preventDefault();
                    onToast("请按住此按钮直接「拖拽」到浏览器书签栏，或点右侧复制代码");
                  }}
                >
                  剪藏到机会雷达
                </a>
                <button
                  type="button"
                  className="btn sm"
                  onClick={() => {
                    void navigator.clipboard.writeText(buildBookmarkletCode(window.location.origin));
                    onToast("已复制书签代码！");
                  }}
                >
                  <Copy size={12} /> 复制代码
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Tab 2: AI Source Discovery + Live Verification */}
        {hubTab === "discover" && (
          <div className="hub-panel fade-in">
            <div className="probe-row">
              <input
                className="input"
                value={goal}
                onChange={(e) => setGoal(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && goal.trim()) discoverMut.mutate();
                }}
                placeholder="说一句想盯的机会：例如「国内 AI 算法实习和开源之夏」或「欧洲生物信息全奖硕士」"
              />
              <select
                className="input"
                style={{ width: "auto" }}
                value={discoverRegion}
                onChange={(e) =>
                  setDiscoverRegion(e.target.value as "" | "global" | "overseas_only" | "china_only")
                }
              >
                <option value="">跟随雷达地域</option>
                <option value="global">全球（含国内）</option>
                <option value="china_only">仅国内</option>
                <option value="overseas_only">仅海外</option>
              </select>
              <button
                type="button"
                className="btn primary"
                disabled={!goal.trim() || discoverMut.isPending}
                onClick={() => discoverMut.mutate()}
              >
                <Sparkles size={14} className={discoverMut.isPending ? "spin" : ""} />
                {discoverMut.isPending ? "正在检查网站…" : "查找并检查"}
              </button>
            </div>

            {discoverRes && (
              <div style={{ marginTop: 12 }}>
                <div className={`test-banner ${discoverRes.ok ? "ok" : "err"}`}>
                  {discoverRes.message}
                </div>

                {discoverRes.auto_collectible.length > 0 && (
                  <div style={{ marginTop: 12 }}>
                    <div className="row-between" style={{ marginBottom: 8 }}>
                      <strong style={{ fontSize: 13.5 }}>
                        <CheckCircle2 size={14} color="var(--accent)" style={{ verticalAlign: "-2px" }} />{" "}
                        已检查 · 可自动抓取来源（{discoverRes.auto_collectible.length}）
                      </strong>
                      <button
                        type="button"
                        className="btn sm primary"
                        disabled={batchAddMut.isPending}
                        onClick={() => batchAddMut.mutate()}
                      >
                        <Plus size={13} />
                        {batchAddMut.isPending ? "批量加入同步中…" : "批量加入勾选项并同步"}
                      </button>
                    </div>
                    <div className="discover-mini-list">
                      {discoverRes.auto_collectible.map((item) => (
                        <label key={item.slug} className="discover-mini-row">
                          <input
                            type="checkbox"
                            checked={Boolean(selectedDisc[item.slug])}
                            onChange={(e) =>
                              setSelectedDisc((prev) => ({
                                ...prev,
                                [item.slug]: e.target.checked,
                              }))
                            }
                          />
                          <div style={{ flex: 1 }}>
                            <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                              <strong>{item.name}</strong>
                              <span className="chip">
                                {SOURCE_TYPE_LABELS[item.source_type] || item.source_type}
                              </span>
                            </div>
                            <div className="muted" style={{ fontSize: 12, marginTop: 2 }}>
                              {item.reason} · <code>{item.url}</code>
                            </div>
                            {item.samples.length > 0 && (
                              <div className="muted" style={{ fontSize: 11.5, marginTop: 2 }}>
                                实测抓到：{item.samples[0].title}
                              </div>
                            )}
                          </div>
                        </label>
                      ))}
                    </div>
                  </div>
                )}

                {discoverRes.external_links.length > 0 && (
                  <div style={{ marginTop: 12 }}>
                    <strong style={{ fontSize: 13.5 }}>
                      <Globe size={14} style={{ verticalAlign: "-2px" }} /> 需登录 / 防爬站 · 建议加入快捷链接
                    </strong>
                    <div className="discover-mini-list" style={{ marginTop: 6 }}>
                      {discoverRes.external_links.map((ext) => (
                        <div key={ext.url} className="discover-mini-row" style={{ justifyContent: "space-between" }}>
                          <div>
                            <strong>{ext.name}</strong>{" "}
                            <span className="chip warn">{ext.badge}</span>
                            <div className="muted" style={{ fontSize: 12 }}>
                              {ext.note} · {ext.url}
                            </div>
                          </div>
                          <button
                            type="button"
                            className="btn sm"
                            onClick={() => addExternalMut.mutate(ext)}
                          >
                            + 加入外链墙
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* Tab 3: Portable Recipe Export / Import */}
        {hubTab === "recipe" && (
          <div className="hub-panel fade-in">
            <div className="row-between" style={{ marginBottom: 10, flexWrap: "wrap", gap: 8 }}>
              <div className="muted" style={{ fontSize: 12.5 }}>
                导出包含关注方向、关键词、来源网址和配置。分享前请检查链接和自定义参数中是否含私人信息。
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button
                  type="button"
                  className="btn sm"
                  disabled={exportMut.isPending}
                  onClick={() => exportMut.mutate()}
                >
                  <Download size={13} /> 导出当前雷达配置 (.yaml)
                </button>
                <label className="btn sm" style={{ cursor: "pointer" }}>
                  <Upload size={13} /> 选择 .yaml 文件
                  <input
                    type="file"
                    accept=".yaml,.yml,.txt"
                    style={{ display: "none" }}
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (!f) return;
                      const reader = new FileReader();
                      reader.onload = () => setRecipeYaml(String(reader.result || ""));
                      reader.readAsText(f);
                    }}
                  />
                </label>
              </div>
            </div>
            <textarea
              className="input"
              rows={7}
              value={recipeYaml}
              onChange={(e) => setRecipeYaml(e.target.value)}
              placeholder="点击上方「导出」查看当前配置，或将他人分享的 YAML 配置粘贴到此处导入…"
              style={{ fontFamily: "monospace", fontSize: 12 }}
            />
            <div className="row-between" style={{ marginTop: 10, flexWrap: "wrap", gap: 8 }}>
              <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12.5 }}>
                <input
                  type="checkbox"
                  checked={applyRecipeProfile}
                  onChange={(e) => setApplyRecipeProfile(e.target.checked)}
                />
                同时应用配置里的雷达名称、地区范围与分类
              </label>
              <button
                type="button"
                className="btn primary sm"
                disabled={!recipeYaml.trim() || importMut.isPending}
                onClick={() => importMut.mutate()}
              >
                <Upload size={13} /> {importMut.isPending ? "导入中…" : "导入配置"}
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Beginner-Friendly 12-Region x 5-Track Starter Bundle Composer */}
      </div>
      <div hidden={section !== "starter"}>
      <p className="guide-line">从地区开始，为每个地区选择领域。最后核对网站，取消勾选不会删除已添加的来源。</p>
      <RegionalBundleComposer
        key={jobs ? "employment" : "research"}
        initialTracks={jobs ? ["career", "ai"] : ["astronomy", "ai"]}
        installed={sources.map(s=>s.slug)} existingSourcesCount={sources.length}
        onApplied={invalidate}
        onToast={onToast}
      />

      </div>
      <div hidden={section !== "packs"}>
      {/* Source Packs — One-Click Install / Uninstall & Manual Pack Curation */}
      <div className="card">
        <div className="row-between section-head" style={{ flexWrap: "wrap", gap: 10 }}>
          <div>
            <div className="section-title">
              <Database size={16} /> 来源包
              <HelpTip title="来源包" items={[{ text: "卸载会同时移除该包的来源和相关机会。只想停止更新时，请暂停来源。" }]} />
            </div>

          </div>
          <button
            type="button"
            className="btn sm"
            onClick={() => setShowNewPack((v) => !v)}
          >
            <Plus size={13} /> {showNewPack ? "收起新建" : "新建自定义来源包"}
          </button>
        </div>

        {showNewPack && (
          <div className="pack-create-box fade-in">
            <div className="settings-grid-2">
              <div className="field-block">
                <label className="field-label">来源包名称</label>
                <input
                  className="input"
                  value={newPackTitle}
                  onChange={(e) => setNewPackTitle(e.target.value)}
                  placeholder="例如：2027 欧洲生物信息全奖包"
                />
              </div>
              <div className="field-block">
                <label className="field-label">英文标识（可选，自动生成）</label>
                <input
                  className="input"
                  value={newPackName}
                  onChange={(e) => setNewPackName(e.target.value)}
                  placeholder="bioinfo-eu-2027"
                />
              </div>
            </div>
            <div className="field-block" style={{ marginTop: 8 }}>
              <label className="field-label">简介说明</label>
              <input
                className="input"
                value={newPackDesc}
                onChange={(e) => setNewPackDesc(e.target.value)}
                placeholder="一句话说明适合哪类用户使用"
              />
            </div>
            <div className="row-between" style={{ marginTop: 10, flexWrap: "wrap", gap: 8 }}>
              <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12.5 }}>
                <input
                  type="checkbox"
                  checked={newPackCopyActive}
                  onChange={(e) => setNewPackCopyActive(e.target.checked)}
                />
                将当前已启用的来源打包存进该来源包
              </label>
              <button
                type="button"
                className="btn sm primary"
                disabled={!newPackTitle.trim() || createPackMut.isPending}
                onClick={() => createPackMut.mutate()}
              >
                {createPackMut.isPending ? "创建中…" : "确认创建来源包"}
              </button>
            </div>
          </div>
        )}

        <p className="guide-line">两版共用来源。先查看网站名单，再安装。单个网站可在「我的来源」暂停或同步。</p>
        <input type="search" className="input" placeholder="搜索来源包或机构" aria-label="搜索来源包或机构" value={packQuery} onChange={e=>setPackQuery(e.target.value)}/>
        <div className="source-options">
          {["全部","就业","科研","高校与院所","天文与物理","计算机与 AI","地区综合","媒体与期刊","自定义","已添加"].map(g=>
            <button aria-pressed={packGroup===g} className={"subtab-btn "+(packGroup===g?"active":"")} key={g} onClick={()=>setPackGroup(g)}>{g}</button>)}
        </div>
        {!visiblePacks.length && <p className="muted">{packsQ.isLoading?"读取中…":"此分类下暂无匹配的来源包。"}</p>}
        <div className="pack-grid">
          {visiblePacks.map((pack) => {
            const installed = Boolean(pack.is_installed);
            const isOpen = expandedPack === pack.name;
            return (
              <div className={`pack-card-apple ${installed ? "installed" : ""}`} key={pack.name}>
                <div className="pack-card-top">
                  <div style={{ minWidth: 0 }}>
                    <div className="pack-title-row">
                      <span className="pack-name"><small>{pack.group}</small>{pack.title || pack.name}</span>
                      <span className={`chip ${installed ? "ok" : ""}`}>
                        {installed
                          ? `已添加 ${pack.installed_count ?? 0}/${pack.sources_count}`
                          : `${pack.sources_count} 个来源`}
                      </span>
                    </div>
                    <p className="pack-desc">{pack.description || pack.name}</p>
                  </div>
                </div>

                <div className="pack-actions-row">
                  <button
                    type="button"
                    className="btn sm"
                    onClick={() => {
                      setExpandedPack(isOpen ? null : pack.name);
                      setPackAddUrl("");
                    }}
                  >
                    <Settings2 size={12} /> {isOpen ? "收起包内来源" : `查看网站 (${pack.sources_count})`}
                  </button>
                  <div style={{ display: "flex", gap: 6 }}>
                    {installed ? (
                      <>
                        <button
                          type="button"
                          className="btn sm"
                          disabled={applyPackMut.isPending}
                          onClick={() => applyPackMut.mutate(pack.name)}
                        >
                          <RefreshCw size={12} /> 更新同步
                        </button>
                        <button
                          type="button"
                          className="btn sm danger"
                          disabled={uninstallPackMut.isPending}
                          onClick={() => {
                            const trackedWarn =
                              (pack.tracked_opp_count ?? 0) > 0
                                ? `\n\n⚠️ 注意：该包下有 ${pack.tracked_opp_count} 条你已收藏/准备中/已投递的机会及备忘也会一并移除！`
                                : "";
                            if (
                              window.confirm(
                                `卸载「${pack.title}」？将移除该包已安装的来源及对应机会记录（来源包本身保留，随时可重装）。${trackedWarn}`,
                              )
                            ) {
                              uninstallPackMut.mutate(pack.name);
                            }
                          }}
                        >
                          <PackageMinus size={12} /> 卸载
                        </button>
                      </>
                    ) : (
                      <button
                        type="button"
                        className="btn sm primary"
                        disabled={applyPackMut.isPending}
                        onClick={() => applyPackMut.mutate(pack.name)}
                      >
                        <PackagePlus size={12} /> {applyPackMut.isPending ? "安装同步中…" : "安装"}
                      </button>
                    )}
                    {pack.builtin === false && (
                      <button
                        type="button"
                        className="btn sm danger"
                        disabled={deletePackMut.isPending}
                        title="永久删除这个自定义来源包"
                        onClick={() => {
                          if (window.confirm(`永久删除自定义来源包「${pack.title}」及其已安装的来源？`)) {
                            deletePackMut.mutate(pack.name);
                          }
                        }}
                      >
                        <Trash2 size={12} />
                      </button>
                    )}
                  </div>
                </div>

                {isOpen && (
                  <div className="pack-editor-drawer fade-in">
                    <div className="pack-source-list">
                      {(pack.sources || []).map((s) => {
                        const sSlug = String(s.slug || "");
                        const sName = String(s.name || sSlug);
                        const sType = String(s.source_type || "rss");
                        const sUrl = String(s.url || "");
                        return (
                          <div key={sSlug} className="pack-source-row">
                            <div style={{ minWidth: 0, flex: 1 }}>
                              <div style={{ fontSize: 12.5, fontWeight: 600 }}>
                                {sName}{" "}
                                <span className="muted" style={{ fontWeight: 400 }}>
                                  · {SOURCE_TYPE_LABELS[sType] || sType}
                                </span>
                              </div>
                              <div className="source-url">{sUrl}</div>
                            </div>
                            <button
                              type="button"
                              className="btn sm danger"
                              disabled={removePackSrcMut.isPending}
                              onClick={() => removePackSrcMut.mutate({ packName: pack.name, srcSlug: sSlug })}
                              title="从该来源包移除"
                            >
                              <Trash2 size={12} />
                            </button>
                          </div>
                        );
                      })}
                      {(pack.sources || []).length === 0 && (
                        <div className="muted" style={{ fontSize: 12 }}>
                          该来源包目前为空，在下方粘贴网址即可往里添加来源。
                        </div>
                      )}
                    </div>

                    <div className="probe-row" style={{ marginTop: 10 }}>
                      <input
                        className="input"
                        value={packAddUrl}
                        onChange={(e) => setPackAddUrl(e.target.value)}
                        placeholder="粘贴要加入此包的网址"
                      />
                      <button
                        type="button"
                        className="btn sm primary"
                        disabled={!packAddUrl.trim().startsWith("http") || addPackUrlMut.isPending}
                        onClick={() =>
                          addPackUrlMut.mutate({ packName: pack.name, targetUrl: packAddUrl.trim() })
                        }
                      >
                        <Plus size={12} /> {addPackUrlMut.isPending ? "正在添加…" : "加进此包"}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      </div>
      <div hidden={section !== "mine"}>
      {/* Active Sources List */}
      <div className="card">
        <div className="row-between" style={{ marginBottom: 14, flexWrap: "wrap", gap: 8 }}>
          <div className="section-title">
            <Radar size={16} /> 我的来源（{filtered.length}）
          </div>
          <div className="source-toolbar">
            <label className="source-search">
              <Search size={14} />
              <input
                className="input"
                type="search" name="source-filter"
                aria-label="搜索来源"
                placeholder="搜索名称 / 平台 / 类型"
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
              />
            </label>
            <button
              type="button"
              className="btn"
              disabled={healAllMut.isPending}
              onClick={() => {if(confirm("将备份数据，尝试修复并重新同步报错来源，还会清理不相关的来源。继续吗？"))healAllMut.mutate();}}
              title="自动备份并修复报错来源、清理非相关杂讯、恢复误隐藏机会并补齐研究方向分类"
            >
              <Wrench size={14} className={healAllMut.isPending ? "spin" : ""} />
              {healAllMut.isPending ? "自检修复中…" : "自检修复"}
            </button>
            <button
              type="button"
              className="btn primary"
              disabled={syncAllMut.isPending}
              onClick={() => syncAllMut.mutate()}
            >
              <RefreshCw size={14} className={syncAllMut.isPending ? "spin" : ""} />
              {syncAllMut.isPending ? "同步全部中…" : "同步全部"}
            </button>
          </div>
        </div>

        {syncAllMut.isPending && (
          <div className="live-progress-card fade-in" style={{ marginBottom: 12 }} role="status">
            <div className="row-between" style={{ gap: 8 }}>
              <span className="live-progress-title">
                <RefreshCw size={12} className="spin" />{" "}
                {liveSync?.label || "正在逐个同步全部启用来源…"}
              </span>
              <span className="live-progress-pct">
                {liveSync && liveSync.total > 0
                  ? `${liveSync.done}/${liveSync.total} (${liveSync.percent}%)`
                  : "连接中…"}
              </span>
            </div>
            <div className="live-progress-track">
              <div
                className={`live-progress-fill ${!liveSync?.total ? "indeterminate" : ""}`}
                style={{ width: liveSync?.total ? `${Math.max(6, liveSync.percent)}%` : "38%" }}
              />
            </div>
          </div>
        )}

        <div className="source-options">
          <select aria-label="来源方向" className="job-select" value={trackFilter} onChange={e=>setTrackFilter(e.target.value)}>
            {TRACK_OPTIONS.map(t=><option key={t.id} value={t.id}>{t.id==="all"?"全部方向":t.label} ({trackCounts[t.id]})</option>)}
          </select>
          {["全部","已启用","已暂停","需检查","暂无结果"].map(k=>
            <button key={k} className={"subtab-btn "+(scope===k?"active":"")} aria-pressed={scope===k} onClick={()=>setScope(k)}>{k}{k==="需检查" && " · "+sources.filter(s=>(trackFilter==="all" || s.tracks?.includes(trackFilter)) && (s.last_error || ["noisy","error"].includes(s.signal_health || ""))).length}</button>)}
        </div>
        {trackFilter !== "all" && <button className="source-link" onClick={() => setTrackFilter("all")}>当前类别 · {bulkScopeLabel} ×</button>}
        <details className="source-bulk-tools">
          <summary>批量管理 · {bulkScopeLabel} ({bulkScoped.length})</summary>
          <p className="muted">批量操作按类别生效，搜索词和状态筛选不缩小操作范围。</p>
        <div className="source-bulk-panel" role="group" aria-label="按类别批量管理来源">
          <div className="source-bulk-row">
            <span className="source-bulk-label">按类别</span>
            {TRACK_OPTIONS.map((track) => (
              <button
                key={track.id}
                type="button"
                className={`subtab-btn ${trackFilter === track.id ? "active" : ""}`}
                onClick={() => setTrackFilter(track.id)}
              >
                {track.label} ({trackCounts[track.id] ?? 0})
              </button>
            ))}
          </div>
          <div className="source-bulk-row">
            <span className="source-bulk-hint">
              {bulkScopeLabel} · {bulkScoped.length} 个来源（{bulkActiveCount} 启用 / {bulkPausedCount} 暂停）
            </span>
            <div className="source-bulk-actions">
              <button
                type="button"
                className="btn sm"
                disabled={bulkMut.isPending || bulkActiveCount === 0}
                onClick={() => bulkMut.mutate({ action: "pause", tracks: bulkTrackPayload })}
                title="暂停所选范围内所有启用来源（可随时重新启用，不删除数据）"
              >
                <PauseCircle size={13} /> {trackFilter === "all" ? "全部停用" : `停用${bulkScopeLabel}`}
              </button>
              <button
                type="button"
                className="btn sm"
                disabled={bulkMut.isPending || bulkPausedCount === 0}
                onClick={() => bulkMut.mutate({ action: "enable", tracks: bulkTrackPayload })}
                title="重新启用所选范围内处于暂停状态的来源"
              >
                <PlayCircle size={13} /> 启用已暂停
              </button>
              <button
                type="button"
                className="btn sm danger"
                disabled={bulkMut.isPending || bulkScoped.length === 0}
                onClick={() => {
                  if (
                    window.confirm(
                      `确定卸载${bulkScopeLabel}（${bulkScoped.length} 个来源）？\n将同时移除这些来源的关联机会记录；卸载前会自动备份数据库，可在设置中恢复备份。`,
                    )
                  ) {
                    bulkMut.mutate({ action: "uninstall", tracks: bulkTrackPayload });
                  }
                }}
                title="删除所选范围内全部来源及其关联机会（先自动备份）"
              >
                <Trash2 size={13} /> {trackFilter === "all" ? "全部卸载" : `卸载${bulkScopeLabel}`}
              </button>
            </div>
          </div>
        </div>
        </details>
        <details className="guide-line"><summary>如何添加、同步和修复来源？</summary>
          <ol><li>单个网站选「添加来源」。批量添加可选「初始组合」或「来源包」。</li>
          <li>点「同步」检查一个网站，或用「同步全部」更新启用的来源。没有新结果时，先核对官网和关键词。</li>
          <li>打开「需检查」，检查网址，再对单个来源诊断修复。「自检修复」会备份后批量调整数据。</li>
          <li>只想停止更新时选「暂停」。删除来源也会删除关联机会。</li></ol>
        </details>
        <div className="source-grid">
          {filtered.map((src) => {
            const active = src.enabled && ["ACTIVE", "PROBATION"].includes(src.lifecycle_status);
            return (
              <div className="source-card" key={src.slug}>
                <div className="source-card-head">
                  <div>
                    <div className="source-card-title">{src.name}</div>
                    <div className="muted source-card-sub">
                      {src.platform} · {SOURCE_TYPE_LABELS[src.source_type] || src.source_type}
                    </div>
                    {(src.tracks || []).length > 0 && (
                      <div className="source-track-row">
                        {(src.tracks || []).map((track) => (
                          <span key={track} className="source-track-chip">
                            {TRACK_LABEL[track] || track}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                  <span className={active ? (LIFECYCLE_CLASS[src.lifecycle_status] ?? "chip") : "chip warn"}>
                    {active ? (LIFECYCLE_LABEL[src.lifecycle_status] ?? src.lifecycle_status) : (src.lifecycle_status === "ARCHIVED" ? "归档" : "暂停")}
                  </span>
                </div>
                <div className="source-url" title={src.url}>
                  {src.url}
                </div>
                <div className="source-meta">
                  <span>有效 {src.doc_count} 条</span>
                  {(src.high_fit_count ?? 0) > 0 && <span>高匹配 {src.high_fit_count}</span>}
                  <span>同步 {formatTime(src.last_checked_at)}</span>
                  {src.signal_health && HEALTH_BADGE[src.signal_health] && (
                    <span className={HEALTH_BADGE[src.signal_health].cls} title={src.health_note}>
                      {HEALTH_BADGE[src.signal_health].label}
                    </span>
                  )}
                </div>
                {src.health_note && src.signal_health === "noisy" && (
                  <div className="source-health-tip">{src.health_note}</div>
                )}
                {editingSlug === src.slug && (
                  <div className="inline-edit-box fade-in">
                    <input
                      className="input"
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      placeholder="来源名称"
                    />
                    <input
                      className="input"
                      value={editPlatform}
                      onChange={(e) => setEditPlatform(e.target.value)}
                      placeholder="平台简称"
                    />
                    <input
                      className="input"
                      value={editUrl}
                      onChange={(e) => setEditUrl(e.target.value)}
                      placeholder="网址"
                    />
                    <input className="input" aria-label="包含关键词" value={editInclude} placeholder="包含任一关键词，用逗号分隔" onChange={e=>setEditInclude(e.target.value)}/>
                    <input className="input" aria-label="排除关键词" value={editExclude} placeholder="排除关键词，用逗号分隔" onChange={e=>setEditExclude(e.target.value)}/>
                    <div style={{ display: "flex", gap: 6, justifyContent: "flex-end" }}>
                      <button type="button" className="btn sm" onClick={() => setEditingSlug(null)}>
                        取消
                      </button>
                      <button
                        type="button"
                        className="btn sm primary"
                        disabled={editMut.isPending}
                        onClick={() => editMut.mutate(src.slug)}
                      >
                        保存修改
                      </button>
                    </div>
                  </div>
                )}
                {src.last_error && (
                  <div className="source-error">
                    <div>{src.last_error}</div>
                    <div style={{ display: "flex", gap: 6, marginTop: 7, flexWrap: "wrap" }}>
                      <button
                        type="button"
                        className="btn sm primary"
                        disabled={repairSourceMut.isPending}
                        onClick={() => repairSourceMut.mutate({ slug: src.slug, fallback: false })}
                      >
                        <Wrench size={11} /> 诊断修复
                      </button>
                      <button
                        type="button"
                        className="btn sm"
                        disabled={repairSourceMut.isPending}
                        onClick={() => repairSourceMut.mutate({ slug: src.slug, fallback: true })}
                      >
                        <ExternalLink size={11} /> 降级为外链并暂停
                      </button>
                    </div>
                  </div>
                )}
                {editingSlug !== src.slug && (
                  <div className="source-actions">
                    {src.source_type !== "manual_clip" && (
                      <button
                        type="button"
                        className="btn sm"
                        disabled={syncOneMut.isPending}
                        onClick={() => syncOneMut.mutate(src)}
                      >
                        <RefreshCw size={13} /> 同步
                      </button>
                    )}
                    {!src.last_error && (src.signal_health === "noisy" || src.signal_health === "empty") && (
                      <button
                        type="button"
                        className="btn sm"
                        disabled={repairSourceMut.isPending}
                        onClick={() => repairSourceMut.mutate({ slug: src.slug, fallback: false })}
                        title="同步最新净化配置、清理旧杂讯并重新抓取"
                      >
                        <Wrench size={12} /> 净化修复
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn sm"
                      onClick={() => {
                        setEditingSlug(src.slug);
                        setEditName(src.name);
                        setEditPlatform(src.platform);
                        setEditUrl(src.url);
                        setEditInclude(asText(src.config?.include_keywords));
                        setEditExclude(asText(src.config?.exclude_keywords));
                      }}
                    >
                      <Pencil size={12} /> 编辑
                    </button>
                    <button
                      type="button"
                      className="btn sm"
                      disabled={toggleMut.isPending}
                      onClick={() => toggleMut.mutate(src)}
                    >
                      {active ? <PauseCircle size={13} /> : <PlayCircle size={13} />}
                      {active ? "暂停" : "启用"}
                    </button>
                    <button
                      type="button"
                      className="btn sm danger"
                      disabled={deleteMut.isPending}
                      onClick={() => {
                        if (window.confirm(`删除来源「${src.name}」及其 ${src.doc_count} 条机会记录？`)) {
                          deleteMut.mutate(src);
                        }
                      }}
                    >
                      <Trash2 size={13} /> 删除
                    </button>
                  </div>
                )}
              </div>
            );
          })}
          {!sourcesQ.isLoading && filtered.length === 0 && (
            <div className="muted">{sources.length?"没有匹配的来源。":"从「初始组合」选择方向，或在「添加来源」粘贴网址。"}</div>
          )}
        </div>
      </div>
      </div>
    </div>
  );
}
