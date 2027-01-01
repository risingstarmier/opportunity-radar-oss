import { useEffect, useState } from "react";
import { useMutation, useQueryClient, useQuery } from "@tanstack/react-query";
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
      {!compact && <SemanticSettings onToast={onToast} />}
      <p className="muted" style={{overflowWrap: "anywhere"}}>
        模型会收到提问、相关公告和筛选条件，服务商可能收费。
        备注与历史对话按授权发送，密钥随本机数据备份。<br/>请求地址：{baseUrl || "所选服务"}
      </p>
      {/* Step 1: Pick Provider (China vs Global/Local) */}
      <div className="field-block">
        <div className="row-between" style={{ marginBottom: 4, flexWrap: "wrap", gap: 6 }}>
          <label className="field-label" style={{ margin: 0 }}>
            对话与 AI 精排（可选）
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
              海外与本地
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

function SemanticSettings({onToast}:Pick<Props,"onToast">) {
  const status=useQuery({queryKey:["semantic-status"],queryFn:api.semanticStatus,
    refetchInterval:q=>["building","waiting"].includes(q.state.data?.state || "")?3000:false});
  const [draft,setDraft]=useState<"off"|"local"|"cloud"|null>(null);
  const [secret,setSecret]=useState("");
  const current=status.data;
  const mode=draft??current?.mode??"off";
  const save=useMutation({
    mutationFn:(clear:boolean)=>api.saveSemantic(clear?"off":mode,mode==="cloud"&&!clear?secret.trim():undefined,clear),
    onSuccess:async(_,clear)=>{
      setSecret("");
      await status.refetch();
      setDraft(null);
      onToast(clear?"已移除检索密钥，切回关键词检索":"已保存检索方式");
    },
    onError:(err:Error)=>onToast(err.message),
  });
  const test=useMutation({
    mutationFn:()=>api.testSemantic(secret.trim()),
    onSuccess:()=>onToast("BGE-M3 连接成功，保存后启用"),
    onError:(err:Error)=>onToast(err.message),
  });
  if(!current) return null;
  const names={local:"本机 E5",off:"关键词",cloud:"硅基流动 BGE-M3"};
  const state:Record<string,string>={ready:"索引就绪",error:"服务不可用，已回退",building:"正在建立索引",waiting:"等待建立索引"};
  return <details className="semantic-panel">
    <summary>语义检索 · 可选 <span>{names[current.mode]} {state[current.state] || ""}</span></summary>
    <div className="pref-chips">
      {(["off","local","cloud"] as const).map(k=><button type="button" key={k}
        disabled={k==="local"&&!current.local_available} aria-pressed={mode===k}
        onClick={()=>{setDraft(k);setSecret("")}}>{names[k]}</button>)}
    </div>
    {mode==="cloud"?<>
      <p>启用后会将机会标题和检索词发往硅基流动。密钥随本机数据备份。当前列为免费，额度与价格以
        <a href="https://www.siliconflow.cn/models/BAAI%2Fbge-m3" target="_blank" rel="noreferrer">模型页</a>为准。</p>
      <label>硅基流动 API Key · <a href="https://cloud.siliconflow.cn/account/ak" target="_blank" rel="noreferrer">获取密钥</a>
        <input className="input" aria-label="硅基流动检索密钥" type="password" autoComplete="off" value={secret}
          onChange={e=>setSecret(e.target.value)} placeholder={current.has_key?"已配置，留空沿用":"仅用于检索，与对话密钥分开保存"}/>
      </label>
    </>:<p>{mode==="local"?"本机匹配中英文标题，无需密钥。":"按关键词与条件查找。未安装本机 E5 时，也可以选用硅基流动。"}</p>}
    <div className="row-between">
      <button className="btn sm primary" type="button" disabled={save.isPending||(mode==="cloud"&&!current.has_key&&!secret.trim())}
        onClick={()=>save.mutate(false)}>保存检索方式</button>
      {mode==="cloud"&&<button className="btn sm" type="button"
        disabled={test.isPending||save.isPending||(!current.has_key&&!secret.trim())}
        onClick={()=>test.mutate()}>{test.isPending?"测试中…":"测试连接"}</button>}
      {current.stored_key&&<button className="btn sm" type="button" disabled={save.isPending} onClick={()=>save.mutate(true)}>清除检索密钥</button>}
    </div>
  </details>
}
