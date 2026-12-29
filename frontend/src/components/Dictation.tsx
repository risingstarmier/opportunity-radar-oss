import { useEffect, useRef, useState } from "react";
import { Loader2, Mic, MicOff } from "lucide-react";
import { api } from "../api";
import { cleanSpokenSearchInput } from "../lib/smartSearch";
import type { VoiceSettingsPublic } from "../types";

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => resolve(String(reader.result || ""));
    reader.onerror = reject;
    reader.readAsDataURL(blob);
  });
}

type RecognitionEvent = {
  resultIndex?: number;
  results: ArrayLike<{ isFinal?: boolean; 0: { transcript: string } }>;
};

type RecognitionErrorEvent = {
  error?: string;
};

type Recognition = {
  lang: string;
  continuous?: boolean;
  interimResults: boolean;
  start: () => void;
  stop: () => void;
  abort: () => void;
  onresult: (e: RecognitionEvent) => void;
  onerror: (e: RecognitionErrorEvent) => void;
  onend: () => void;
};

export interface DictationProps {
  voice?: VoiceSettingsPublic;
  mode?: "search" | "chat";
  buttonText?: string;
  className?: string;
  onText: (text: string, rawTranscript?: string) => void;
  onInterim?: (interimText: string) => void;
  onToast: (s: string) => void;
  label: string;
  beforeStart?: () => void;
}

export function Dictation({
  voice,
  mode = "chat",
  buttonText,
  className = "",
  onText,
  onInterim,
  onToast,
  label,
  beforeStart,
}: DictationProps) {
  const cloud = Boolean(voice?.has_cloud_voice && voice.provider !== "browser");
  const [state, setState] = useState<"idle" | "listening" | "busy">("idle");
  const end = useRef<((cancel: boolean) => void) | null>(null);
  const seq = useRef(0);

  useEffect(
    () => () => {
      seq.current++;
      end.current?.(true);
    },
    [],
  );

  const toggle = async () => {
    if (end.current) {
      end.current(false);
      return;
    }
    beforeStart?.();
    const id = ++seq.current;
    const valid = () => seq.current === id;
    const done = () => {
      if (valid()) {
        setState("idle");
        onInterim?.("");
        end.current = null;
      }
    };

    const handleFinalTranscript = (rawInput: string) => {
      if (!valid()) return;
      const raw = rawInput.trim().replace(/[。！？!?，,]+$/, "").trim();
      if (!raw) {
        onToast("没有听清说话内容，请靠近麦克风再试一次。");
        return;
      }
      if (mode === "search") {
        const cleaned = cleanSpokenSearchInput(raw);
        onText(cleaned || raw, raw);
        if (cleaned && cleaned !== raw) {
          onToast(`已识别搜索意图：「${cleaned}」`);
        }
      } else {
        // Strip leading hesitation fillers ("呃，", "嗯，") in chat while keeping full question intact
        const chatClean = raw.replace(/^(?:呃+|嗯+|啊+|那个)[，,\s]+/, "").trim() || raw;
        onText(chatClean, raw);
      }
    };

    let stream: MediaStream | undefined;
    const release = () => stream?.getTracks().forEach((track) => track.stop());

    try {
      if (cloud) {
        setState("busy");
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        if (!valid()) {
          release();
          return;
        }
        const rec = new MediaRecorder(stream);
        const chunks: Blob[] = [];
        rec.ondataavailable = (e) => {
          if (e.data.size) chunks.push(e.data);
        };
        rec.onstop = async () => {
          release();
          if (!valid()) return;
          end.current = null;
          setState("busy");
          try {
            const blob = new Blob(chunks, { type: rec.mimeType || "audio/webm" });
            if (blob.size < 200) {
              handleFinalTranscript("");
              return;
            }
            const data = await blobToBase64(blob);
            if (!valid()) return;
            const ext = blob.type.includes("mp4") ? "mp4" : blob.type.includes("ogg") ? "ogg" : "webm";
            const reply = await api.transcribeASR({
              audio_base64: data,
              filename: "voice." + ext,
              mime_type: blob.type,
            });
            handleFinalTranscript(reply.text);
          } catch (err) {
            if (valid()) {
              onToast(`云端语音识别失败：${(err as Error).message || "请检查语音设置中的 API Key"}`);
            }
          } finally {
            done();
          }
        };
        end.current = (cancel) => {
          if (cancel) rec.onstop = null;
          if (rec.state !== "inactive") rec.stop();
          release();
        };
        rec.start();
        setState("listening");
        onToast("正在录音，说完后再点一下麦克风完成识别…");
      } else {
        const w = window as unknown as {
          SpeechRecognition?: new () => Recognition;
          webkitSpeechRecognition?: new () => Recognition;
        };
        const SR = w.SpeechRecognition || w.webkitSpeechRecognition;
        if (!SR) {
          onToast("当前浏览器不支持原生听写，建议用 Edge / Chrome 或在「语音设置」接入硅基流动 SenseVoice。");
          return;
        }
        const rec = new SR();
        rec.lang = "zh-CN";
        rec.interimResults = true;
        let latestTranscript = "";
        let finalized = false;

        rec.onresult = (e) => {
          let combined = "";
          let hasFinal = false;
          for (let i = 0; i < e.results.length; i++) {
            const r = e.results[i];
            combined += r?.[0]?.transcript || "";
            if (r?.isFinal) hasFinal = true;
          }
          latestTranscript = combined;
          if (valid() && combined && !hasFinal) {
            onInterim?.(combined);
          }
          if (hasFinal && !finalized) {
            finalized = true;
            handleFinalTranscript(combined);
          }
        };

        rec.onend = () => {
          if (!finalized && latestTranscript.trim()) {
            finalized = true;
            handleFinalTranscript(latestTranscript);
          }
          done();
        };

        rec.onerror = (ev) => {
          if (!valid()) return;
          const code = ev?.error || "";
          if (code === "aborted") {
            done();
            return;
          }
          if (code === "not-allowed" || code === "service-not-allowed") {
            onToast("麦克风权限未开启，请在浏览器地址栏左侧允许麦克风权限。");
          } else if (code === "no-speech") {
            onToast("未检测到说话声，请靠近麦克风再试一次。");
          } else if (code === "audio-capture") {
            onToast("未检测到可用的麦克风输入设备。");
          } else if (code === "network") {
            onToast("浏览器内置语音服务连接受阻，可换用 Edge 浏览器或在「语音设置」配置硅基流动云端语音。");
          } else {
            onToast("语音听写未能完成，请检查麦克风或语音设置。");
          }
          finalized = true;
          done();
        };

        end.current = (cancel) => (cancel ? rec.abort() : rec.stop());
        rec.start();
        setState("listening");
        onToast(mode === "search" ? "请直接说出你想找的国家、方向或条件…" : "正在倾听，说完后将自动识别…");
      }
    } catch {
      release();
      done();
      if (valid()) onToast("无法启用麦克风，请检查浏览器麦克风权限。");
    }
  };

  return (
    <button
      type="button"
      className={`btn sm dictation-btn ${state === "listening" ? "danger listening-pulse" : ""} ${className}`.trim()}
      aria-label={state === "listening" ? "停止听写" : label}
      disabled={state === "busy"}
      title={label + (cloud ? " · 使用已配置的云端语音识别" : " · 浏览器语音听写（支持自然口语）")}
      onClick={() => void toggle()}
    >
      {state === "busy" ? (
        <Loader2 size={14} className="spin" />
      ) : state === "listening" ? (
        <MicOff size={14} />
      ) : (
        <Mic size={14} />
      )}
      {buttonText ? <span>{state === "listening" ? "点击结束" : state === "busy" ? "识别中…" : buttonText}</span> : null}
    </button>
  );
}
