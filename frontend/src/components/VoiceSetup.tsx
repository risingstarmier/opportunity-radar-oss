import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ExternalLink, Sparkles, Trash2, Volume2 } from "lucide-react";
import { api } from "../api";
import {
  BROWSER_VOICE_STORAGE_KEY,
  cancelBrowserSpeech,
  loadChineseBrowserVoices,
  speakWithSmartBrowserTTS,
  type BrowserVoiceOption,
} from "../lib/speech";
import type { VoicePresetMeta, VoiceSettingsPublic } from "../types";
import { HelpTip } from "./HelpTip";

interface Props {
  voice?: VoiceSettingsPublic;
  onToast: (msg: string) => void;
}

const FALLBACK_PRESETS: Record<string, VoicePresetMeta> = {
  siliconflow: {
    label: "硅基流动语音（CosyVoice2 + SenseVoice）",
    tagline: "推荐：中英混读极自然，可与 DeepSeek 推理双 Key 配合",
    base_url: "https://api.siliconflow.cn/v1",
    tts_model: "FunAudioLLM/CosyVoice2-0.5B",
    asr_model: "FunAudioLLM/SenseVoiceSmall",
    get_key_url: "https://cloud.siliconflow.cn/account/ak",
    voices: [
      { id: "FunAudioLLM/CosyVoice2-0.5B:claire", label: "Claire · 温柔女声（推荐早报）" },
      { id: "FunAudioLLM/CosyVoice2-0.5B:anna", label: "Anna · 稳重女声" },
      { id: "FunAudioLLM/CosyVoice2-0.5B:bella", label: "Bella · 清晰活力女声" },
      { id: "FunAudioLLM/CosyVoice2-0.5B:alex", label: "Alex · 沉稳男声" },
      { id: "FunAudioLLM/CosyVoice2-0.5B:charles", label: "Charles · 磁性男声" },
      { id: "FunAudioLLM/CosyVoice2-0.5B:david", label: "David · 轻快男声" },
    ],
  },
  browser: {
    label: "浏览器语音",
    tagline: "自动优选系统自然神经音色（Edge 晓晓/云希、Google 普通话），0 成本免密钥",
    base_url: "",
    tts_model: "browser",
    asr_model: "browser",
    get_key_url: "",
    voices: [],
  },
  openai: {
    label: "OpenAI / 兼容语音接口",
    tagline: "标准 /audio/speech 与 /audio/transcriptions",
    base_url: "https://api.openai.com/v1",
    tts_model: "gpt-4o-mini-tts",
    asr_model: "whisper-1",
    get_key_url: "https://platform.openai.com/api-keys",
    voices: [
      { id: "alloy", label: "Alloy · 平衡自然" },
      { id: "nova", label: "Nova · 明快女声" },
      { id: "echo", label: "Echo · 沉稳男声" },
    ],
  },
};

export function VoiceSetup({ voice, onToast }: Props) {
  const qc = useQueryClient();
  const presets = voice?.presets && Object.keys(voice.presets).length > 0 ? voice.presets : FALLBACK_PRESETS;

  const [provider, setProvider] = useState(voice?.provider || "siliconflow");
  const [apiKey, setApiKey] = useState("");
  const [ttsVoice, setTtsVoice] = useState(voice?.tts_voice || "FunAudioLLM/CosyVoice2-0.5B:claire");
  const [speed, setSpeed] = useState<number>(voice?.speed ?? 1.0);
  const [testing, setTesting] = useState(false);
  const [browserVoices, setBrowserVoices] = useState<BrowserVoiceOption[]>([]);
  const [browserVoiceURI, setBrowserVoiceURI] = useState<string>(
    () => window.localStorage.getItem(BROWSER_VOICE_STORAGE_KEY) || "",
  );

  useEffect(() => {
    if (!voice) return;
    setProvider(voice.provider || "siliconflow");
    setTtsVoice(voice.tts_voice || presets[voice.provider]?.voices?.[0]?.id || "");
    setSpeed(voice.speed ?? 1.0);
    setApiKey("");
  }, [voice]);

  useEffect(() => {
    let alive = true;
    void loadChineseBrowserVoices().then((list) => {
      if (!alive) return;
      setBrowserVoices(list);
      if (!browserVoiceURI && list.length > 0) {
        setBrowserVoiceURI(list[0].voiceURI);
      }
    });
    return () => {
      alive = false;
      cancelBrowserSpeech();
    };
  }, []);

  const curMeta = presets[provider] || presets.siliconflow;
  const isBrowser = provider === "browser";

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ["settings"] });
    void qc.invalidateQueries({ queryKey: ["briefing"] });
  };

  const saveMut = useMutation({
    mutationFn: () => {
      if (browserVoiceURI) {
        window.localStorage.setItem(BROWSER_VOICE_STORAGE_KEY, browserVoiceURI);
      } else {
        window.localStorage.removeItem(BROWSER_VOICE_STORAGE_KEY);
      }
      return api.updateVoice({
        provider,
        tts_voice: ttsVoice,
        speed,
        ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
      });
    },
    onSuccess: (res) => {
      setApiKey("");
      onToast(
        res.provider === "browser"
          ? "已切换为浏览器智能语音（自动优选自然中文音色）"
          : res.has_cloud_voice
            ? `已启用云端语音（${presets[res.provider]?.label || res.provider}）`
            : "语音偏好已保存（暂未填 Key，将自动使用浏览器自然语音）",
      );
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const clearMut = useMutation({
    mutationFn: () => api.updateVoice({ clear_api_key: true }),
    onSuccess: () => {
      setApiKey("");
      onToast("已清除语音 API Key");
      invalidate();
    },
    onError: (e: Error) => onToast(e.message),
  });

  const handlePreview = async () => {
    const sample = "你好，这里是机会雷达。你可以直接开口对我说，帮我找法国的全奖项目，或者在助理里开启连续语音对话。";
    setTesting(true);
    try {
      if (!isBrowser && (!voice?.has_cloud_voice || provider !== voice.provider || apiKey.trim())) {
        onToast("请先点击右下角「保存语音设置」连接云端服务后再试听。");
        return;
      }
      if (isBrowser) {
        const picked = await speakWithSmartBrowserTTS(sample, {
          rate: speed,
          preferredVoiceURI: browserVoiceURI,
          onError: (msg) => onToast(`试听中断：${msg}`),
        });
        onToast(`正在试听：${picked.voiceName}${picked.isNeural ? "（自然神经音色）" : ""}`);
      } else {
        const blob = await api.speakTTS({ text: sample, voice: ttsVoice, speed });
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        audio.onended = () => URL.revokeObjectURL(url);
        await audio.play();
        onToast("正在播放云端拟真人声");
      }
    } catch (e) {
      onToast(`试听失败：${(e as Error).message}`);
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="ai-setup-stack">
      <div className="guide-line">
        支持自然口语语音搜索（自动过滤「呃、帮我找一下…」等口头语并提取核心意图）与 AI 助理「语音对话」连续问答。推荐在 Edge 浏览器使用免费神经人声，或配置硅基流动获得稳定的云端 SenseVoice 识别与 CosyVoice2 播报。
      </div>
      <div className="field-block">
        <label className="field-label" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          语音服务
          <HelpTip title="语音服务" items={[{ text: "浏览器语音完全免费；硅基流动在弱网或无原生听写的浏览器下识别更稳定。" }]} />
        </label>
        <div className="region-cards">
          {Object.entries(presets)
            .sort(([a], [b]) => Number(b === "browser") - Number(a === "browser"))
            .map(([key, meta]) => (
              <button
                key={key}
                type="button"
                className={`region-card ${provider === key ? "active" : ""}`}
                onClick={() => {
                  setProvider(key);
                  setApiKey("");
                  if (meta.voices.length > 0) setTtsVoice(meta.voices[0].id);
                }}
              >
                <strong>
                  {key === "browser" ? "浏览器语音 · 免密钥" : key === "siliconflow" ? "硅基流动 · 拟真人声" : meta.label}
                </strong>
                <span>{key === "browser" ? "自动优选自然中文音色" : key === "siliconflow" ? "SenseVoice 听写 + CosyVoice2 播报" : "兼容 OpenAI 语音接口"}</span>
              </button>
            ))}
        </div>
      </div>

      {!isBrowser && (
        <div className="ai-step2-box">
          <div className="settings-grid-2">
            <div className="field-block">
              <div className="row-between" style={{ marginBottom: 2 }}>
                <label className="field-label" style={{ margin: 0 }}>
                  语音平台 API Key
                </label>
                {curMeta.get_key_url && (
                  <a
                    href={curMeta.get_key_url}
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
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder={
                    voice?.has_cloud_voice && voice.provider === provider
                      ? `已存 ${voice.api_key_masked}，留空沿用`
                      : "粘贴硅基流动 / OpenAI Key (sk-...)"
                  }
                />
                {voice?.has_cloud_voice && voice.provider === provider && voice.key_source === "db" && (
                  <button
                    type="button"
                    className="btn sm danger"
                    disabled={clearMut.isPending}
                    onClick={() => clearMut.mutate()}
                    title="清除单独保存的语音 Key"
                  >
                    <Trash2 size={13} />
                  </button>
                )}
              </div>
              {voice?.has_cloud_voice && voice.provider === provider && (
                <span className="chip ok" style={{ width: "fit-content", fontSize: 11, marginTop: 3 }}>
                  <CheckCircle2 size={11} />{" "}
                  {voice.key_source === "llm_shared"
                    ? `已自动共享同平台的模型密钥（${voice.api_key_masked}）`
                    : `云端语音已就绪：${voice.api_key_masked}`}
                </span>
              )}
            </div>

            <div className="field-block">
              <label className="field-label">主播音色</label>
              <select
                className="input"
                value={ttsVoice}
                onChange={(e) => setTtsVoice(e.target.value)}
              >
                {curMeta.voices.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="field-block" style={{ marginTop: 10 }}>
            <label className="field-label">播报语速：{speed.toFixed(2)}x</label>
            <input
              type="range"
              min={0.75}
              max={1.45}
              step={0.05}
              value={speed}
              onChange={(e) => setSpeed(Number(e.target.value))}
            />
          </div>
        </div>
      )}

      {isBrowser && (
        <div className="ai-step2-box">
          <div className="settings-grid-2">
            <div className="field-block">
              <label className="field-label">本机中文音色（已按自然度自动排序）</label>
              {browserVoices.length > 0 ? (
                <select
                  className="input"
                  value={browserVoiceURI}
                  onChange={(e) => {
                    setBrowserVoiceURI(e.target.value);
                    window.localStorage.setItem(BROWSER_VOICE_STORAGE_KEY, e.target.value);
                  }}
                >
                  {browserVoices.map((bv) => (
                    <option key={bv.voiceURI} value={bv.voiceURI}>
                      {bv.isNeural ? "★ 自然音色 · " : ""}
                      {bv.name} ({bv.lang})
                    </option>
                  ))}
                </select>
              ) : (
                <div className="muted" style={{ fontSize: 12.5, padding: "8px 0" }}>
                  使用浏览器默认中文朗读引擎（推荐使用 Edge 浏览器解锁晓晓 / 云希自然神经语音）
                </div>
              )}
            </div>

            <div className="field-block">
              <label className="field-label">播报语速：{speed.toFixed(2)}x</label>
              <input
                type="range"
                min={0.75}
                max={1.45}
                step={0.05}
                value={speed}
                onChange={(e) => setSpeed(Number(e.target.value))}
              />
            </div>
          </div>
          {browserVoices.some((v) => v.isNeural) && (
            <div style={{ marginTop: 8 }}>
              <span className="chip ok" style={{ fontSize: 11.5 }}>
                <Sparkles size={11} /> 已检测到高质量自然神经语音：{browserVoices.find((v) => v.voiceURI === browserVoiceURI)?.name || browserVoices[0].name}
              </span>
            </div>
          )}
        </div>
      )}

      <div className="settings-footer">
        <button type="button" className="btn" disabled={testing} onClick={() => void handlePreview()}>
          <Volume2 size={14} /> {testing ? "合成播放中…" : "试听一段"}
        </button>
        <button
          type="button"
          className="btn primary"
          disabled={saveMut.isPending}
          onClick={() => saveMut.mutate()}
        >
          {saveMut.isPending ? "保存中…" : "保存语音设置"}
        </button>
      </div>
    </div>
  );
}
