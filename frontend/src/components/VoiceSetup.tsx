import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ExternalLink, Trash2, Volume2 } from "lucide-react";
import { api } from "../api";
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
    tagline: "直接调用系统朗读与麦克风听写，0 成本开箱即用",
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

  useEffect(() => {
    if (!voice) return;
    setProvider(voice.provider || "siliconflow");
    setTtsVoice(voice.tts_voice || presets[voice.provider]?.voices?.[0]?.id || "");
    setSpeed(voice.speed ?? 1.0);
    setApiKey("");
  }, [voice]);

  const curMeta = presets[provider] || presets.siliconflow;
  const isBrowser = provider === "browser";

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ["settings"] });
    void qc.invalidateQueries({ queryKey: ["briefing"] });
  };

  const saveMut = useMutation({
    mutationFn: () =>
      api.updateVoice({
        provider,
        tts_voice: ttsVoice,
        speed,
        ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
      }),
    onSuccess: (res) => {
      setApiKey("");
      onToast(
        res.provider === "browser"
          ? "已切换为浏览器语音"
          : res.has_cloud_voice
            ? `已启用云端语音（${presets[res.provider]?.label || res.provider}）`
            : "语音偏好已保存（暂未填 Key，朗读时将自动回退浏览器语音）",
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
    const sample = "你好，这是机会雷达的语音试听。";
    setTesting(true);
    try {
      if(!isBrowser && (!voice?.has_cloud_voice || provider!==voice.provider || apiKey.trim())) {
        onToast("请先保存并连接所选语音服务，再试听。");return;
      }
      if (isBrowser) {
        if (!("speechSynthesis" in window)) {
          throw new Error("当前浏览器不支持原生语音朗读");
        }
        window.speechSynthesis.cancel();
        const u = new SpeechSynthesisUtterance(sample);
        u.lang = "zh-CN";
        u.rate = speed;
        window.speechSynthesis.speak(u);
        onToast("正在使用浏览器原生语音试听");
      } else {
        const blob = await api.speakTTS({ text: sample, voice: ttsVoice, speed });
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        audio.onended = () => URL.revokeObjectURL(url);
        await audio.play();
        onToast("正在播放云端语音");
      }
    } catch (e) {
      onToast(`试听失败：${(e as Error).message}`);
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="ai-setup-stack">
      <div className="guide-line">第一次用可选「浏览器语音」，保存后点「试听」。在搜索框旁点麦克风说关键词，或在助理中听写，确认文字后发送。打开「自动朗读回复」即可听回答，关闭助理后会重置。</div>
      <div className="field-block">
        <label className="field-label" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          语音服务
          <HelpTip title="语音服务" items={[{ text: "云端朗读会发送文字，语音识别会发送录音。" }]} />
        </label>
        <div className="region-cards">
          {Object.entries(presets).sort(([a],[b])=>Number(b==="browser")-Number(a==="browser")).map(([key, meta]) => (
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
              <strong>{key==="browser"?"浏览器语音 · 免密钥":key==="siliconflow"?"硅基流动":meta.label}</strong>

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
                    ? `沿用同平台的模型密钥（${voice.api_key_masked}）`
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
        <div className="test-banner ok">
          由浏览器提供朗读和语音识别，部分浏览器会使用网络服务。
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
