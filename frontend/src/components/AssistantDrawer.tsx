import { Dictation } from "./Dictation";
import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  ArrowUpRight,
  Bookmark,
  Brain,
  Check,
  Compass,
  Filter,
  Headphones,
  Plus,
  RefreshCw,
  Send,
  Sparkles,
  Square,
  Trash2,
  Volume2,
  X,
} from "lucide-react";
import { api } from "../api";
import { cancelBrowserSpeech, speakWithSmartBrowserTTS } from "../lib/speech";
import type {
  AssistantAction,
  AssistantMessage,
  BriefingArticle,
  PreferenceMemory,
  VoiceSettingsPublic,
} from "../types";
import { HelpTip } from "./HelpTip";
import { RichMessage } from "./RichMessage";

interface Props {
  open: boolean;
  initialQuestion?: string | null;
  onClearInitialQuestion?: () => void;
  focusedOpportunity?: BriefingArticle | null;
  items?: BriefingArticle[];
  voice?: VoiceSettingsPublic;
  memory?: PreferenceMemory;
  onClearFocus: () => void;
  onSelectOpportunity: (id: number) => void;
  onApplyBoardSearch?: (query: string) => void;
  onDiscoverGoal?: (goal: string) => void;
  onOpenSettings: (tab: "llm" | "voice" | "notify" | "mobile" | "integrations" | "health" | "profile") => void;
  onClose: () => void;
  onToast: (msg: string) => void;
}

const DEFAULT_PROMPTS = [
  "盘点我库里所有机会的地区分布、来源状态与 Top 3 推荐",
  "帮我找一下欧洲或法国值得关注的项目",
  "未来两周内最紧迫的截止机会有哪些？",
  "哪些项目对低 GPA 或 Gap 年最友好，有需要注意的条件吗？",
];

const FOCUSED_PROMPTS = [
  "核对这条机会的硬门槛、资助与潜在风险",
  "结合我的背景，帮我起草一封英文套磁邮件",
  "给我列一个本周可落地的申请准备步骤",
];

export function AssistantDrawer({
  open,
  initialQuestion,
  onClearInitialQuestion,
  focusedOpportunity,
  items = [],
  voice,
  memory,
  onClearFocus,
  onSelectOpportunity,
  onApplyBoardSearch,
  onDiscoverGoal,
  onOpenSettings,
  onClose,
  onToast,
}: Props) {
  const qc = useQueryClient();
  const historyQ = useQuery({
    queryKey: ["assistant-history"],
    queryFn: api.assistantHistory,
    enabled: open,
  });
  const memoryQ = useQuery({
    queryKey: ["memory"],
    queryFn: api.getMemory,
    enabled: open,
  });

  const [input, setInput] = useState("");
  const [interimVoice, setInterimVoice] = useState("");
  const [showMemory, setShowMemory] = useState(false);
  const [noteInput, setNoteInput] = useState("");
  const [briefingText, setBriefingText] = useState("");
  const [speakingKey, setSpeakingKey] = useState<string | null>(null);
  const [autoSpeak, setAutoSpeak] = useState(false);
  const [handsFreeVoice, setHandsFreeVoice] = useState(false);
  const playId = useRef(0);
  const sessionId = useRef(0);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  const messages: AssistantMessage[] = historyQ.data?.messages ?? [];
  const mem = memoryQ.data ?? memory;
  const hasCloudVoice = Boolean(voice?.has_cloud_voice && voice?.provider !== "browser");

  const statusMap = new Map<number, string>();
  for (const it of items) {
    statusMap.set(it.id, it.opportunity?.user_status || it.user_status || "new");
  }

  useEffect(() => {
    if (!open) {
      sessionId.current++;
      setInterimVoice("");
      stopSpeaking();
      return;
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  useEffect(() => {
    if (!open || !scrollRef.current) return;
    scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
  }, [open, messages.length, briefingText, interimVoice]);

  const stopSpeaking = () => {
    playId.current++;
    if (audioRef.current?.src.startsWith("blob:")) URL.revokeObjectURL(audioRef.current.src);
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.src = "";
      audioRef.current = null;
    }
    cancelBrowserSpeech();
    setSpeakingKey(null);
  };

  const speakText = async (text: string, key: string) => {
    if (speakingKey === key) {
      stopSpeaking();
      return;
    }
    stopSpeaking();
    const id = playId.current;
    const clean = text.trim();
    if (!clean) return;
    setSpeakingKey(key);
    try {
      if (hasCloudVoice) {
        const blob = await api.speakTTS({ text: clean });
        if (playId.current !== id) return;
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        audioRef.current = audio;
        audio.onended = () => {
          URL.revokeObjectURL(url);
          if (playId.current === id) setSpeakingKey(null);
        };
        audio.onerror = () => {
          URL.revokeObjectURL(url);
          if (playId.current === id) setSpeakingKey(null);
        };
        await audio.play();
      } else {
        await speakWithSmartBrowserTTS(clean, {
          rate: voice?.speed ?? 1.02,
          onEnd: () => {
            if (playId.current === id) setSpeakingKey(null);
          },
          onError: (msg) => {
            if (playId.current === id) setSpeakingKey(null);
            onToast(`语音播报中断：${msg}`);
          },
        });
      }
    } catch (e) {
      setSpeakingKey(null);
      onToast(`语音播报失败：${(e as Error).message}`);
    }
  };

  const chatMut = useMutation({
    mutationFn: ({ q }: { q: string; session: number; forceSpeak?: boolean }) =>
      api.assistantChat({
        message: q,
        focused_opportunity_id: focusedOpportunity?.id ?? null,
      }),
    onSuccess: (response, request) => {
      if (request.session === sessionId.current && open && (autoSpeak || handsFreeVoice || request.forceSpeak)) {
        void speakText(response.voice_script || response.reply, "auto");
      }
      setInput((v) => (v.trim() === request.q ? "" : v));
      void qc.invalidateQueries({ queryKey: ["assistant-history"] });
    },
    onError: (e: Error) => onToast(e.message),
  });

  useEffect(() => {
    if (!open || !initialQuestion) return;
    const q = initialQuestion.trim();
    onClearInitialQuestion?.();
    if (q) {
      setInput("");
      chatMut.mutate({ q, session: sessionId.current });
    }
  }, [open, initialQuestion]);

  const quickSaveMut = useMutation({
    mutationFn: ({ id, nextStatus }: { id: number; nextStatus: string }) =>
      api.updateOpportunityStatus(id, { user_status: nextStatus }),
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: ["briefing"] });
      void qc.invalidateQueries({ queryKey: ["memory"] });
      onToast(res.user_status === "saved" ? "已收藏该项目" : "已取消收藏");
    },
    onError: (e: Error) => onToast(e.message),
  });

  const briefingMut = useMutation({
    mutationFn: api.assistantBriefingScript,
    onSuccess: (res) => {
      setBriefingText(res.script);
      void speakText(res.script, "morning-briefing");
    },
    onError: (e: Error) => onToast(e.message),
  });

  const clearMut = useMutation({
    mutationFn: api.clearAssistantHistory,
    onSuccess: () => {
      setBriefingText("");
      void qc.invalidateQueries({ queryKey: ["assistant-history"] });
      onToast("已清空对话记录");
    },
    onError: (e: Error) => onToast(e.message),
  });

  const addMemoryMut = useMutation({
    mutationFn: (note: string) => api.updateMemory({ add_note: note }),
    onSuccess: () => {
      setNoteInput("");
      void qc.invalidateQueries({ queryKey: ["memory"] });
      void qc.invalidateQueries({ queryKey: ["briefing"] });
      onToast("已保存个人条件");
    },
    onError: (e: Error) => onToast(e.message),
  });

  const removeNoteMut = useMutation({
    mutationFn: (nextNotes: string[]) => api.updateMemory({ assistant_notes: nextNotes }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["memory"] });
      void qc.invalidateQueries({ queryKey: ["briefing"] });
    },
    onError: (e: Error) => onToast(e.message),
  });

  const rebuildMemMut = useMutation({
    mutationFn: api.rebuildMemory,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["memory"] });
      void qc.invalidateQueries({ queryKey: ["briefing"] });
      onToast("已根据收藏和隐藏记录更新偏好");
    },
    onError: (e: Error) => onToast(e.message),
  });

  const archiveMut = useMutation({
    mutationFn: api.archiveExpired,
    onSuccess: (res) => {
      onToast(res.message);
      void qc.invalidateQueries({ queryKey: ["memory"] });
      void qc.invalidateQueries({ queryKey: ["briefing"] });
      void qc.invalidateQueries({ queryKey: ["sources"] });
    },
    onError: (e: Error) => onToast(e.message),
  });

  const handleSend = (text?: string, forceSpeak = false) => {
    const q = (text ?? input).trim();
    if (!q || chatMut.isPending) return;
    chatMut.mutate({ q, session: sessionId.current, forceSpeak });
  };

  const runAction = (act: AssistantAction) => {
    if (act.type === "filter_board" && act.query && onApplyBoardSearch) {
      onClose();
      onApplyBoardSearch(act.query);
    } else if (act.type === "discover_sources" && act.goal && onDiscoverGoal) {
      onClose();
      onDiscoverGoal(act.goal);
    }
  };

  if (!open) return null;

  const prompts = focusedOpportunity ? FOCUSED_PROMPTS : DEFAULT_PROMPTS;

  return (
    <div className="drawer-backdrop" onClick={onClose} role="dialog" aria-modal="true">
      <aside className="drawer-panel assistant-drawer" onClick={(e) => e.stopPropagation()}>
        {/* Header */}
        <div className="assistant-head">
          <div className="row-between" style={{ gap: 8 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <span className="advisor-badge">
                <Sparkles size={12} /> AI 机会助理
              </span>
              <HelpTip
                title="智能助理"
                items={[
                  { text: "支持多轮连续追问（如「帮我找法国项目」→「第一个怎么申」），以及「语音对话」免手点问答。" },
                ]}
              />
              <button
                type="button"
                className="link-inline-btn"
                onClick={() => onOpenSettings("voice")}
                title="选择听写音色与云端语音服务"
              >
                {hasCloudVoice ? "云端人声已就绪" : "音色与语音设置"}
              </button>
            </div>
            <button type="button" className="btn sm" onClick={onClose}>
              <X size={14} /> 关闭
            </button>
          </div>

          <div className="assistant-tool-row">
            <button
              type="button"
              className={`btn sm ${handsFreeVoice ? "primary" : ""}`}
              onClick={() => {
                const next = !handsFreeVoice;
                setHandsFreeVoice(next);
                setAutoSpeak(next);
                if (!next) stopSpeaking();
                else onToast("已开启连续语音对话：点击底部麦克风说话，说完自动发送并朗读回答");
              }}
              title="开启后，语音听写结束会自动发送问题并用自然口语播报回答"
            >
              <Headphones size={13} />
              {handsFreeVoice ? "语音对话中" : "语音对话"}
            </button>

            <label className="check-row" style={{ fontSize: 12 }}>
              <input
                type="checkbox"
                checked={autoSpeak || handsFreeVoice}
                onChange={(e) => {
                  setAutoSpeak(e.target.checked);
                  if (!e.target.checked) {
                    setHandsFreeVoice(false);
                    stopSpeaking();
                  }
                }}
              />
              自动播报
            </label>

            {speakingKey === "auto" && (
              <button type="button" className="btn sm danger" onClick={stopSpeaking}>
                <Square size={11} /> 停止朗读
              </button>
            )}

            <button
              type="button"
              className={`btn sm ${speakingKey === "morning-briefing" ? "danger" : ""}`}
              disabled={briefingMut.isPending}
              onClick={() => {
                if (speakingKey === "morning-briefing") {
                  stopSpeaking();
                } else {
                  briefingMut.mutate();
                }
              }}
            >
              {speakingKey === "morning-briefing" ? <Square size={12} /> : <Volume2 size={13} />}
              {briefingMut.isPending
                ? "生成简报中…"
                : speakingKey === "morning-briefing"
                  ? "停止播报"
                  : "60秒语音简报"}
            </button>

            <button
              type="button"
              className={`btn sm ${showMemory ? "primary" : ""}`}
              onClick={() => setShowMemory((v) => !v)}
            >
              <Brain size={13} /> 记忆
              {(mem?.assistant_notes?.length ?? 0) + (mem?.liked_keywords?.length ?? 0) > 0
                ? ` (${(mem?.assistant_notes?.length ?? 0) + (mem?.liked_keywords?.length ?? 0)})`
                : ""}
            </button>
            {messages.length > 0 && (
              <button
                type="button"
                className="btn sm"
                disabled={clearMut.isPending}
                onClick={() => clearMut.mutate()}
                title="清空对话历史"
              >
                <Trash2 size={12} /> 清空
              </button>
            )}
          </div>
        </div>

        {/* Collapsible Preference Memory & Forgetting Panel */}
        {showMemory && (
          <div className="memory-panel fade-in">
            <div className="row-between" style={{ marginBottom: 8, flexWrap: "wrap", gap: 6 }}>
              <strong style={{ fontSize: 13 }}>偏好记录</strong>
              <div style={{ display: "flex", gap: 6 }}>
                <button
                  type="button"
                  className="btn sm"
                  disabled={rebuildMemMut.isPending}
                  onClick={() => rebuildMemMut.mutate()}
                >
                  <RefreshCw size={11} className={rebuildMemMut.isPending ? "spin" : ""} /> 重新学习
                </button>
                <button
                  type="button"
                  className="btn sm"
                  disabled={archiveMut.isPending}
                  onClick={() => archiveMut.mutate()}
                >
                  <Archive size={11} /> 归档过期 ({mem?.expired_count ?? 0})
                </button>
              </div>
            </div>

            <div className="memory-tags-row">
              <span className="muted" style={{ fontSize: 11.5 }}>收藏偏好：</span>
              {(mem?.liked_keywords ?? []).length > 0 ? (
                mem!.liked_keywords.map((kw) => (
                  <span key={kw} className="chip ok">+{kw}</span>
                ))
              ) : (
                <span className="muted" style={{ fontSize: 11.5 }}>收藏 1–2 个项目后自动提取</span>
              )}
            </div>

            {(mem?.disliked_keywords ?? []).length > 0 && (
              <div className="memory-tags-row" style={{ marginTop: 6 }}>
                <span className="muted" style={{ fontSize: 11.5 }}>不感兴趣：</span>
                {mem!.disliked_keywords.map((kw) => (
                  <span key={kw} className="chip warn">-{kw}</span>
                ))}
              </div>
            )}

            <div style={{ marginTop: 8 }}>
              <div className="muted" style={{ fontSize: 11.5, marginBottom: 5 }}>
                个人条件（开启偏好共享后，助理可参考）
              </div>
              <div className="memory-notes-list">
                {(mem?.assistant_notes ?? []).map((n, idx) => (
                  <div key={idx} className="memory-note-pill">
                    <span>{n}</span>
                    <button
                      type="button"
                      onClick={() =>
                        removeNoteMut.mutate(
                          (mem?.assistant_notes ?? []).filter((_, i) => i !== idx),
                        )
                      }
                      aria-label="删除记忆"
                    >
                      <X size={11} />
                    </button>
                  </div>
                ))}
              </div>
              <div style={{ display: "flex", gap: 6, marginTop: 6 }}>
                <input
                  className="input"
                  style={{ padding: "6px 10px", fontSize: 12.5 }}
                  value={noteInput}
                  onChange={(e) => setNoteInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && noteInput.trim()) addMemoryMut.mutate(noteInput.trim());
                  }}
                  placeholder="如：雅思6.5、有Python开源项目、不考虑自费…"
                />
                <button
                  type="button"
                  className="btn sm primary"
                  disabled={!noteInput.trim() || addMemoryMut.isPending}
                  onClick={() => addMemoryMut.mutate(noteInput.trim())}
                >
                  <Plus size={12} /> 记住
                </button>
              </div>
            </div>
          </div>
        )}

        {/* 60s Morning Voice Briefing Transcript Card */}
        {briefingText && (
          <div className="voice-briefing-card fade-in">
            <div className="row-between" style={{ marginBottom: 4 }}>
              <span style={{ fontSize: 12, fontWeight: 700, color: "var(--accent-text)" }}>
                朗读简报字幕
              </span>
              <button
                type="button"
                className="link-inline-btn"
                onClick={() => void speakText(briefingText, "morning-briefing")}
              >
                {speakingKey === "morning-briefing" ? "停止播放" : "重听一遍"}
              </button>
            </div>
            <p style={{ margin: 0, fontSize: 12.5, lineHeight: 1.6 }}>{briefingText}</p>
          </div>
        )}

        {/* Focused Opportunity Context Chip */}
        {focusedOpportunity && (
          <div className="focus-opp-banner fade-in">
            <div style={{ minWidth: 0, flex: 1 }}>
              <div style={{ fontSize: 11, fontWeight: 700, color: "var(--accent-text)" }}>
                正在聚焦单条机会（携带详情正文）
              </div>
              <div className="focus-opp-title">
                {focusedOpportunity.card?.headline || focusedOpportunity.card?.title || focusedOpportunity.opportunity?.zh_title || focusedOpportunity.zh_title || focusedOpportunity.title}
              </div>
            </div>
            <button type="button" className="btn sm" onClick={onClearFocus}>
              <X size={12} /> 取消聚焦
            </button>
          </div>
        )}

        {/* Chat Stream */}
        <div className="assistant-messages" ref={scrollRef}>
          {messages.length === 0 && (
            <div className="assistant-empty">
              <p className="muted" style={{ margin: "0 0 12px", fontSize: 13 }}>
                支持按国家/细分方向检索、跨项目对比、起草套磁信及多轮追问。提交申请前请以官方页面为准。
              </p>
              <div className="assistant-prompt-chips">
                {prompts.map((p) => (
                  <button
                    key={p}
                    type="button"
                    className="subtab-btn"
                    onClick={() => handleSend(p)}
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg, idx) => (
            <div key={idx} className={`chat-bubble-wrap ${msg.role}`}>
              <div className={`chat-bubble ${msg.role}`}>
                {msg.role === "assistant" ? (
                  <RichMessage
                    content={msg.content}
                    onSelectOpportunity={(oid) => {
                      onClose();
                      onSelectOpportunity(oid);
                    }}
                  />
                ) : (
                  <div className="chat-text">{msg.content}</div>
                )}

                {msg.role === "assistant" && (
                  <div className="chat-bubble-actions">
                    <button
                      type="button"
                      className="link-inline-btn"
                      onClick={() =>
                        void speakText(msg.voice_script || msg.content, `msg-${idx}`)
                      }
                    >
                      <Volume2 size={12} style={{ verticalAlign: "-2px", marginRight: 3 }} />
                      {speakingKey === `msg-${idx}` ? "停止朗读" : "朗读要点"}
                    </button>
                    {msg.memory_suggestion && (
                      <button
                        type="button"
                        className="link-inline-btn"
                        onClick={() => addMemoryMut.mutate(msg.memory_suggestion!)}
                      >
                        <Check size={12} style={{ verticalAlign: "-2px", marginRight: 2 }} />
                        记住偏好「{msg.memory_suggestion}」
                      </button>
                    )}
                  </div>
                )}

                {(msg.actions?.length ?? 0) > 0 && (
                  <div className="assistant-action-pills">
                    {msg.actions!.map((act, aIdx) => (
                      <button
                        key={aIdx}
                        type="button"
                        className="btn sm"
                        onClick={() => runAction(act)}
                      >
                        {act.type === "filter_board" ? <Filter size={12} /> : <Compass size={12} />}
                        {act.label}
                      </button>
                    ))}
                  </div>
                )}

                {(msg.citations?.length ?? 0) > 0 && (
                  <div className="chat-citations">
                    {msg.citations!.map((c) => {
                      const curSt = statusMap.get(c.id) || "new";
                      const isSaved = curSt === "saved" || curSt === "preparing" || curSt === "applied";
                      return (
                        <div key={c.id} className="citation-card-row">
                          <button
                            type="button"
                            className="citation-card"
                            onClick={() => {
                              onClose();
                              onSelectOpportunity(c.id);
                            }}
                          >
                            <div style={{ minWidth: 0, flex: 1 }}>
                              <div className="citation-title">#{c.id} {c.title}</div>
                              <div className="muted" style={{ fontSize: 11 }}>
                                {c.institution} · 截止 {c.deadline} · 匹配 {c.match_score} 分
                              </div>
                            </div>
                            <ArrowUpRight size={13} />
                          </button>
                          <button
                            type="button"
                            className={`card-star-btn ${isSaved ? "active" : ""}`}
                            title={isSaved ? "已收藏（点击取消）" : "直接收藏此项目"}
                            aria-label="收藏引用项目"
                            disabled={quickSaveMut.isPending}
                            onClick={() =>
                              quickSaveMut.mutate({
                                id: c.id,
                                nextStatus: isSaved ? "new" : "saved",
                              })
                            }
                          >
                            <Bookmark size={13} fill={isSaved ? "currentColor" : "none"} />
                          </button>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          ))}

          {interimVoice && (
            <div className="chat-bubble-wrap user">
              <div className="chat-bubble user" style={{ opacity: 0.78 }}>
                <div className="chat-text">🎙️ {interimVoice}…</div>
              </div>
            </div>
          )}

          {chatMut.isPending && (
            <div className="chat-bubble-wrap assistant">
              <div className="chat-bubble assistant muted">正在检索全库机会并推敲建议…</div>
            </div>
          )}
        </div>

        {/* Quick prompts strip when conversation already started */}
        {messages.length > 0 && (
          <div className="assistant-quick-strip">
            {prompts.slice(0, 2).map((p) => (
              <button
                key={p}
                type="button"
                className="subtab-btn"
                style={{ fontSize: 11.5, padding: "4px 9px" }}
                disabled={chatMut.isPending}
                onClick={() => handleSend(p)}
              >
                {p}
              </button>
            ))}
          </div>
        )}

        {/* Bottom Text + Voice Composer */}
        <div className="assistant-composer">
          <Dictation
            voice={voice}
            mode="chat"
            buttonText={handsFreeVoice ? "开口问" : undefined}
            className={handsFreeVoice ? "primary" : ""}
            onToast={onToast}
            label={handsFreeVoice ? "连续语音提问（说完自动发送并播报）" : "语音输入"}
            beforeStart={stopSpeaking}
            onInterim={setInterimVoice}
            onText={(t) => {
              setInterimVoice("");
              if (handsFreeVoice) {
                handleSend(t, true);
              } else {
                setInput((v) => (v ? v + " " + t : t));
              }
            }}
          />
          <input
            className="input"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                handleSend();
              }
            }}
            placeholder={
              handsFreeVoice
                ? "点击左侧「开口问」直接对话，或在此输入…"
                : focusedOpportunity
                  ? "例如：我需要准备哪些材料？帮我写套磁信"
                  : "例如：帮我找法国的项目 / 那瑞士的呢？"
            }
          />
          <button
            type="button"
            className="btn primary sm"
            disabled={!input.trim() || chatMut.isPending}
            onClick={() => handleSend()}
          >
            <Send size={14} /> 发送
          </button>
        </div>
      </aside>
    </div>
  );
}
