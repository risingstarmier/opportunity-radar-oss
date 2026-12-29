import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  ExternalLink,
  PlugZap,
  RefreshCw,
  Sparkles,
  Trash2,
} from "lucide-react";
import { api } from "../api";
import type { LLMProviderMeta, LLMSettingsPublic, LLMTestResponse } from "../types";
import { HelpTip } from "./HelpTip";

interface Props {
  llm?: LLMSettingsPublic;
  compact?: boolean;
  submitLabel?: string;
  onSaved?: () => void;
  onToast: (msg: string) => void;
}

// The server owns the catalog. Keep only the initial connection and manual entry offline.
const FALLBACK_PROVIDERS: Record<string, LLMProviderMeta> = {
  "deepseek": {
    "label": "DeepSeek 官方",
    "group": "china",
    "tagline": "可刷新账号的模型列表",
    "base_url": "https://api.deepseek.com/v1",
    "default_model": "deepseek-chat",
    "models": [
      "deepseek-chat",
      "deepseek-reasoner",
      "deepseek-flash",
      "deepseek-v4-pro"
    ],
    "get_key_url": "https://platform.deepseek.com/api_keys",
    "key_optional": false
  },
  "custom": {
    "label": "自定义兼容接口",
    "group": "global",
    "tagline": "任意 OpenAI 兼容中转站或企业网关",
    "base_url": "",
    "default_model": "",
    "models": [],
    "get_key_url": "",
    "key_optional": false
  }
};

export function AIProviderSetup({ llm, compact = false, submitLabel = "保存 AI 配置", onSaved, onToast }: Props) {
  const qc = useQueryClient();
  const providers =
    llm?.providers && Object.keys(llm.providers).length > 0 ? llm.providers : FALLBACK_PROVIDERS;

  const [groupTab, setGroupTab] = useState<"china" | "global">(() => {
    const cur = llm?.provider || "deepseek";
    return providers[cur]?.group === "global" ? "global" : "china";
  });
  const [provider, setProvider] = useState<string>(llm?.provider || "deepseek");
  const [baseUrl, setBaseUrl] = useState<string>(llm?.base_url || "https://api.deepseek.com/v1");
  const [model, setModel] = useState<string>(llm?.model || FALLBACK_PROVIDERS.deepseek.default_model);
  const [liveModels, setLiveModels] = useState<string[]>([]);
  const [modelFilter, setModelFilter] = useState("");
  const [customModelMode, setCustomModelMode] = useState(false);
  const [apiKey, setApiKey] = useState("");
  const [autoEnrich, setAutoEnrich] = useState<boolean>(llm?.auto_enrich_on_sync ?? true);
  const [dailyLimit, setDailyLimit] = useState<number>(llm?.daily_enrich_limit ?? 40);
  const [testResult, setTestResult] = useState<LLMTestResponse | null>(null);

  useEffect(() => {
    if (!llm) return;
    const p = llm.provider || "deepseek";
    setProvider(p);
    setGroupTab(providers[p]?.group === "global" ? "global" : "china");
    setBaseUrl(llm.base_url || providers[p]?.base_url || "");
    setModel(llm.model || providers[p]?.default_model || "");
    setCustomModelMode(!providers[p]?.models?.length);
    setAutoEnrich(llm.auto_enrich_on_sync);
    setDailyLimit(llm.daily_enrich_limit);
    setApiKey("");
    setTestResult(null);
  }, [llm]);

  const currentMeta = providers[provider] || providers.custom;
  const basePresetModels = currentMeta?.models ?? [];
  const available = liveModels.length ? liveModels : basePresetModels;
  const matches = available.filter(m=>m.toLowerCase().includes(modelFilter.trim().toLowerCase()));
  const presetModels = [...new Set([model,...matches].filter(Boolean))];
  const unlisted = !!model && !available.includes(model);
  const isKeyOptional = Boolean(currentMeta?.key_optional);
  const hasKey = Boolean(llm?.has_api_key);
  const masked = llm?.api_key_masked ?? "";
  const usedToday = llm?.daily_enriched_count ?? 0;

  const groupedEntries = Object.entries(providers).filter(
    ([, meta]) => (meta.group || "global") === groupTab,
  );

  const selectProvider = (key: string) => {
    if (key===provider || fetchModelsMut.isPending) return;
    const meta = providers[key];
    setProvider(key);
    setBaseUrl(meta?.base_url || "");
    setModel(meta?.default_model || "");
    setLiveModels([]);
    setModelFilter("");
    setCustomModelMode((meta?.models?.length ?? 0) === 0);
    setApiKey("");
    setTestResult(null);
  };

  const fetchModelsMut = useMutation({
    mutationFn: () =>
      api.listLLMModels({
        provider,
        base_url: baseUrl.trim(),
        ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
      }),
    onSuccess: (res) => {
      if (res.ok && res.models.length > 0) {
        setLiveModels(res.models);
        setCustomModelMode(false);
        if (!model) {
          setModel(res.models[0]);
        }
        onToast(res.message);
      } else {
        onToast(res.message || "未能拉取到模型列表，请检查 Key 或手动输入模型名");
      }
    },
    onError: (e: Error) => onToast(e.message),
  });

  const invalidateAll = () => {
    void qc.invalidateQueries({ queryKey: ["settings"] });
    void qc.invalidateQueries({ queryKey: ["briefing"] });
  };

  const testMut = useMutation({
    mutationFn: () =>
      api.testLLM({
        provider,
        base_url: baseUrl.trim(),
        model: model.trim(),
        ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
      }),
    onSuccess: (res) => setTestResult(res),
    onError: (e: Error) => setTestResult({ ok: false, model, latency_ms: 0, message: e.message }),
  });

  const saveMut = useMutation({
    mutationFn: () =>
      api.updateLLM({
        provider,
        base_url: baseUrl.trim(),
        model: model.trim(),
        ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
        auto_enrich_on_sync: autoEnrich,
        daily_enrich_limit: dailyLimit,
      }),
    onSuccess: (res) => {
      setApiKey("");
      onToast(
        res.has_api_key
          ? `已接入 ${providers[res.provider]?.label || res.provider}（${res.model}）`
          : "配置已保存",
      );
      invalidateAll();
      onSaved?.();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const clearMut = useMutation({
    mutationFn: () => api.updateLLM({ clear_api_key: true }),
    onSuccess: () => {
      setApiKey("");
      setTestResult(null);
      onToast("已清除本地保存的 API Key");
      invalidateAll();
    },
    onError: (e: Error) => onToast(e.message),
  });

  return (
    <div className="ai-setup-stack">
      <p className="muted" style={{overflowWrap: "anywhere"}}>
        模型请求会发送到 {baseUrl || "所选服务"}，可能包含机会正文、筛选条件和提问，费用由服务商收取。
        私人备注和历史对话由「我的偏好」中的授权开关控制。密钥保存在本机数据库及备份中。
      </p>
      {/* Step 1: Pick Provider (China vs Global/Local) */}
      <div className="field-block">
        <div className="row-between" style={{ marginBottom: 4, flexWrap: "wrap", gap: 6 }}>
          <label className="field-label" style={{ margin: 0 }}>
            选择模型服务
            <HelpTip title="模型连接" items={[{ text: "不填密钥也能浏览、筛选和收藏机会。" }]} />
          </label>
          <div style={{ display: "flex", gap: 6 }}>
            <button
              type="button"
              className={`subtab-btn ${groupTab === "china" ? "active" : ""}`}
              onClick={() => setGroupTab("china")}
            >
              国内平台
            </button>
            <button
              type="button"
              className={`subtab-btn ${groupTab === "global" ? "active" : ""}`}
              onClick={() => setGroupTab("global")}
            >
              海外平台 & 本地 Ollama
            </button>
          </div>
        </div>

        <div className={`provider-card-grid ${compact ? "compact" : ""}`}>
          {groupedEntries.map(([key, meta]) => (
            <button
              key={key}
              type="button"
              className={`provider-card ${provider === key ? "active" : ""}`}
              onClick={() => selectProvider(key)}
            >
              <strong>{meta.label}</strong>
              <span>{meta.default_model}</span>
            </button>
          ))}
        </div>
      </div>

      {/* Step 2: Paste API Key + Model dropdown */}
      <div className="ai-step2-box">
        <div className="settings-grid-2">
          <div className="field-block">
            <div className="row-between" style={{ marginBottom: 2 }}>
              <label className="field-label" style={{ margin: 0 }}>
                {isKeyOptional ? "本地免 Key（可直接测通）" : "粘贴 API Key"}
              </label>
              {currentMeta?.get_key_url && (
                <a
                  href={currentMeta.get_key_url}
                  target="_blank"
                  rel="noreferrer"
                  style={{ fontSize: 11.5, display: "inline-flex", alignItems: "center", gap: 3 }}
                >
                  去官网领 Key <ExternalLink size={11} />
                </a>
              )}
            </div>
            <div style={{ display: "flex", gap: 6 }}>
              <input
                className="input"
                type="password"
                disabled={isKeyOptional}
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={
                  isKeyOptional
                    ? "本地 Ollama 免 Key"
                    : hasKey && llm?.provider === provider
                      ? `已存 ${masked}，留空沿用`
                      : "粘贴该平台 API Key (sk-...)"
                }
              />
              {hasKey && llm?.provider === provider && !isKeyOptional && (
                <button
                  type="button"
                  className="btn sm danger"
                  disabled={clearMut.isPending}
                  onClick={() => clearMut.mutate()}
                  title="清除当前平台已保存的 Key"
                >
                  <Trash2 size={13} />
                </button>
              )}
            </div>
            {hasKey && llm?.provider === provider ? (
              <span className="chip ok" style={{ width: "fit-content", fontSize: 11, marginTop: 2 }}>
                <CheckCircle2 size={11} /> 当前平台已就绪：{masked}
              </span>
            ) : !isKeyOptional && hasKey && llm?.provider !== provider ? (
              <span className="muted" style={{ fontSize: 11.5, marginTop: 2 }}>
                正在使用 {providers[llm?.provider || ""]?.label || llm?.provider}；切换至此平台请填写对应 Key（不会复用旧 Key）
              </span>
            ) : null}
          </div>

          <div className="field-block">
            <div className="row-between" style={{ marginBottom: 2, gap: 6 }}>
              <label className="field-label" style={{ margin: 0 }}>
                选用模型 {liveModels.length > 0 ? `(已拉取 ${liveModels.length})` : ""}
              </label>
              <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <button
                  type="button"
                  className="link-inline-btn"
                  disabled={fetchModelsMut.isPending}
                  onClick={() => fetchModelsMut.mutate()}
                  title="直接从当前平台 /v1/models 实时同步你账号可用的最新模型列表"
                >
                  <RefreshCw size={11} className={fetchModelsMut.isPending ? "spin" : ""} style={{ verticalAlign: "-1px", marginRight: 3 }} />
                  {fetchModelsMut.isPending ? "拉取中…" : "刷新可用模型"}
                </button>
                {presetModels.length > 0 && (
                  <button
                    type="button"
                    className="link-inline-btn"
                    onClick={() => setCustomModelMode((v) => !v)}
                  >
                    {customModelMode ? "切回下拉" : "手动填写"}
                  </button>
                )}
              </div>
            </div>
            <small className="muted">{liveModels.length?"账号返回的模型":"内置候选，实际权限以服务商为准"}{unlisted?" · 当前型号未列出，已保留。请测试连接或手动另选。":""}</small>
            {liveModels.length > 10 && !customModelMode && (
              <input
                className="input"
                style={{ padding: "5px 10px", fontSize: 12, marginBottom: 4 }}
                value={modelFilter}
                onChange={(e) => setModelFilter(e.target.value)}
                placeholder="筛选刚拉取的模型（如 deepseek / qwen / gpt / gemini）…"
              />
            )}
            {!customModelMode && presetModels.length > 0 ? (
              <select
                className="input"
                value={presetModels.includes(model) ? model : presetModels[0]}
                onChange={(e) => setModel(e.target.value)}
              >
                {presetModels.map((m) => (
                  <option key={m} value={m}>
                    {m}{m===model && unlisted?"（当前选择）":""}
                  </option>
                ))}
              </select>
            ) : (
              <input
                className="input"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                placeholder="输入模型 ID 或接入点 ID"
              />
            )}
          </div>
        </div>

        {/* Advanced settings collapsed by default so newcomers aren't intimidated! */}
        <details className="adv-details" open={provider === "custom"} style={{ marginTop: 10 }}>
          <summary className="muted" style={{ cursor: "pointer", fontSize: 12 }}>
            高级参数（自定义中转地址 Base URL · 每日预算上限：今日已用 {usedToday}/{dailyLimit} 条）
          </summary>
          <div className="settings-grid-2" style={{ marginTop: 8 }}>
            <div className="field-block">
              <label className="field-label">接口地址（Base URL）</label>
              <input
                className="input"
                value={baseUrl}
                onChange={(e) => {setBaseUrl(e.target.value);setLiveModels([]);setModelFilter("");}}
                placeholder="https://api.deepseek.com/v1"
              />
            </div>
            <div className="field-block">
              <label className="field-label">每日 生成摘要上限（条/天，防超支）</label>
              <input
                className="input"
                type="number"
                min={0}
                max={500}
                value={dailyLimit}
                onChange={(e) => setDailyLimit(Number(e.target.value) || 0)}
              />
            </div>
          </div>
          <label className="check-row" style={{ paddingTop: 8 }}>
            <input
              type="checkbox"
              checked={autoEnrich}
              onChange={(e) => setAutoEnrich(e.target.checked)}
            />
            <span>同步来源后自动提炼新增机会（已提炼条目 0 Token 缓存跳过）</span>
          </label>
        </details>
      </div>

      {testResult && (
        <div className={`test-banner ${testResult.ok ? "ok" : "err"}`}>{testResult.message}</div>
      )}

      <div className="settings-footer">
        <button
          type="button"
          className="btn"
          disabled={testMut.isPending}
          onClick={() => testMut.mutate()}
        >
          <PlugZap size={14} /> {testMut.isPending ? "测通中…" : "测试连通"}
        </button>
        <button
          type="button"
          className="btn primary"
          disabled={saveMut.isPending}
          onClick={() => saveMut.mutate()}
        >
          <Sparkles size={14} /> {saveMut.isPending ? "保存中…" : submitLabel}
        </button>
      </div>
    </div>
  );
}
