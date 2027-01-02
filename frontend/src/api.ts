import type {
  BriefingArticle,
  AdvisorDigest,
  AssistantChatResponse,
  AssistantMessage,
  BriefingResponse,
  BriefingScriptResponse,
  BundleMatrixResponse,
  BundleRegionCreatePayload,
  BundleRegionUpdatePayload,
  ClipResponse,
  ComposeBundleResponse,
  DailyReportItem,
  DeepEnrichResponse,
  DiscoverResponse,
  EnrichResponse,
  ExternalLink,
  IntegrationsInfoResponse,
  LLMSettingsPublic,
  MobileNetworkBundle,
  MobileSessionInfo,
  LLMTestResponse,
  NotifySettingsPublic,
  PreferenceMemory,
  ProbeResponse,
  RadarProfile,
  RecipeImportResponse,
  RemoteModelsResponse,
  SettingsResponse,
  SmartSearchResponse,
  SourceItem,
  SourcePackItem,
  SourceRepairResponse,
  StarterBundleItem,
  SystemHealResponse,
  SystemHealthResponse,
  TasksProgressResponse,
  VoiceSettingsPublic,
} from "./types";

const API_BASE = "";

async function req<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      Accept: "application/json",
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(options.headers ?? {}),
    },
  });
  if (!res.ok) {
    let detail = "";
    try {
      const data = await res.json();
      detail = data?.detail ? String(data.detail) : "";
    } catch {
      /* ignore */
    }
    throw new Error(detail || `请求失败（${res.status}）`);
  }
  return res.json() as Promise<T>;
}

function normalizeCategory(a: BriefingArticle) {
  const o = a.opportunity;
  if (!o) return;
  const label = a.card?.stage || (o.category === "phd" ? "博士" : o.category === "master" ? "硕士" : o.category === "job" ? "岗位" : null);
  if (label) a.label = o.category_label = label;
}

export type RadarEvent = {id:string;at:string;members:{id:number;at:string;separated:boolean;history:{source:string;url:string;title:string;at:string;deadline:string;funding:string}[]}[]};
export type HostInfo = {copy_stable?:boolean;stable:boolean;version:string;platform?:string;port:number;build:string;paused:boolean;addresses:string[];lan:string;close_exits:boolean};
export type DesktopUpdateCheck = {
  ok: boolean;
  has_update: boolean;
  current_version: string;
  latest_version?: string;
  tag?: string;
  channel: "stable" | "beta";
  platform: string;
  verified: boolean;
  can_install: boolean;
  release_url: string;
  notes?: string;
  verification_error?: string;
  message: string;
  asset?: { filename: string; url: string; sha256: string; size: number };
  manifest?: Record<string, unknown>;
};
export type DesktopUpdateDownload = {
  ok: boolean;
  path: string;
  filename: string;
  version: string;
  sha256: string;
  size: number;
};
export type DesktopUpdateInstall = {
  ok: boolean;
  from_version: string;
  to_version: string;
  filename: string;
  sha256: string;
  backup: string;
  launched_at: string;
};

export const api = {
  host: (options?:Partial<HostInfo>)=>req<HostInfo>("/api/v1/desktop",options?{method:"POST",body:JSON.stringify(options)}:{}),
  checkDesktopUpdate: (channel: "stable" | "beta") =>
    req<DesktopUpdateCheck>("/api/v1/desktop/update/check", { method: "POST", body: JSON.stringify({ channel }) }),
  downloadDesktopUpdate: (manifest: Record<string, unknown>, channel: "stable" | "beta") =>
    req<DesktopUpdateDownload>("/api/v1/desktop/update/download", { method: "POST", body: JSON.stringify({ manifest, channel }) }),
  installDesktopUpdate: (filename: string) =>
    req<DesktopUpdateInstall>("/api/v1/desktop/update/install", { method: "POST", body: JSON.stringify({ filename, confirm: true }) }),
  syncState:()=>req<{last:string;tasks:TasksProgressResponse;failed:string[];inserted:number;updated:number;paused:boolean}>("/api/v1/sync/state"),
  retryFailed:()=>req("/api/v1/opportunities/refresh?background=true&failed_only=true",{method:"POST"}),
  events:(split?:number)=>req<RadarEvent[]>("/api/v1/events/preview"+(split?"?split="+split:""),{method:"POST"}),
  assign:(id:number,track:string)=>req("/api/v1/radar/"+id+"/"+track,{method:"PUT"}),
  applications: async () => {
    const result = await req<{items: (BriefingArticle & {paused: boolean})[]}>("/api/v1/applications");
    result.items.forEach(normalizeCategory);
    return result;
  },
  briefing: async () => {
    const result = await req<BriefingResponse>("/api/v1/briefing");
    result.opportunities?.forEach(normalizeCategory);
    return result;
  },
  settings: () => req<SettingsResponse>("/api/v1/settings"),
  updateProfile: (payload: Partial<RadarProfile>) =>
    req<RadarProfile>("/api/v1/settings/profile", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  semanticStatus: () => req<{mode:"off"|"local"|"cloud";has_key:boolean;stored_key:boolean;local_available:boolean;state:string}>("/api/v1/settings/semantic"),
  testSemantic: (api_key:string) => req("/api/v1/settings/semantic/test",{
    method:"POST",body:JSON.stringify({mode:"cloud",api_key}),
  }),
  saveSemantic: (mode:string,api_key?:string,clear=false) => req("/api/v1/settings/semantic",{
    method:"PUT",body:JSON.stringify({mode,api_key,clear}),
  }),
  updateLLM: (payload: {
    provider?: string;
    base_url?: string;
    model?: string;
    api_key?: string;
    clear_api_key?: boolean;
    auto_enrich_on_sync?: boolean;
    daily_enrich_limit?: number;
  }) =>
    req<LLMSettingsPublic>("/api/v1/settings/llm", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  testLLM: (payload: { provider?: string; base_url?: string; model?: string; api_key?: string }) =>
    req<LLMTestResponse>("/api/v1/settings/llm/test", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listLLMModels: (payload: { provider?: string; base_url?: string; api_key?: string }) =>
    req<RemoteModelsResponse>("/api/v1/settings/llm/models", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateVoice: (payload: {
    provider?: string;
    base_url?: string;
    api_key?: string;
    clear_api_key?: boolean;
    tts_model?: string;
    tts_voice?: string;
    asr_model?: string;
    speed?: number;
  }) =>
    req<VoiceSettingsPublic>("/api/v1/settings/voice", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  speakTTS: async (payload: { text: string; voice?: string; speed?: number }): Promise<Blob> => {
    const res = await fetch(`${API_BASE}/api/v1/voice/tts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      let detail = "";
      try {
        const d = await res.json();
        detail = d?.detail ? String(d.detail) : "";
      } catch {
        /* ignore */
      }
      throw new Error(detail || `语音合成失败（${res.status}）`);
    }
    return res.blob();
  },
  transcribeASR: (payload: { audio_base64: string; filename?: string; mime_type?: string }) =>
    req<{ ok: boolean; text: string; model: string }>("/api/v1/voice/asr", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateNotify: (payload: {
    channel?: string;
    webhook_url?: string;
    telegram_bot_token?: string;
    telegram_chat_id?: string;
    smtp_host?: string;
    smtp_port?: number;
    smtp_user?: string;
    smtp_password?: string;
    email_to?: string;
    clear_secret?: boolean;
    urgent_days?: number;
    min_match_score?: number;
    include_hot_only?: boolean;
    autopilot_enabled?: boolean;
    autopilot_time?: string;
    autopilot_sync?: boolean;
    autopilot_enrich?: boolean;
    autopilot_push?: boolean;
  }) =>
    req<NotifySettingsPublic>("/api/v1/settings/notify", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  testNotify: (payload: {
    channel?: string;
    webhook_url?: string;
    telegram_bot_token?: string;
    telegram_chat_id?: string;
    smtp_host?: string;
    smtp_port?: number;
    smtp_user?: string;
    smtp_password?: string;
    email_to?: string;
  }) =>
    req<{ ok: boolean; message: string }>("/api/v1/notify/test", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  sendNotifyDigest: () =>
    req<{ ok: boolean; message: string; urgent_count: number; pushed_count: number }>(
      "/api/v1/notify/digest",
      { method: "POST" },
    ),
  dailyReports: () =>
    req<{ latest: DailyReportItem | null; history: DailyReportItem[] }>("/api/v1/reports/daily"),
  generateDailyReport: (payload: { use_llm?: boolean; push?: boolean } = {}) =>
    req<DailyReportItem>("/api/v1/reports/daily/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  runAutopilot: () =>
    req<{ ok: boolean; summary: string; report_id: string; pushed: boolean; message: string }>(
      "/api/v1/autopilot/run",
      { method: "POST" },
    ),
  integrationsInfo: () => req<IntegrationsInfoResponse>("/api/v1/integrations/info"),
  seedDemo: () =>
    req<{ ok: boolean; inserted: number; total_demo: number; message: string }>(
      "/api/v1/demo/seed",
      { method: "POST" },
    ),
  systemHealth: () => req<SystemHealthResponse>("/api/v1/system/health"),
  tasksProgress: () => req<TasksProgressResponse>("/api/v1/tasks/progress"),
  systemBackup: (tag = "manual") =>
    req<{ ok: boolean; filename: string; size_kb?: number; message: string }>(
      "/api/v1/system/backup",
      { method: "POST", body: JSON.stringify({ tag }) },
    ),
  systemRepair: (payload: { remove_offtopic_sources?: boolean; resync_errored?: boolean } = {}) =>
    req<SystemHealResponse>("/api/v1/system/repair", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  systemRestore: (filename: string) =>
    req<{ ok: boolean; restored: string; safety_backup: string; message: string }>(
      "/api/v1/system/restore",
      { method: "POST", body: JSON.stringify({ filename }) },
    ),
  systemReset: (payload: {
    scope: "clean_noise" | "reset_opportunities" | "factory_reset";
    preserve_secrets?: boolean;
  }) =>
    req<{ ok: boolean; scope: string; backup: string; message: string }>(
      "/api/v1/system/reset",
      { method: "POST", body: JSON.stringify(payload) },
    ),
  repairSource: (slug: string, fallbackToExternal = false) =>
    req<SourceRepairResponse>(`/api/v1/sources/${encodeURIComponent(slug)}/repair`, {
      method: "POST",
      body: JSON.stringify({ fallback_to_external: fallbackToExternal }),
    }),
  enrichOpportunities: (payload: { limit?: number; force?: boolean } = {}) =>
    req<EnrichResponse>("/api/v1/opportunities/enrich", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deepEnrichBatch: (payload: { limit?: number; force?: boolean } = {}) =>
    req<DeepEnrichResponse>("/api/v1/opportunities/deep-enrich", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deepEnrichOne: (id: number, force = true) =>
    req<DeepEnrichResponse>(`/api/v1/opportunities/${id}/deep-enrich?force=${force ? "true" : "false"}`, {
      method: "POST",
    }),
  recomputeHeat: (payload: { auto_deep_crawl_hot?: boolean; deep_crawl_limit?: number } = {}) =>
    req<{
      ok: boolean;
      total: number;
      hot_count: number;
      warm_count: number;
      cold_count: number;
      escalated_deep_crawled: number;
      message: string;
    }>("/api/v1/opportunities/heat/recompute", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getMemory: () => req<PreferenceMemory>("/api/v1/memory"),
  updateMemory: (payload: {
    assistant_notes?: string[];
    add_note?: string;
    liked_keywords?: string[];
    disliked_keywords?: string[];
    reset?: boolean;
  }) =>
    req<PreferenceMemory>("/api/v1/memory", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  rebuildMemory: () => req<PreferenceMemory>("/api/v1/memory/rebuild", { method: "POST" }),
  archiveExpired: () =>
    req<{ ok: boolean; archived: number; remaining_expired: number; message: string }>(
      "/api/v1/memory/archive-expired",
      { method: "POST" },
    ),
  assistantHistory: () => req<{ messages: AssistantMessage[] }>("/api/v1/assistant/history"),
  clearAssistantHistory: () => req<{ ok: boolean }>("/api/v1/assistant/history", { method: "DELETE" }),
  assistantChat: (payload: { message: string; focused_opportunity_id?: number | null }) =>
    req<AssistantChatResponse>("/api/v1/assistant/chat", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  assistantBriefingScript: () =>
    req<BriefingScriptResponse>("/api/v1/assistant/briefing-script", { method: "POST" }),
  localSearch: (query: string, pool_ids: number[], signal: AbortSignal) =>
    req<{ matched_ids: number[]; exact: boolean; engine: string; semantic: boolean; semantic_ids: number[]; missing?: Record<string,string[]> }>("/api/v1/search/local", {
      method: "POST", signal, body: JSON.stringify({ query, pool_ids }),
    }),
  smartSearch: (payload: { query: string; pool_ids?:number[]; use_llm?: boolean; limit?: number }) =>
    req<SmartSearchResponse>("/api/v1/search/smart", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  dedupeOpportunities: () =>
    req<{ merged: number }>("/api/v1/opportunities/dedupe", { method: "POST" }),
  refreshOpportunities: () =>
    req<{
      status: string;
      started?: boolean;
      message?: string;
      fetched?: number;
      inserted?: number;
      updated?: number;
      deduped?: number;
      enriched?: number;
      enrich_status?: string;
    }>("/api/v1/opportunities/refresh?background=true", { method: "POST" }),
  updateOpportunityStatus: (
    id: number,
    payload: { user_status?: string; user_note?: string },
  ) =>
    req<{ ok: boolean; id: number; user_status: string; user_note: string }>(
      `/api/v1/opportunities/${id}/status`,
      { method: "PATCH", body: JSON.stringify(payload) },
    ),
  checkAutoSync: () =>
    req<{ ran: boolean; fetched?: number; inserted?: number; enriched?: number; reason?: string }>(
      "/api/v1/sync/check-auto",
      { method: "POST" },
    ),
  recordFeedback: (payload: { event_type: string; target_type?: string; target_id: string }) =>
    req<{ ok: boolean }>("/api/v1/events", {
      method: "POST",
      body: JSON.stringify({ target_type: "document", ...payload }),
    }),
  externalLinks: () => req<ExternalLink[]>("/api/v1/external-links"),
  sources: () => req<SourceItem[]>("/api/v1/sources"),
  createSource: (payload: {
    slug: string;
    name: string;
    platform?: string;
    source_type: string;
    url: string;
    topic_tags?: string[];
    config?: Record<string, unknown>;
    lifecycle_status?: string;
  }) =>
    req<SourceItem>("/api/v1/sources", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateSource: (
    slug: string,
    payload: {
      name?: string;
      platform?: string;
      url?: string;
      enabled?: boolean;
      lifecycle_status?: string;
      config?: Record<string, unknown>;
    },
  ) =>
    req<SourceItem>(`/api/v1/sources/${encodeURIComponent(slug)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteSource: (slug: string) =>
    req<{ deleted: string }>(`/api/v1/sources/${encodeURIComponent(slug)}`, { method: "DELETE" }),
  bulkSources: (payload: {
    action: "pause" | "enable" | "uninstall";
    tracks?: string[];
    slugs?: string[];
  }) =>
    req<{
      ok: boolean;
      action: string;
      affected: number;
      deleted: string[];
      backup: string | null;
      message: string;
    }>("/api/v1/sources/bulk", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  probeSource: (url: string, preferMode: "auto" | "web_list" | "page_watch" | "pi_watch" = "auto") =>
    req<ProbeResponse>("/api/v1/sources/probe", {
      method: "POST",
      body: JSON.stringify({ url, prefer_mode: preferMode }),
    }),
  discoverSources: (goal: string, regionMode?: string) =>
    req<DiscoverResponse>("/api/v1/sources/discover", {
      method: "POST",
      body: JSON.stringify({ goal, ...(regionMode ? { region_mode: regionMode } : {}) }),
    }),
  createSourcesBatch: (items: Array<{
    slug: string;
    name: string;
    platform?: string;
    source_type: string;
    url: string;
    topic_tags?: string[];
    config?: Record<string, unknown>;
  }>) =>
    req<{ created: number; updated: number; total: number }>("/api/v1/sources/batch", {
      method: "POST",
      body: JSON.stringify({ items }),
    }),
  clipOpportunity: (payload: { url?: string; raw_text?: string; category_hint?: string }) =>
    req<ClipResponse>("/api/v1/opportunities/clip", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  addExternalLink: (payload: { name: string; platform?: string; url: string; note?: string; badge?: string }) =>
    req<ExternalLink[]>("/api/v1/external-links", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteExternalLink: (url: string) =>
    req<ExternalLink[]>(`/api/v1/external-links?url=${encodeURIComponent(url)}`, {
      method: "DELETE",
    }),
  exportRecipe: () => req<{ yaml: string }>("/api/v1/recipe/export"),
  importRecipe: (payload: { yaml_text: string; apply_profile?: boolean; replace_sources?: boolean }) =>
    req<RecipeImportResponse>("/api/v1/recipe/import", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  syncSource: (slug: string) =>
    req<{
      slug: string;
      status: string;
      fetched: number;
      inserted: number;
      updated: number;
      deduped?: number;
      error: string | null;
    }>(`/api/v1/sources/${encodeURIComponent(slug)}/sync`, { method: "POST" }),
  syncAll: () =>
    req<{ fetched: number; inserted: number; updated: number; deduped?: number; failed: number; results: { slug: string; status: string }[] }>(
      "/api/v1/sync",
      { method: "POST" },
    ),
  refreshAdvisor: () =>
    req<AdvisorDigest>("/api/v1/opportunities/advisor/refresh", { method: "POST" }),
  starterBundles: () => req<StarterBundleItem[]>("/api/v1/starter-bundles"),
  starterBundleMatrix: () => req<BundleMatrixResponse>("/api/v1/starter-bundles/matrix"),
  composeStarterBundle: (payload: {
    selected_slugs?: string[];
    regions: string[];
    tracks?: string[];
    include_global_hubs?: boolean;
    apply_profile?: boolean;
    replace_existing?: boolean;
    dry_run?: boolean;
  }) =>
    req<ComposeBundleResponse>("/api/v1/starter-bundles/compose", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  applyStarterBundle: (
    bundleId: string,
    payload: { tracks?: string[]; include_global_hubs?: boolean; apply_profile?: boolean; replace_existing?: boolean } = {},
  ) =>
    req<ComposeBundleResponse & { bundle_id: string; title: string }>(
      `/api/v1/starter-bundles/${encodeURIComponent(bundleId)}/apply`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
    ),
  applyBundleSelection: (payload: {
    source_slugs: string[];
    regions: string[];
    topics: string[];
    apply_profile?: boolean;
    replace_existing?: boolean;
  }) =>
    req<ComposeBundleResponse>("/api/v1/starter-bundles/apply-selection", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  createBundleRegion: (payload: BundleRegionCreatePayload) =>
    req<{ ok: boolean; region_id: string }>("/api/v1/starter-bundles/regions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateBundleRegion: (regionId: string, payload: BundleRegionUpdatePayload) =>
    req<{ ok: boolean; region_id: string; deleted?: boolean }>(
      `/api/v1/starter-bundles/regions/${encodeURIComponent(regionId)}`,
      {
        method: "PUT",
        body: JSON.stringify(payload),
      },
    ),
  deleteBundleRegion: (regionId: string) =>
    req<{ ok: boolean; region_id: string; deleted?: boolean }>(
      `/api/v1/starter-bundles/regions/${encodeURIComponent(regionId)}`,
      { method: "DELETE" },
    ),
  resetBundleCustomizations: () =>
    req<{ ok: boolean }>("/api/v1/starter-bundles/customizations/reset", { method: "POST" }),
  sourcePacks: () => req<SourcePackItem[]>("/api/v1/source-packs"),
  createSourcePack: (payload: {
    name: string;
    title: string;
    description?: string;
    include_active_sources?: boolean;
  }) =>
    req<Record<string, unknown>>("/api/v1/source-packs", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  uninstallSourcePack: (name: string) =>
    req<{ pack_name: string; removed_sources: number }>(
      `/api/v1/source-packs/${encodeURIComponent(name)}/uninstall`,
      { method: "POST" },
    ),
  deleteSourcePack: (name: string) =>
    req<{ deleted_pack: string; removed_sources: number }>(
      `/api/v1/source-packs/${encodeURIComponent(name)}`,
      { method: "DELETE" },
    ),
  addSourceToPack: (
    packName: string,
    payload: {
      slug: string;
      name: string;
      platform?: string;
      source_type: string;
      url: string;
      topic_tags?: string[];
      config?: Record<string, unknown>;
    },
  ) =>
    req<{ pack_name: string; slug: string; sources_count: number; synced_db?: boolean }>(
      `/api/v1/source-packs/${encodeURIComponent(packName)}/sources`,
      { method: "POST", body: JSON.stringify(payload) },
    ),
  removeSourceFromPack: (packName: string, slug: string) =>
    req<{ pack_name: string; removed_slug: string; sources_count: number }>(
      `/api/v1/source-packs/${encodeURIComponent(packName)}/sources/${encodeURIComponent(slug)}`,
      { method: "DELETE" },
    ),
  applySourcePack: (name: string, status = "ACTIVE") =>
    req<{ created: number; updated: number; total: number }>(
      `/api/v1/source-packs/${encodeURIComponent(name)}/apply`,
      { method: "POST", body: JSON.stringify({ lifecycle_status: status }) },
    ),
  mobileSession: () => req<MobileSessionInfo>("/api/v1/mobile/session"),
  mobileUnlock: (payload: { pin?: string; ticket?: string }) =>
    req<{ ok: boolean; message: string; authenticated: boolean }>("/api/v1/mobile/unlock", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  mobileLogout: () => req<{ ok: boolean }>("/api/v1/mobile/logout", { method: "POST" }),
  mobileNetwork: (pair = false) =>
    req<MobileNetworkBundle>(`/api/v1/mobile/network${pair ? "?pair=true" : ""}`),
  updateMobileSettings: (payload: {
    remote_mode?: "readonly" | "pin_required" | "local_only";
    pin?: string;
    clear_pin?: boolean;
    allow_remote_admin?: boolean;
    auto_export_snapshot?: boolean;
    snapshot_include_status?: boolean;
    custom_public_url?: string;
  }) =>
    req<MobileNetworkBundle>("/api/v1/mobile/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  exportMobileSite: () =>
    req<{ out_dir: string; index_html: string; snapshot_json: string; count: number; generated_at: string }>(
      "/api/v1/mobile/export-site",
      { method: "POST" },
    ),
};
