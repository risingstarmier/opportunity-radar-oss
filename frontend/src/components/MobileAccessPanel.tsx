import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  CloudDownload,
  Copy,
  ExternalLink,
  Globe,
  KeyRound,
  Lock,
  QrCode,
  RefreshCw,
  ShieldCheck,
  Smartphone,
  Wifi,
} from "lucide-react";
import { api } from "../api";

interface Props {
  onToast: (msg: string) => void;
}

type PlanTab = "lan" | "tunnel" | "snapshot";

export function MobileAccessPanel({ onToast }: Props) {
  const qc = useQueryClient();
  const [plan, setPlan] = useState<PlanTab>("lan");
  const [usePairTicket, setUsePairTicket] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const netQ = useQuery({
    queryKey: ["mobile-network", usePairTicket],
    queryFn: () => api.mobileNetwork(usePairTicket),
  });

  const cfg = netQ.data?.settings;
  const env = netQ.data?.environment;
  const optA = netQ.data?.option_a_lan;
  const optB = netQ.data?.option_b_tunnel;
  const optC = netQ.data?.option_c_snapshot;

  const [remoteMode, setRemoteMode] = useState<"readonly" | "pin_required" | "local_only">("readonly");
  const [pinDraft, setPinDraft] = useState("");
  const [allowAdmin, setAllowAdmin] = useState(false);
  const [customUrl, setCustomUrl] = useState("");
  const [autoExport, setAutoExport] = useState(true);
  const [includeStatus, setIncludeStatus] = useState(true);

  useEffect(() => {
    if (!cfg) return;
    setRemoteMode(cfg.remote_mode);
    setAllowAdmin(cfg.allow_remote_admin);
    setCustomUrl(cfg.custom_public_url || "");
    setAutoExport(cfg.auto_export_snapshot);
    setIncludeStatus(cfg.snapshot_include_status);
  }, [cfg]);

  const saveMut = useMutation({
    mutationFn: (payload: Parameters<typeof api.updateMobileSettings>[0]) =>
      api.updateMobileSettings(payload),
    onSuccess: () => {
      setPinDraft("");
      onToast("手机访问设置已保存");
      void qc.invalidateQueries({ queryKey: ["mobile-network"] });
      void qc.invalidateQueries({ queryKey: ["mobile-session"] });
    },
    onError: (e: Error) => onToast(e.message),
  });

  const exportSiteMut = useMutation({
    mutationFn: () => api.exportMobileSite(),
    onSuccess: (res) => {
      onToast(`已生成静态手机站（共 ${res.count} 条机会）`);
      void qc.invalidateQueries({ queryKey: ["mobile-network"] });
    },
    onError: (e: Error) => onToast(e.message),
  });

  const copyText = async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      onToast("已复制到剪贴板");
      window.setTimeout(() => setCopiedKey((cur) => (cur === key ? null : cur)), 2000);
    } catch {
      onToast("复制失败，请手动选中复制");
    }
  };

  return (
    <div className="ai-setup-stack">
      {/* 1. Shared Security Gate */}
      <div className="mobile-sec-card">
        <div className="row-between" style={{ gap: 8, flexWrap: "wrap", marginBottom: 8 }}>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 6, fontWeight: 650, fontSize: 14 }}>
            <ShieldCheck size={16} color="var(--accent)" /> 手机访问门禁（电脑本机始终免密）
          </div>
          {cfg?.has_pin ? (
            <span className="chip ok" style={{ fontSize: 11.5 }}>已设置访问口令</span>
          ) : (
            <span className="chip" style={{ fontSize: 11.5 }}>未设口令 · 默认只读保护</span>
          )}
        </div>

        <div className="mobile-mode-grid" role="group" aria-label="手机访问权限模式">
          {[
            {
              key: "readonly" as const,
              title: "免密只读 · 口令解锁收藏",
              desc: "手机打开即可浏览与搜索；输入口令或扫配对码后可收藏、标记进度",
            },
            {
              key: "pin_required" as const,
              title: "必须输入口令",
              desc: "适合公网隧道或校园网；未验证前不展示任何机会数据",
            },
            {
              key: "local_only" as const,
              title: "仅限电脑本机",
              desc: "关闭局域网与远程手机直连（仍可使用方案三离线快照）",
            },
          ].map((m) => (
            <button
              key={m.key}
              type="button"
              className={`region-card ${remoteMode === m.key ? "active" : ""}`}
              style={{ textAlign: "left", padding: "10px 12px" }}
              onClick={() => setRemoteMode(m.key)}
            >
              <strong style={{ fontSize: 13 }}>{m.title}</strong>
              <span className="muted" style={{ fontSize: 11.5, display: "block", marginTop: 3, lineHeight: 1.45 }}>
                {m.desc}
              </span>
            </button>
          ))}
        </div>

        <div className="mobile-pin-row">
          <div style={{ flex: "1 1 210px", minWidth: 0 }}>
            <input
              className="input"
              type="password"
              value={pinDraft}
              onChange={(e) => setPinDraft(e.target.value)}
              placeholder={cfg?.has_pin ? "输入新口令可更换（留空保持原口令）" : "设置 4–16 位手机访问口令（如 246810）"}
            />
          </div>
          <button
            type="button"
            className="btn primary sm"
            disabled={saveMut.isPending}
            onClick={() =>
              saveMut.mutate({
                remote_mode: remoteMode,
                pin: pinDraft.trim() || undefined,
                allow_remote_admin: allowAdmin,
              })
            }
          >
            <KeyRound size={13} /> 保存门禁设置
          </button>
          {cfg?.has_pin && (
            <button
              type="button"
              className="btn sm"
              disabled={saveMut.isPending}
              onClick={() => saveMut.mutate({ clear_pin: true })}
            >
              清除口令
            </button>
          )}
        </div>

        <label className="check-row" style={{ marginTop: 8, fontSize: 12.5 }}>
          <input
            type="checkbox"
            checked={allowAdmin}
            onChange={(e) => {
              const v = e.target.checked;
              setAllowAdmin(v);
              saveMut.mutate({ allow_remote_admin: v });
            }}
          />
          允许已解锁的手机增删信源与查看系统设置（默认关闭，防止手机误触配置）
        </label>
      </div>

      {/* 2. Three User-Selectable Delivery Plans */}
      <div>
        <div className="field-label" style={{ marginBottom: 8 }}>
          选择适合你的手机连接方案（三种方案可同时开启或按需任选）
        </div>
        <div className="mobile-plan-tabs" role="tablist" aria-label="三种手机访问方案">
          <button
            type="button"
            role="tab"
            aria-selected={plan === "lan"}
            className={`subtab-btn ${plan === "lan" ? "active" : ""}`}
            onClick={() => setPlan("lan")}
          >
            <Wifi size={13} /> 方案一 · 同 Wi-Fi 扫码
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={plan === "tunnel"}
            className={`subtab-btn ${plan === "tunnel" ? "active" : ""}`}
            onClick={() => setPlan("tunnel")}
          >
            <Globe size={13} /> 方案二 · 异地 5G 直连
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={plan === "snapshot"}
            className={`subtab-btn ${plan === "snapshot" ? "active" : ""}`}
            onClick={() => setPlan("snapshot")}
          >
            <CloudDownload size={13} /> 方案三 · 关机离线/云端快照
          </button>
        </div>
      </div>

      {/* PLAN A: Same-Wi-Fi LAN */}
      {plan === "lan" && env?.windows_desktop && !optA?.ready && (
        <div className="mobile-plan-card fade-in">
          <strong>局域网访问已关闭</strong>
          <p className="muted">
            {env.lan_listener
              ? "在上方设置手机访问口令并保存，再用同一网络的手机扫码。"
              : "请先在上方设置访问口令并保存，然后在 Windows 控制窗口选择本机地址，开启手机访问。"}
          </p>
        </div>
      )}
      {plan === "lan" && (!env?.windows_desktop || optA?.ready) && (
        <div className="mobile-plan-card fade-in">
          <div className="mobile-qr-layout">
            <div className="mobile-qr-box">
              {optA?.qr_svg ? (
                <div className="qr-svg-wrap" dangerouslySetInnerHTML={{ __html: optA.qr_svg }} />
              ) : (
                <div className="qr-placeholder muted">未检测到局域网 IP</div>
              )}
              <button
                type="button"
                className="btn sm"
                style={{ width: "100%", justifyContent: "center" }}
                onClick={() => {
                  setUsePairTicket(true);
                  void netQ.refetch();
                  onToast("已刷新 10 分钟免输口令配对码");
                }}
              >
                <QrCode size={13} /> {usePairTicket ? "刷新免输配对码" : "生成免输口令配对码"}
              </button>
            </div>

            <div style={{ flex: 1, minWidth: 0 }}>
              <strong style={{ fontSize: 14.5 }}>同一 Wi-Fi / 手机热点局域网直连</strong>
              <p className="muted" style={{ fontSize: 12.5, margin: "4px 0 10px" }}>
                电脑需保持运行。手机连入同一可信网络后扫码，能否收藏和修改进度取决于上方权限。
              </p>

              <div className="mobile-cmd-box">
                <code className="mobile-url-code">{optA?.scan_url || "正在检测局域网地址…"}</code>
                {optA?.scan_url && (
                  <button
                    type="button"
                    className="btn sm"
                    onClick={() => void copyText("lan-url", optA.scan_url)}
                  >
                    {copiedKey === "lan-url" ? <Check size={13} /> : <Copy size={13} />} 复制链接
                  </button>
                )}
              </div>

              {env?.windows_desktop ? null : env?.is_wsl ? (
                <div className="guide-line" style={{ marginTop: 10 }}>
                  <div style={{ fontWeight: 600, marginBottom: 4 }}>
                    当前运行在 Windows + WSL2：首次开启局域网访问需在 Windows PowerShell（管理员）执行一次端口桥接：
                  </div>
                  <div className="mobile-cmd-box">
                    <code>{optA?.wsl_enable_ps1}</code>
                    <button
                      type="button"
                      className="btn sm"
                      onClick={() => optA && void copyText("wsl-on", optA.wsl_enable_ps1)}
                    >
                      {copiedKey === "wsl-on" ? <Check size={13} /> : <Copy size={13} />} 复制开启命令
                    </button>
                  </div>
                  <details style={{ marginTop: 6, fontSize: 12 }}>
                    <summary style={{ cursor: "pointer" }}>不用时如何一键关闭端口转发？</summary>
                    <div className="mobile-cmd-box" style={{ marginTop: 6 }}>
                      <code>{optA?.wsl_disable_ps1}</code>
                      <button
                        type="button"
                        className="btn sm"
                        onClick={() => optA && void copyText("wsl-off", optA.wsl_disable_ps1)}
                      >
                        复制关闭命令
                      </button>
                    </div>
                  </details>
                </div>
              ) : (
                <div className="guide-line" style={{ marginTop: 10 }}>
                  <div style={{ fontWeight: 600, marginBottom: 4 }}>
                    Linux / macOS 开启局域网监听启动命令：
                  </div>
                  <div className="mobile-cmd-box">
                    <code>{optA?.linux_mac_cmd}</code>
                    <button
                      type="button"
                      className="btn sm"
                      onClick={() => optA && void copyText("nix-lan", optA.linux_mac_cmd)}
                    >
                      {copiedKey === "nix-lan" ? <Check size={13} /> : <Copy size={13} />} 复制
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* PLAN B: Tailscale / Cloudflare 5G Remote */}
      {plan === "tunnel" && (
        <div className="mobile-plan-card fade-in">
          <div className="mobile-qr-layout">
            {optB?.qr_svg && (
              <div className="mobile-qr-box">
                <div className="qr-svg-wrap" dangerouslySetInnerHTML={{ __html: optB.qr_svg }} />
                <button
                  type="button"
                  className="btn sm"
                  style={{ width: "100%", justifyContent: "center" }}
                  onClick={() => {
                    setUsePairTicket(true);
                    void netQ.refetch();
                    onToast("已生成带免输配对票据的二维码");
                  }}
                >
                  <QrCode size={13} /> 免输配对码
                </button>
              </div>
            )}

            <div style={{ flex: 1, minWidth: 0 }}>
              <strong style={{ fontSize: 14.5 }}>异地 5G 全功能加密访问（自带 HTTPS 解锁手机麦克风语音）</strong>
              <p className="muted" style={{ fontSize: 12.5, margin: "4px 0 10px" }}>
                出门在外用蜂窝流量随时连回电脑，无需公网 IP 与域名备案。填好你的 Tailscale 或 Cloudflare 地址后即可直接生成配对二维码：
              </p>

              <div className="probe-row" style={{ marginBottom: 10 }}>
                <input
                  className="input"
                  value={customUrl}
                  onChange={(e) => setCustomUrl(e.target.value)}
                  placeholder="粘贴你的 Tailscale / Cloudflare HTTPS 地址（如 https://my-pc.ts.net）"
                />
                <button
                  type="button"
                  className="btn sm primary"
                  disabled={saveMut.isPending}
                  onClick={() => saveMut.mutate({ custom_public_url: customUrl.trim() })}
                >
                  保存并生成二维码
                </button>
              </div>

              <div className="settings-grid-2" style={{ gap: 10 }}>
                <div className="guide-line" style={{ margin: 0 }}>
                  <strong>方式 B1 · Tailscale 私人组网（最推荐）</strong>
                  <ol style={{ margin: "6px 0", paddingLeft: 18, fontSize: 12.5, lineHeight: 1.6 }}>
                    <li>电脑与手机安装免费的 Tailscale 并登录同一账号。</li>
                    <li>无需开放公网端口，运行下方命令自动启用 HTTPS 转发：</li>
                  </ol>
                  <div className="mobile-cmd-box">
                    <code>{optB?.tailscale_serve_cmd || "tailscale serve --bg 8010"}</code>
                    <button
                      type="button"
                      className="btn sm"
                      onClick={() => void copyText("ts-cmd", optB?.tailscale_serve_cmd || "tailscale serve --bg 8010")}
                    >
                      {copiedKey === "ts-cmd" ? <Check size={13} /> : <Copy size={13} />} 复制
                    </button>
                  </div>
                </div>

                <div className="guide-line" style={{ margin: 0 }}>
                  <strong>方式 B2 · Cloudflare Tunnel（免装手机客户端）</strong>
                  <ol style={{ margin: "6px 0", paddingLeft: 18, fontSize: 12.5, lineHeight: 1.6 }}>
                    <li>先在上方将门禁设为「必须输入口令」并保存口令。</li>
                    <li>在终端运行下方命令获取临时或固定 HTTPS 链接：</li>
                  </ol>
                  <div className="mobile-cmd-box">
                    <code>{optB?.cloudflared_cmd || "cloudflared tunnel --url http://127.0.0.1:8010"}</code>
                    <button
                      type="button"
                      className="btn sm"
                      onClick={() =>
                        void copyText("cf-cmd", optB?.cloudflared_cmd || "cloudflared tunnel --url http://127.0.0.1:8010")
                      }
                    >
                      {copiedKey === "cf-cmd" ? <Check size={13} /> : <Copy size={13} />} 复制
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* PLAN C: Offline / 24x7 Cloud Read-Only Snapshot */}
      {plan === "snapshot" && (
        <div className="mobile-plan-card fade-in">
          <strong style={{ fontSize: 14.5 }}>电脑关机也能看 · 零密钥脱敏手机站与单文件阅读器</strong>
          <p className="muted" style={{ fontSize: 12.5, margin: "4px 0 12px" }}>
            自动剔除所有 API 密钥、推送凭据与私人备注，仅打包公开机会列表。你可以直接把单文件网页发到微信/手机离线查阅，也可以把生成的静态目录部署到 Cloudflare Pages / GitHub Pages 实现 24 小时云端访问。
          </p>

          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 12 }}>
            <a
              className="btn primary sm"
              href="/api/v1/mobile/reader.html?download=1"
              download="opportunity-radar-mobile.html"
            >
              <CloudDownload size={14} /> 下载单文件手机网页 (.html)
            </a>
            <a
              className="btn sm"
              href="/api/v1/mobile/reader.html"
              target="_blank"
              rel="noopener noreferrer"
            >
              <Smartphone size={14} /> 预览手机速览页 <ExternalLink size={12} />
            </a>
            <a
              className="btn sm"
              href="/api/v1/mobile/snapshot.json"
              target="_blank"
              rel="noopener noreferrer"
            >
              查看脱敏 JSON 接口 <ExternalLink size={12} />
            </a>
            <button
              type="button"
              className="btn sm"
              disabled={exportSiteMut.isPending}
              onClick={() => exportSiteMut.mutate()}
            >
              <RefreshCw size={13} className={exportSiteMut.isPending ? "spin" : ""} />
              {exportSiteMut.isPending ? "导出中…" : "立即刷新本地静态站包"}
            </button>
          </div>

          <div style={{ display: "grid", gap: 6, marginBottom: 10 }}>
            <label className="check-row" style={{ fontSize: 12.5 }}>
              <input
                type="checkbox"
                checked={autoExport}
                onChange={(e) => {
                  const v = e.target.checked;
                  setAutoExport(v);
                  saveMut.mutate({ auto_export_snapshot: v });
                }}
              />
              每次定时早报自动同步后，自动刷新 <code>data/mobile-site/</code> 静态手机站
            </label>
            <label className="check-row" style={{ fontSize: 12.5 }}>
              <input
                type="checkbox"
                checked={includeStatus}
                onChange={(e) => {
                  const v = e.target.checked;
                  setIncludeStatus(v);
                  saveMut.mutate({ snapshot_include_status: v });
                }}
              />
              在导出的快照中保留「已收藏 / 准备中 / 已投递」状态标签（私人备注始终不导出）
            </label>
          </div>

          <div className="guide-line" style={{ margin: 0 }}>
            <div style={{ fontSize: 12.5, marginBottom: 6 }}>
              <strong>命令行 / CI 自动导出静态手机站（可直接接 GitHub Actions 或 Cloudflare Pages）：</strong>
              {optC?.auto_exported_exists && optC.auto_exported_updated_at && (
                <span className="muted">
                  {" "}· 上次生成：{new Date(optC.auto_exported_updated_at).toLocaleString("zh-CN")}
                </span>
              )}
            </div>
            <div className="mobile-cmd-box">
              <code>{optC?.cli_export_cmd || "uv run opp-radar export-mobile --out ./mobile-site"}</code>
              <button
                type="button"
                className="btn sm"
                onClick={() =>
                  void copyText("cli-exp", optC?.cli_export_cmd || "uv run opp-radar export-mobile --out ./mobile-site")
                }
              >
                {copiedKey === "cli-exp" ? <Check size={13} /> : <Copy size={13} />} 复制命令
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export function MobileLockScreen({
  radarName,
  mode,
  onUnlocked,
}: {
  radarName: string;
  mode: "pin_required" | "local_only";
  onUnlocked: () => void;
}) {
  const [pin, setPin] = useState("");
  const [err, setErr] = useState("");
  const unlockMut = useMutation({
    mutationFn: () => api.mobileUnlock({ pin }),
    onSuccess: () => {
      setErr("");
      onUnlocked();
    },
    onError: (e: Error) => setErr(e.message),
  });

  return (
    <div className="mobile-lock-shell">
      <div className="mobile-lock-card">
        <div className="mobile-lock-icon">
          <Lock size={22} color="var(--accent)" />
        </div>
        <h1>{radarName}</h1>
        {mode === "local_only" ? (
          <p className="muted">电脑端目前已设为「仅限本机访问」。如需在手机浏览，请在电脑「设置 → 手机访问」中开启。</p>
        ) : (
          <>
            <p className="muted">请输入电脑端设置的访问口令，或直接用手机扫描电脑上的「免输口令配对码」。</p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (pin.trim()) unlockMut.mutate();
              }}
              style={{ display: "grid", gap: 10, marginTop: 14 }}
            >
              <input
                className="input"
                type="password"
                autoFocus
                placeholder="输入访问口令"
                value={pin}
                onChange={(e) => setPin(e.target.value)}
              />
              {err && <div className="mobile-lock-err" role="alert">{err}</div>}
              <button
                type="submit"
                className="btn primary"
                style={{ justifyContent: "center" }}
                disabled={!pin.trim() || unlockMut.isPending}
              >
                {unlockMut.isPending ? "验证中…" : "解锁进入"}
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
