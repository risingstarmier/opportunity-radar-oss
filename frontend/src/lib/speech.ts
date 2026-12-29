/**
 * Smart Browser Speech Engine:
 * 1. Automatically prioritizes Neural / Online (Natural) Chinese voices (Edge Xiaoxiao/Yunxi, Chrome Google 普通话, macOS Tingting)
 *    instead of legacy robotic SAPI5 voices.
 * 2. Splits long utterances into sentence-level chunks (<= 125 chars) to prevent Chrome's 15-second SpeechSynthesis freeze bug.
 */

export const BROWSER_VOICE_STORAGE_KEY = "or-browser-voice-uri";

export interface BrowserVoiceOption {
  voiceURI: string;
  name: string;
  lang: string;
  isNeural: boolean;
  score: number;
}

function scoreChineseVoice(v: SpeechSynthesisVoice): number {
  const lang = (v.lang || "").toLowerCase();
  const name = (v.name || "").toLowerCase();
  if (!lang.startsWith("zh") && !lang.includes("cmn") && !/chinese|中文|普通话|国语|粤语/.test(name)) {
    return -1;
  }
  let score = 20;
  if (lang === "zh-cn" || lang === "cmn-hans-cn") score += 25;
  else if (lang.startsWith("zh-tw") || lang.startsWith("zh-hk")) score += 10;

  if (name.includes("natural") || name.includes("online")) score += 60;
  if (name.includes("xiaoxiao") || name.includes("晓晓")) score += 25;
  else if (name.includes("yunxi") || name.includes("云希")) score += 22;
  else if (name.includes("xiaoyi") || name.includes("晓伊") || name.includes("yunjian") || name.includes("yunyang")) score += 18;
  else if (name.includes("google") && (name.includes("普通话") || name.includes("mandarin") || lang === "zh-cn")) score += 45;
  else if (name.includes("tingting") || name.includes("ting-ting") || name.includes("siri")) score += 35;

  if (!v.localService) score += 12;
  return score;
}

export async function loadChineseBrowserVoices(): Promise<BrowserVoiceOption[]> {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return [];
  let raw = window.speechSynthesis.getVoices();
  if (raw.length === 0) {
    raw = await new Promise<SpeechSynthesisVoice[]>((resolve) => {
      const done = () => {
        window.speechSynthesis.removeEventListener("voiceschanged", done);
        resolve(window.speechSynthesis.getVoices());
      };
      window.speechSynthesis.addEventListener("voiceschanged", done);
      window.setTimeout(done, 450);
    });
  }
  const options: BrowserVoiceOption[] = [];
  for (const v of raw) {
    const sc = scoreChineseVoice(v);
    if (sc > 0) {
      options.push({
        voiceURI: v.voiceURI,
        name: v.name,
        lang: v.lang,
        isNeural: /natural|online|google|siri/i.test(v.name) || !v.localService,
        score: sc,
      });
    }
  }
  options.sort((a, b) => b.score - a.score || a.name.localeCompare(b.name));
  return options;
}

export function splitSpeechChunks(rawText: string, maxLen = 120): string[] {
  const clean = (rawText || "")
    .replace(/https?:\/\/\S+/g, "")
    .replace(/\[?#\d+\]?/g, "")
    .replace(/[*#`_~|>]+/g, " ")
    .replace(/\s{2,}/g, " ")
    .trim();
  if (!clean) return [];
  if (clean.length <= maxLen) return [clean];

  const sentences = clean.split(/(?<=[。！？!?；;\n])/);
  const chunks: string[] = [];
  let buf = "";

  for (const part of sentences) {
    const s = part.trim();
    if (!s) continue;
    if ((buf + s).length <= maxLen) {
      buf += s;
    } else {
      if (buf) chunks.push(buf);
      if (s.length <= maxLen) {
        buf = s;
      } else {
        // Further split extra-long clauses by comma
        const subParts = s.split(/(?<=[，,、：:])/);
        let subBuf = "";
        for (const sp of subParts) {
          if ((subBuf + sp).length <= maxLen) {
            subBuf += sp;
          } else {
            if (subBuf) chunks.push(subBuf);
            subBuf = sp.slice(0, maxLen);
          }
        }
        buf = subBuf;
      }
    }
  }
  if (buf) chunks.push(buf);
  return chunks;
}

let activeBrowserUtterSeq = 0;

export function cancelBrowserSpeech(): void {
  activeBrowserUtterSeq += 1;
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
}

export async function speakWithSmartBrowserTTS(
  text: string,
  opts: {
    rate?: number;
    preferredVoiceURI?: string;
    onEnd?: () => void;
    onError?: (err: string) => void;
  } = {},
): Promise<{ voiceName: string; isNeural: boolean }> {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) {
    throw new Error("当前浏览器不支持本地语音朗读，可在语音设置中配置硅基流动云端语音");
  }
  cancelBrowserSpeech();
  const seq = activeBrowserUtterSeq;
  const chunks = splitSpeechChunks(text);
  if (chunks.length === 0) {
    opts.onEnd?.();
    return { voiceName: "默认语音", isNeural: false };
  }

  await loadChineseBrowserVoices();
  if (seq !== activeBrowserUtterSeq) return { voiceName: "", isNeural: false };

  const allVoices = window.speechSynthesis.getVoices();
  const storedUri = opts.preferredVoiceURI || window.localStorage.getItem(BROWSER_VOICE_STORAGE_KEY) || "";
  let chosen: SpeechSynthesisVoice | undefined;
  if (storedUri) {
    chosen = allVoices.find((v) => v.voiceURI === storedUri || v.name === storedUri);
  }
  if (!chosen) {
    let bestScore = -1;
    for (const v of allVoices) {
      const sc = scoreChineseVoice(v);
      if (sc > bestScore) {
        bestScore = sc;
        chosen = v;
      }
    }
  }

  const rate = Math.max(0.65, Math.min(1.6, opts.rate ?? 1.02));
  const isNeural = Boolean(chosen && (/natural|online|google|siri/i.test(chosen.name) || !chosen.localService));

  const speakIndex = (idx: number) => {
    if (seq !== activeBrowserUtterSeq) return;
    if (idx >= chunks.length) {
      opts.onEnd?.();
      return;
    }
    const u = new SpeechSynthesisUtterance(chunks[idx]);
    u.lang = chosen?.lang || "zh-CN";
    if (chosen) u.voice = chosen;
    u.rate = rate;
    u.onend = () => {
      if (seq !== activeBrowserUtterSeq) return;
      speakIndex(idx + 1);
    };
    u.onerror = (ev) => {
      if (seq !== activeBrowserUtterSeq) return;
      if (ev.error === "canceled" || ev.error === "interrupted") return;
      opts.onError?.(ev.error || "浏览器语音播放中断");
    };
    window.speechSynthesis.speak(u);
  };

  speakIndex(0);
  return { voiceName: chosen?.name || "系统中文语音", isNeural };
}
