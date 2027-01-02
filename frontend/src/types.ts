export type UserOpportunityStatus = "new" | "saved" | "preparing" | "applied" | "hidden";

export type EmploymentKind = "internship" | "recruitment" | "venture" | "project" | "other";

export interface EmploymentInfo {
  kind: EmploymentKind | string;
  kind_label?: string;
  salary?: string;
  treatment?: string;
  benefits?: string;
  work_hours?: string;
  duration?: string;
  work_mode?: string;
}

export interface OpportunityInfo {
  category: string;
  category_label: string;
  subfield?: string;
  subfield_label?: string;
  zh_title: string;
  institution: string;
  location: string;
  deadline: string;
  source_checked_at?: string | null;
  source_failed?: boolean;
  recent_change?: { at: string; lines: string[] } | null;
  funding: string;
  funding_tier?: "full" | "partial" | "salary" | "travel" | "self_funded" | "unknown" | string;
  eligibility: string;
  zh_oneliner: string;
  action_checklist: string[];
  apply_url: string;
  platform?: string;
  also_platforms?: string[];
  stage_tags?: string[];
  red_flags?: string[];
  fit_label?: "high" | "medium" | "low" | "irrelevant" | string;
  fit_reason?: string;
  evidence_quote?: string;
  employment?: EmploymentInfo;
  is_enriched?: boolean;
  detail_fetched?: boolean;
  detail_chars?: number;
  heat_score?: number;
  heat_tier?: "L3_hot" | "L2_warm" | "L1_cold" | string;
  signal_count?: number;
  heat_reasons?: string[];
  user_status?: UserOpportunityStatus;
  user_note?: string;
  is_china?: boolean;
  fit_score?: number;
  match_score?: number;
  match_reasons?: string[];
}

export interface BriefingArticle {
  missing?: string[];
  card?: {
    categories?: string[]; stage?: string; org?: string; place?: string; pay?: string;
    aid?: string; aid_label?: string; condition?: string; event?: string;
    department?: string; directory?: boolean;
    headline?:string; headline_kind?:string; headline_keywords?:string[]; title?:string; intro?:string; title_kind?:string; intro_kind?:string; kind:string; excerpt:string; location:string; eligibility:string; funding:string; salary:string; mode:string };
  track?: "employment" | "research" | "pending" | "";
  track_reason?:string;
  id: number;
  title: string;
  url: string;
  source: string;
  score: number | null;
  reason: string | null;
  summary: string | null;
  tags: string[];
  type: string;
  subfield?: string;
  subfield_label?: string;
  published_at: string | null;
  label?: string;
  zh_title?: string;
  zh_oneliner?: string;
  zh_takeaways?: string[];
  heat_score?: number;
  heat_tier?: "L3_hot" | "L2_warm" | "L1_cold" | string;
  signal_count?: number;
  heat_reasons?: string[];
  rank?: number;
  match_score?: number;
  match_reasons?: string[];
  platform?: string;
  also_platforms?: string[];
  user_status?: UserOpportunityStatus;
  user_note?: string;
  opportunity?: OpportunityInfo;
}

export interface RadarProfile {
  radar_name: string;
  radar_subtitle: string;
  focus_topic: string;
  region_mode: "global" | "overseas_only" | "china_only";
  exclude_regions: string[];
  user_stage: "any" | "undergrad" | "gap_bachelor" | "master" | "phd" | "postdoc" | "professional";
  preferences_note: string;
  wizard_completed?: boolean;
  auto_sync_hours?: number;
  target_funding?: "any" | "funded_only" | "full_only";
  must_keywords?: string[];
  exclude_keywords?: string[];
  background_brief?: string;
  share_personal_context?: boolean;
  rsshub_base_url?: string;
}

export interface LLMProviderMeta {
  label: string;
  group?: "china" | "global" | string;
  tagline?: string;
  base_url: string;
  default_model: string;
  models?: string[];
  get_key_url?: string;
  key_optional?: boolean;
}

export interface LLMSettingsPublic {
  provider: string;
  base_url: string;
  model: string;
  has_api_key: boolean;
  api_key_masked: string;
  key_source: "db" | "env" | "local" | "none" | string;
  auto_enrich_on_sync: boolean;
  daily_enrich_limit: number;
  daily_enriched_count: number;
  providers: Record<string, LLMProviderMeta>;
}

export interface VoicePresetMeta {
  label: string;
  tagline: string;
  base_url: string;
  tts_model: string;
  asr_model: string;
  get_key_url: string;
  voices: Array<{ id: string; label: string }>;
}

export interface VoiceSettingsPublic {
  provider: "siliconflow" | "browser" | "openai" | string;
  base_url: string;
  tts_model: string;
  tts_voice: string;
  asr_model: string;
  speed: number;
  has_cloud_voice: boolean;
  api_key_masked: string;
  key_source: string;
  presets: Record<string, VoicePresetMeta>;
}

export interface NotifyChannelMeta {
  label: string;
  group?: string;
  desc: string;
}

export interface NotifySettingsPublic {
  channel: string;
  configured: boolean;
  webhook_url_masked: string;
  has_webhook_url: boolean;
  telegram_token_masked: string;
  has_telegram_token: boolean;
  telegram_chat_id: string;
  smtp_host?: string;
  smtp_port?: number;
  smtp_user?: string;
  smtp_password_masked?: string;
  has_smtp_password?: boolean;
  email_to?: string;
  urgent_days: number;
  min_match_score: number;
  include_hot_only: boolean;
  autopilot_enabled?: boolean;
  autopilot_time?: string;
  autopilot_sync?: boolean;
  autopilot_enrich?: boolean;
  autopilot_push?: boolean;
  last_autopilot_date?: string;
  last_attempt_date?: string;
  last_autopilot_summary?: string;
  last_sent_at: string;
  last_status: string;
  channels: Record<string, NotifyChannelMeta>;
}

export interface DailyReportPick {
  id: number;
  title: string;
  institution: string;
  location: string;
  subfield?: string;
  subfield_label?: string;
  funding: string;
  deadline: string;
  days_left: number | null;
  match_score: number;
  heat_score: number;
  heat_tier: string;
  why?: string;
  url: string;
}

export interface DailyReportSourceRec {
  slug: string;
  name: string;
  platform: string;
  source_type: string;
  url: string;
  pack_name: string;
  pack_title: string;
  config: Record<string, unknown>;
  reason: string;
}

export interface DailyReportItem {
  id: string;
  date: string;
  mode: "ai" | "heuristic" | string;
  headline: string;
  summary: string;
  stats: {
    total: number;
    full_funded: number;
    hot: number;
    urgent: number;
    by_subfield: Record<string, number>;
  };
  top_picks: DailyReportPick[];
  urgent_items: DailyReportPick[];
  source_audit: {
    total_active: number;
    healthy: number;
    errored: number;
    empty: number;
    top_performers: Array<{ slug: string; name: string; platform: string; valid: number; high_fit: number; hot: number }>;
    needs_attention: Array<{ slug: string; name: string; issue: string }>;
  };
  recommended_sources: DailyReportSourceRec[];
  markdown: string;
  generated_at: string;
  push_result?: { ok: boolean; message: string } | null;
}

export interface IntegrationsInfoResponse {
  base_url: string;
  rss: {
    opportunities_url: string;
    opportunities_filtered_example: string;
    daily_reports_url: string;
    calendar_ics_url: string;
  };
  rest_api: {
    openapi_docs_url: string;
    briefing_url: string;
    daily_report_url: string;
    health_url: string;
  };
  mcp: {
    command: string;
    config_json: Record<string, unknown>;
    tools: string[];
  };
  agent_skill: {
    skill_path: string;
    ai_install_guide: string;
    ai_deploy_prompt: string;
  };
  cli_examples: string[];
}

export interface PreferenceMemory {
  liked_keywords: string[];
  disliked_keywords: string[];
  preferred_regions: string[];
  preferred_platforms: string[];
  assistant_notes: string[];
  tracked_count: number;
  hidden_count: number;
  expired_count: number;
  updated_at: string;
}

export interface AssistantCitation {
  id: number;
  title: string;
  institution: string;
  deadline: string;
  match_score: number;
}

export interface AssistantAction {
  type: "filter_board" | "discover_sources" | "save_opportunity" | string;
  label: string;
  query?: string;
  goal?: string;
  opportunity_id?: number;
}

export interface AssistantMessage {
  role: "user" | "assistant";
  content: string;
  citations?: AssistantCitation[];
  actions?: AssistantAction[];
  voice_script?: string;
  memory_suggestion?: string;
  at?: string;
}

export interface AssistantChatResponse {
  ok: boolean;
  mode: "ai" | "local_fallback" | string;
  reply: string;
  citations: AssistantCitation[];
  actions?: AssistantAction[];
  voice_script: string;
  memory_suggestion: string;
}

export interface SmartSearchResponse {
  ok: boolean;
  mode: "ai_semantic" | "hybrid_local" | "empty" | string;
  query: string;
  cleaned_query: string;
  interpreted_tags?: string[];
  matched_ids: number[];
  reasons_by_id: Record<string, string>;
  summary: string;
  cross_region_count: number;
  suggest_discover_goal: string;
}

export interface BriefingScriptResponse {
  ok: boolean;
  mode: string;
  script: string;
  top_ids: number[];
}

export interface RemoteModelsResponse {
  ok: boolean;
  models: string[];
  total?: number;
  message: string;
}

export interface DeepEnrichResponse {
  ok: boolean;
  id?: number;
  detail_fetched?: boolean;
  detail_chars?: number;
  crawled?: number;
  failed?: number;
  enriched: number;
  message: string;
}

export interface SettingsResponse {
  profile: RadarProfile;
  llm: LLMSettingsPublic;
  voice?: VoiceSettingsPublic;
  notify?: NotifySettingsPublic;
  memory?: PreferenceMemory;
  categories: Array<{ key: string; label: string }>;
  pending_enrichment: number;
}

export interface LLMTestResponse {
  ok: boolean;
  model: string;
  latency_ms: number;
  message: string;
}

export interface EnrichResponse {
  status: string;
  enriched: number;
  skipped_cached: number;
  region_filtered: number;
  remaining: number;
  message: string;
  errors?: string[];
}

export interface BriefingResponse {
  domain_slug?: string;
  domain_name?: string;
  is_opportunity_mode?: boolean;
  profile?: RadarProfile;
  llm?: LLMSettingsPublic;
  voice?: VoiceSettingsPublic;
  notify?: NotifySettingsPublic;
  memory?: PreferenceMemory;
  heat_summary?: { hot: number; warm: number; cold: number };
  pending_enrichment?: number;
  advisor?: AdvisorDigest;
  opportunities: BriefingArticle[];
  total: number;
  generated_at: string;
  categories: Array<{ key: string; label: string }>;
  subfields?: SubfieldDef[];
  external_links: ExternalLink[];
}

export interface SubfieldDef {
  key: string;
  code: string;
  label: string;
  domain: string;
  desc: string;
}

export interface BackupSnapshot {
  filename: string;
  size_kb: number;
  created_at: string;
}

export interface TaskProgressItem {
  running: boolean;
  done: number;
  total: number;
  label: string;
  percent: number;
  updated_at: string;
}

export interface TasksProgressResponse {
  sync: TaskProgressItem;
  enrich: TaskProgressItem;
  refresh?: TaskProgressItem;
}

export interface SystemHealthResponse {
  status: "healthy" | "attention" | "critical" | string;
  db_integrity: string;
  db_size_kb: number;
  total_sources: number;
  active_sources: number;
  errored_sources_count: number;
  errored_sources: Array<{
    slug: string;
    name: string;
    url: string;
    source_type: string;
    last_error: string;
    consecutive_errors: number;
  }>;
  offtopic_sources: Array<{ slug: string; name: string; pack_name: string | null }>;
  total_opportunities: number;
  resettable_count?: number;
  active_visible: number;
  poisoned_region_count: number;
  junk_noise_count: number;
  unclassified_subfield_count: number;
  recommendations: string[];
  backups: BackupSnapshot[];
  checked_at: string;
}

export interface SourceRepairResponse {
  ok: boolean;
  slug: string;
  action: string;
  can_fallback_external: boolean;
  diagnosis?: string;
  fetched?: number;
  inserted?: number;
  updated?: number;
  purged_junk?: number;
  message: string;
}

export interface SystemHealResponse {
  ok: boolean;
  backup: string;
  removed_offtopic_sources: number;
  upgraded_sources: number;
  restored_region_items: number;
  purged_junk_items: number;
  reclassified_subfields: number;
  healed_sources: number;
  still_errored_sources: number;
  deduped: number;
  message: string;
}

export interface ExternalLink {
  name: string;
  platform: string;
  url: string;
  note: string;
  badge: string;
  custom?: boolean;
}

export interface SourceItem {
  id: number;
  slug: string;
  name: string;
  platform: string;
  source_type: string;
  url: string;
  topic_tags: string[];
  tracks?: string[];
  reliability_tier: string;
  difficulty_tier: string;
  config: Record<string, unknown>;
  enabled: boolean;
  lifecycle_status: "ACTIVE" | "PROBATION" | "PAUSED" | "ARCHIVED" | string;
  pack_name: string | null;
  last_checked_at: string | null;
  last_error: string | null;
  last_fetched: number;
  last_inserted: number;
  doc_count: number;
  high_fit_count?: number;
  red_flag_count?: number;
  signal_health?: "excellent" | "good" | "noisy" | "empty" | "error" | string;
  health_note?: string;
}

export interface ProbeSample {
  title: string;
  url: string;
  summary?: string;
}

export interface ProbeResponse {
  ok: boolean;
  input_url: string;
  resolved_url: string;
  source_type: string;
  route_tier?: "L1_protocol" | "L2_web_list" | "L3_page_watch" | "L4_blocked" | "error" | string;
  alt_mode?: string | null;
  http_status?: number | null;
  suggested_slug: string;
  suggested_name: string;
  suggested_platform?: string;
  config?: Record<string, unknown>;
  samples: Array<ProbeSample & { deadline?: string | null }>;
  error: string | null;
}

export interface DiscoveredSourceItem {
  name: string;
  platform: string;
  slug: string;
  url: string;
  source_type: string;
  route_tier: string;
  config: Record<string, unknown>;
  reason: string;
  samples: ProbeSample[];
}

export interface DiscoverResponse {
  ok: boolean;
  goal: string;
  auto_collectible: DiscoveredSourceItem[];
  external_links: ExternalLink[];
  discarded_count: number;
  message: string;
}

export interface ClipResponse {
  ok: boolean;
  id: number;
  zh_title: string;
  category: string;
  ai_extracted: boolean;
  message: string;
}

export interface RecipeImportResponse {
  ok: boolean;
  sources_created: number;
  sources_updated: number;
  sources_skipped: number;
  external_links_added: number;
  message: string;
}

export interface AdvisorPick {
  id: number;
  rank: number;
  title: string;
  institution: string;
  location: string;
  deadline: string;
  match_score: number;
  tier_tag: string;
  why_for_you: string;
  next_action: string;
}

export interface AdvisorDigest {
  mode: "ai" | "heuristic" | string;
  headline: string;
  summary: string;
  top5_picks: AdvisorPick[];
  strategy_tips: string[];
  watchouts: string[];
  generated_at: string;
}

export interface SourcePackItem {
  name: string;
  title: string;
  description: string;
  builtin?: boolean;
  sources_count: number;
  installed_count?: number;
  is_installed?: boolean;
  installed_slugs?: string[];
  tracked_opp_count?: number;
  sources: Array<Record<string, unknown>>;
}

export interface BundleTrackDef {
  id: "astronomy" | "physics" | "cs" | "ai" | "career" | string;
  emoji: string;
  label: string;
  desc: string;
}

export interface StarterBundleItem {
  id: string;
  emoji: string;
  title: string;
  group?: string;
  countries?: string;
  subtitle: string;
  badge: string;
  audience?: string;
  region_mode: "global" | "overseas_only" | "china_only";
  radar_name: string;
  focus_topic: string;
  pack_names: string[];
  packs_count: number;
  total_sources_count: number;
  installed_sources_count: number;
  is_installed: boolean;
  track_counts?: Record<string, number>;
  sample_sources?: string[];
}

export interface BundleTopicItem {
  id: string;
  emoji: string;
  label: string;
  desc?: string;
  builtin: boolean;
  source_slugs: string[];
  default_source_slugs?: string[];
  source_count: number;
  is_custom_list?: boolean;
  hidden?: boolean;
}

export interface BundleRegionBlock {
  id: string;
  emoji: string;
  title: string;
  board: "cn" | "overseas";
  group: string;
  kind?: string;
  countries: string;
  subtitle: string;
  builtin: boolean;
  region_mode: "global" | "overseas_only" | "china_only";
  source_count: number;
  installed_count: number;
  customized?: boolean;
  topics: BundleTopicItem[];
}

export interface BundleBoardSection {
  id: string;
  title: string;
  region_ids: string[];
}

export interface BundleBoard {
  id: "cn" | "overseas";
  emoji: string;
  title: string;
  sections: BundleBoardSection[];
}

export interface BundleCatalogItem {
  slug: string;
  name: string;
  platform: string;
  url: string;
  pack_name: string;
  location: string;
  tracks: string[];
  regions: string[];
  china_geo: string[];
  installed: boolean;
  builtin: boolean;
}

export interface DeletedBundleRegion {
  id: string;
  emoji: string;
  title: string;
  board: "cn" | "overseas";
}

export interface BundleRegionTopicPayload {
  id?: string;
  label: string;
  emoji?: string;
  desc?: string;
  source_slugs: string[];
}

export interface BundleRegionUpdatePayload {
  title?: string;
  emoji?: string;
  countries?: string;
  subtitle?: string;
  hidden?: boolean;
  hidden_topics?: string[];
  topic_lists?: Record<string, string[] | null>;
  extra_topics?: BundleRegionTopicPayload[];
  topics?: BundleRegionTopicPayload[];
}

export interface BundleRegionCreatePayload {
  board: "cn" | "overseas";
  title: string;
  emoji?: string;
  countries?: string;
  subtitle?: string;
  topics: BundleRegionTopicPayload[];
}

export interface BundleMatrixResponse {
  regions: StarterBundleItem[];
  tracks: BundleTrackDef[];
  total_curated_sources: number;
  global_hub_sources: number;
  blocks?: BundleRegionBlock[];
  boards?: BundleBoard[];
  catalog?: BundleCatalogItem[];
  deleted_regions?: DeletedBundleRegion[];
  has_customizations?: boolean;
}

export interface ComposeBundleResponse {
  ok: boolean;
  dry_run?: boolean;
  regions: string[];
  tracks: string[];
  region_mode: "global" | "overseas_only" | "china_only";
  radar_name: string;
  focus_topic: string;
  matched_count?: number;
  sample_sources?: Array<{ slug: string; name: string; platform: string; pack_name: string }>;
  created?: number;
  updated?: number;
  removed_other?: number;
  total_sources?: number;
  message?: string;
}


export type SettingsTabKey = "llm" | "voice" | "notify" | "mobile" | "integrations" | "health" | "profile";

export interface MobileSettingsPublic {
  remote_mode: "readonly" | "pin_required" | "local_only";
  has_pin: boolean;
  allow_remote_admin: boolean;
  auto_export_snapshot: boolean;
  snapshot_include_status: boolean;
  custom_public_url: string;
}

export interface MobileSessionInfo {
  is_remote: boolean;
  authenticated: boolean;
  remote_mode: "readonly" | "pin_required" | "local_only";
  has_pin: boolean;
  allow_remote_admin: boolean;
  radar_name: string;
}

export interface MobileNetworkBundle {
  settings: MobileSettingsPublic;
  environment: {
    is_wsl: boolean;
    windows_desktop?: boolean;
    lan_listener?: boolean;
    port: number;
    lan_ips: string[];
    tailscale_ips: string[];
  };
  paired_ticket_active: boolean;
  option_a_lan: {
    ready: boolean;
    base_url: string;
    scan_url: string;
    qr_svg: string;
    linux_mac_cmd: string;
    wsl_enable_ps1: string;
    wsl_disable_ps1: string;
  };
  option_b_tunnel: {
    detected_tailscale: boolean;
    base_url: string;
    scan_url: string;
    qr_svg: string;
    tailscale_serve_cmd: string;
    cloudflared_cmd: string;
  };
  option_c_snapshot: {
    json_feed_path: string;
    standalone_html_path: string;
    cli_export_cmd: string;
    auto_exported_exists: boolean;
    auto_exported_updated_at: string | null;
    auto_exported_dir: string;
  };
}
