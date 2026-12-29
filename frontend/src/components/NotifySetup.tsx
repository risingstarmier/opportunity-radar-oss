import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCircle2, Clock, Play, Send, ShieldCheck, Trash2 } from "lucide-react";
import { api } from "../api";
import type { NotifySettingsPublic } from "../types";
import { HelpTip } from "./HelpTip";

interface Props {
  notify?: NotifySettingsPublic;
  onToast: (msg: string) => void;
}

const common = ["qq","wecom","dingtalk","feishu","none"];
const channelsMore = ["email","ntfy","bark","discord","slack","telegram","webhook"];

const WEBHOOK_PLACEHOLDERS: Record<string, string> = {
  ntfy: "https://ntfy.sh/你的随机专属主题名（手机装 ntfy App 订阅同名主题即可）",
  bark: "https://api.day.app/你的DeviceKey（iPhone 安装 Bark 获取）",
  discord: "https://discord.com/api/webhooks/...",
  slack: "https://hooks.slack.com/services/...",
  feishu: "https://open.feishu.cn/open-apis/bot/v2/hook/...",
  dingtalk: "https://oapi.dingtalk.com/robot/send?access_token=...",
  wecom: "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=...",
  webhook: "https://your-n8n-or-webhook.example.com/hook",
};

export function NotifySetup({ notify, onToast }: Props) {
  const qc = useQueryClient();
  const [channel, setChannel] = useState<string>(notify?.channel || "none");
  const [webhookUrl, setWebhookUrl] = useState("");
  const [tgToken, setTgToken] = useState("");
  const [tgChatId, setTgChatId] = useState(notify?.telegram_chat_id || "");
  const [smtpHost, setSmtpHost] = useState(notify?.smtp_host || "smtp.gmail.com");
  const [smtpPort, setSmtpPort] = useState(notify?.smtp_port ?? 465);
  const [smtpUser, setSmtpUser] = useState(notify?.smtp_user || "");
  const [smtpPassword, setSmtpPassword] = useState("");
  const [emailTo, setEmailTo] = useState(notify?.email_to || "");
  const [urgentDays, setUrgentDays] = useState(notify?.urgent_days ?? 14);
  const [minMatch, setMinMatch] = useState(notify?.min_match_score ?? 70);
  const [hotOnly, setHotOnly] = useState(Boolean(notify?.include_hot_only));

  // Built-in Autopilot Daily Scheduler
  const [autopilotEnabled, setAutopilotEnabled] = useState(Boolean(notify?.autopilot_enabled));
  const [autopilotTime, setAutopilotTime] = useState(notify?.autopilot_time || "08:00");
  const [autopilotSync, setAutopilotSync] = useState(notify?.autopilot_sync ?? true);
  const [autopilotEnrich, setAutopilotEnrich] = useState(notify?.autopilot_enrich ?? true);
  const [autopilotPush, setAutopilotPush] = useState(notify?.autopilot_push ?? true);

  const [testBanner, setTestBanner] = useState<{ ok: boolean; msg: string } | null>(null);

  useEffect(() => {
    if (!notify) return;
    setChannel(notify.channel || "none");
    setTgChatId(notify.telegram_chat_id || "");
    if (notify.smtp_host) setSmtpHost(notify.smtp_host);
    setSmtpPort(notify.smtp_port ?? 465);
    setSmtpUser(notify.smtp_user || "");
    setEmailTo(notify.email_to || "");
    setUrgentDays(notify.urgent_days ?? 14);
    setMinMatch(notify.min_match_score ?? 70);
    setHotOnly(Boolean(notify.include_hot_only));
    setAutopilotEnabled(Boolean(notify.autopilot_enabled));
    setAutopilotTime(notify.autopilot_time || "08:00");
    setAutopilotSync(notify.autopilot_sync ?? true);
    setAutopilotEnrich(notify.autopilot_enrich ?? true);
    setAutopilotPush(notify.autopilot_push ?? true);
  }, [notify]);

  const channels = notify?.channels ?? {};

  const saveMut = useMutation({
    mutationFn: () =>
      api.updateNotify({
        channel,
        ...(webhookUrl.trim() ? { webhook_url: webhookUrl.trim() } : {}),
        ...(tgToken.trim() ? { telegram_bot_token: tgToken.trim() } : {}),
        telegram_chat_id: tgChatId.trim(),
        ...(channel==="email"?{smtp_host: smtpHost.trim(),
        smtp_port: smtpPort,
        smtp_user: smtpUser.trim(),
        ...(smtpPassword.trim() ? { smtp_password: smtpPassword.trim() } : {}),
        email_to: emailTo.trim()}:{}),
        urgent_days: urgentDays,
        min_match_score: minMatch,
        include_hot_only: hotOnly,
        autopilot_enabled: autopilotEnabled,
        autopilot_time: autopilotTime,
        autopilot_sync: autopilotSync,
        autopilot_enrich: autopilotEnrich,
        autopilot_push: autopilotPush,
      }),
    onSuccess: () => {
      setWebhookUrl("");
      setTgToken("");
      setSmtpPassword("");
      onToast("通知设置已保存");
      void qc.invalidateQueries({ queryKey: ["settings"] });
      void qc.invalidateQueries({ queryKey: ["briefing"] });
    },
    onError: (e: Error) => onToast(e.message),
  });

  const clearMut = useMutation({
    mutationFn: () => api.updateNotify({ channel: "none", clear_secret: true }),
    onSuccess: () => {
      setChannel("none");
      setWebhookUrl("");
      setTgToken("");
      setSmtpPassword("");
      setTestBanner(null);
      onToast("已清除本地推送密钥并关闭外推");
      void qc.invalidateQueries({ queryKey: ["settings"] });
    },
    onError: (e: Error) => onToast(e.message),
  });

  const testMut = useMutation({
    mutationFn: () =>
      api.testNotify({
        channel,
        ...(webhookUrl.trim() ? { webhook_url: webhookUrl.trim() } : {}),
        ...(tgToken.trim() ? { telegram_bot_token: tgToken.trim() } : {}),
        ...(tgChatId.trim() ? { telegram_chat_id: tgChatId.trim() } : {}),
        ...(smtpHost.trim() ? { smtp_host: smtpHost.trim() } : {}),
        smtp_port: smtpPort,
        ...(smtpUser.trim() ? { smtp_user: smtpUser.trim() } : {}),
        ...(smtpPassword.trim() ? { smtp_password: smtpPassword.trim() } : {}),
        ...(emailTo.trim() ? { email_to: emailTo.trim() } : {}),
      }),
    onSuccess: (res) => {
      setTestBanner({ ok: res.ok, msg: res.message });
      onToast(res.message);
    },
    onError: (e: Error) => {
      setTestBanner({ ok: false, msg: e.message });
      onToast(e.message);
    },
  });

  const digestMut = useMutation({
    mutationFn: api.sendNotifyDigest,
    onSuccess: (res) => {
      setTestBanner({
        ok: res.ok,
        msg: `${res.message}（推送精选 ${res.pushed_count} 条，紧迫截止 ${res.urgent_count} 条）`,
      });
      onToast("已发送今日高匹配与截止简报！");
    },
    onError: (e: Error) => {
      setTestBanner({ ok: false, msg: e.message });
      onToast(e.message);
    },
  });

  const autopilotNowMut = useMutation({
    mutationFn: api.runAutopilot,
    onSuccess: (res) => {
      setTestBanner({ ok: res.ok, msg: res.message });
      onToast(res.message);
      void qc.invalidateQueries({ queryKey: ["settings"] });
      void qc.invalidateQueries({ queryKey: ["daily-reports"] });
      void qc.invalidateQueries({ queryKey: ["briefing"] });
    },
    onError: (e: Error) => {
      setTestBanner({ ok: false, msg: e.message });
      onToast(e.message);
    },
  });

  const isWebhook = channel in WEBHOOK_PLACEHOLDERS;
  const isTelegram = channel === "telegram";
  const isEmail = channel === "email";
  const qq = isEmail && smtpHost === "smtp.qq.com" && smtpPort === 465;
  const savedMail = notify?.has_smtp_password && notify.smtp_host===smtpHost.trim() && notify.smtp_user===smtpUser.trim();
  const [other,setOther] = useState(false);
  const pick = (key:string) => {
    const next = key==="qq"?"email":key;
    if (next!==channel) {setWebhookUrl("");setTgToken("");setSmtpPassword("");}
    if(key==="qq" && !qq){
      setSmtpHost("smtp.qq.com");setSmtpPort(465);setSmtpPassword("");
      if(!smtpUser.endsWith("@qq.com"))setSmtpUser("");
    } else if(key==="email" && qq) {
      setSmtpHost("");setSmtpPassword("");
    }
    setChannel(next);setTestBanner(null);
  };
  const incomplete = isEmail ? !smtpHost.trim() || !smtpUser.trim() || !emailTo.trim() || (!savedMail && !smtpPassword.trim())
    : isWebhook ? !webhookUrl.trim() && !(notify?.has_webhook_url && notify.channel===channel)
    : isTelegram ? !tgChatId.trim() || !(tgToken.trim() || notify?.has_telegram_token) : false;
  const channelButton = (id:string) => {
    const selected=(qq?"qq":channel)===id;
    const meta=channels[id];
    const name=({qq:"QQ 邮箱",wecom:"企业微信",dingtalk:"钉钉",feishu:"飞书",none:"不推送",email:"其他邮箱",ntfy:"ntfy",bark:"Bark"} as Record<string,string>)[id] || meta?.label;
    return <button type="button" key={id} className={"subtab-btn "+(selected?"active":"")}
      aria-pressed={selected} onClick={()=>pick(id)}>{name}</button>;
  };

  return (
    <div className="ai-setup-stack">
      <div>
        <strong>1　选择接收方式</strong>
        <div className="source-options">
          {common.map(channelButton)}
          <button className="subtab-btn" onClick={()=>setOther(!other)}>{other?"收起":"其他渠道"}</button>
        </div>
        {(other || (!qq && channelsMore.includes(channel))) &&
          <div className="source-options">{channelsMore.map(channelButton)}</div>}
        <p className="guide-line">{channel==="none"?"仅在本机查看。选择邮箱或群聊后，可先发一条测试消息。":
          qq?"在 QQ 邮箱网页版开启 SMTP 并生成授权码。填写发件邮箱、授权码和收件邮箱。这里使用授权码，请勿填写登录密码。":
          ["wecom","dingtalk","feishu"].includes(channel)?
          "在目标群的设置中添加群机器人，复制 Webhook 地址粘贴到下方。群成员都能看到简报。"+(channel==="dingtalk"?"如需安全关键词，可用「机会雷达」。":""):
          isEmail?"填写邮箱服务商提供的 SMTP 参数与授权码。":channels[channel]?.desc}</p>
      </div>
      {isEmail && (
        <div className="ai-step2-box">
          <div className="settings-grid-2">
            {!qq && <><div className="field-block">
              <label className="field-label">SMTP 服务器（如 smtp.gmail.com / smtp.qq.com）</label>
              <input
                className="input"
                value={smtpHost}
                onChange={(e) => setSmtpHost(e.target.value)}
                placeholder="smtp.gmail.com 或 smtp.qq.com"
              />
            </div>
            <div className="field-block">
              <label className="field-label">端口（465 SSL / 587 TLS）</label>
              <input
                className="input"
                type="number"
                value={smtpPort}
                onChange={(e) => setSmtpPort(Number(e.target.value) || 465)}
              />
            </div>
            </>}
            <div className="field-block">
              <label className="field-label">发件邮箱账号</label>
              <input
                className="input"
                value={smtpUser}
                onChange={(e) => setSmtpUser(e.target.value)}
                placeholder="you@example.com"
              />
            </div>
            <div className="field-block">
              <label className="field-label">
                应用专用密码 / SMTP 授权码
                {savedMail && (
                  <span className="chip ok" style={{ marginLeft: 6 }}>
                    已保存 {notify.smtp_password_masked}
                  </span>
                )}
              </label>
              <input
                className="input"
                type="password"
                value={smtpPassword}
                onChange={(e) => setSmtpPassword(e.target.value)}
                placeholder={savedMail ? "已保存（留空继续使用）" : "粘贴邮箱授权码"}
              />
            </div>
          </div>
          <div className="field-block" style={{ marginTop: 10 }}>
            <label className="field-label">收件邮箱（可填自己邮箱）</label>
            <input
              className="input"
              value={emailTo}
              onChange={(e) => setEmailTo(e.target.value)}
              placeholder="receiver@example.com"
            />
          </div>
        </div>
      )}

      {isWebhook && (
        <div className="ai-step2-box">
          <div className="field-block">
            <label className="field-label">
              {channels[channel]?.label} 地址
              {notify?.has_webhook_url && notify.channel === channel && (
                <span className="chip ok" style={{ marginLeft: 8 }}>
                  已配置 {notify.webhook_url_masked}
                </span>
              )}
            </label>
            <input
              className="input"
              type="password"
              value={webhookUrl}
              onChange={(e) => setWebhookUrl(e.target.value)}
              placeholder={
                notify?.has_webhook_url && notify.channel === channel
                  ? "已保存（留空继续使用，粘贴新地址可覆盖）"
                  : WEBHOOK_PLACEHOLDERS[channel]
              }
            />
          </div>
        </div>
      )}

      {isTelegram && (
        <div className="ai-step2-box">
          <div className="settings-grid-2">
            <div className="field-block">
              <label className="field-label">
                Telegram Bot Token
                {notify?.has_telegram_token && (
                  <span className="chip ok" style={{ marginLeft: 6 }}>
                    {notify.telegram_token_masked}
                  </span>
                )}
              </label>
              <input
                className="input"
                type="password"
                value={tgToken}
                onChange={(e) => setTgToken(e.target.value)}
                placeholder={
                  notify?.has_telegram_token ? "已保存（留空继续使用）" : "123456:ABC-DEF..."
                }
              />
            </div>
            <div className="field-block">
              <label className="field-label">Chat ID（数字或 @channel）</label>
              <input
                className="input"
                value={tgChatId}
                onChange={(e) => setTgChatId(e.target.value)}
                placeholder="例如：123456789 或 @my_channel"
              />
            </div>
          </div>
        </div>
      )}

      <strong>2　设置早报时间</strong>
      <span className="muted">默认每天 08:00，按服务所在电脑的时间执行。开启定时后，请保持服务运行。</span>
      {/* Built-in Daily Autopilot Card */}
      <div className="autopilot-card">
        <div className="row-between" style={{ gap: 10, flexWrap: "wrap" }}>
          <label className="check-row" style={{ fontWeight: 700, fontSize: 13.5 }}>
            <input
              type="checkbox"
              checked={autopilotEnabled}
              onChange={(e) => setAutopilotEnabled(e.target.checked)}
            />
            <Clock size={14} color="var(--accent)" />
            <span>每天生成早报</span>
            <HelpTip title="定时发送" items={[{ text: "到达设定时间时，后台服务需要保持运行。" }]} />
          </label>
          <button
            type="button"
            className="btn sm"
            disabled={autopilotNowMut.isPending}
            onClick={() => {if(confirm("按上次保存的设置执行，可能向已保存的收件人发送简报。继续吗？"))autopilotNowMut.mutate();}}
            title="按当前设置执行，可能发送通知"
          >
            <Play size={11} /> {autopilotNowMut.isPending ? "定时任务执行中…" : "立即执行"}
          </button>
        </div>

        <div className="autopilot-controls">
          <div className="field-block" style={{ maxWidth: 160 }}>
            <label className="field-label">每日触发时间（本地）</label>
            <input
              className="input"
              type="time"
              value={autopilotTime}
              onChange={(e) => setAutopilotTime(e.target.value || "08:00")}
            />
          </div>
          <label className="check-row">
            <input type="checkbox" checked={autopilotSync} onChange={(e) => setAutopilotSync(e.target.checked)} />
            <span>自动同步全部来源</span>
          </label>
          <label className="check-row">
            <input type="checkbox" checked={autopilotEnrich} onChange={(e) => setAutopilotEnrich(e.target.checked)} />
            <span>为新项目生成摘要（可能收费）</span>
          </label>
          <label className="check-row">
            <input type="checkbox" checked={channel!=="none" && autopilotPush} disabled={channel==="none"} onChange={(e) => setAutopilotPush(e.target.checked)} />
            <span>发送到所选渠道</span>
          </label>
        </div>

        {notify?.last_autopilot_summary && (
          <div className="muted" style={{ fontSize: 11.5 }}>
            上次定时任务（{notify.last_attempt_date || notify.last_autopilot_date}）：{notify.last_autopilot_summary}
          </div>
        )}
      </div>

      {channel !== "none" && (
        <details className="guide-line"><summary>筛选要发送的项目</summary>
          <div className="settings-grid-2">
            <div className="field-block">
              <label className="field-label">提前几天提醒</label>
              <input
                className="input"
                type="number"
                min={1}
                max={60}
                value={urgentDays}
                onChange={(e) => setUrgentDays(Number(e.target.value) || 14)}
              />
            </div>
            <div className="field-block">
              <label className="field-label">最低匹配分（0–100）</label>
              <input
                className="input"
                type="number"
                min={0}
                max={100}
                value={minMatch}
                onChange={(e) => setMinMatch(Number(e.target.value))}
              />
            </div>
          </div>
          <label className="check-row">
            <input
              type="checkbox"
              checked={hotOnly}
              onChange={(e) => setHotOnly(e.target.checked)}
            />
            <span>仅推送高热度和即将截止的项目</span>
          </label>
        </details>
      )}
      <strong>3　{channel==="none"?"保存设置":"确认收件人，测试并保存"}</strong>
      {incomplete && <span className="muted">请补全当前渠道的接收信息。</span>}
      {testBanner && (
        <div className={`test-banner ${testBanner.ok ? "ok" : "err"}`}>{testBanner.msg}</div>
      )}

      {notify?.last_sent_at && (
        <div className="muted" style={{ fontSize: 12, display: "flex", alignItems: "center", gap: 6 }}>
          <ShieldCheck size={13} /> 上次推送：{notify.last_status}
        </div>
      )}

      <div className="settings-footer" style={{ flexWrap: "wrap" }}>
        {notify?.configured && (
          <button
            type="button"
            className="btn sm danger"
            disabled={clearMut.isPending}
            onClick={() => clearMut.mutate()}
            style={{ marginRight: "auto" }}
          >
            <Trash2 size={12} /> 清除密钥
          </button>
        )}
        {channel !== "none" && (
          <>
            <button
              type="button"
              className="btn sm"
              disabled={testMut.isPending || incomplete}
              onClick={() => testMut.mutate()}
            >
              <Bell size={13} /> {testMut.isPending ? "测试中…" : "发测试消息"}
            </button>
            {notify?.configured && notify.channel === channel && (
              <button
                type="button"
                className="btn sm"
                disabled={digestMut.isPending}
                onClick={() => {if(confirm("将发送给上次保存的收件人。继续吗？"))digestMut.mutate();}}
              >
                <Send size={13} /> {digestMut.isPending ? "推送中…" : "立即推送简报"}
              </button>
            )}
          </>
        )}
        <button
          type="button"
          className="btn primary sm"
          disabled={saveMut.isPending || (incomplete && autopilotEnabled && autopilotPush)}
          onClick={() => saveMut.mutate()}
        >
          <CheckCircle2 size={13} /> {saveMut.isPending ? "保存中…" : "保存推送与定时计划"}
        </button>
      </div>
    </div>
  );
}
