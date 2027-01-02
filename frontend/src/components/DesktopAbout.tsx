import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, CheckCircle2, ChevronRight, Download, ShieldCheck, X } from "lucide-react";
import { api, type DesktopUpdateCheck, type DesktopUpdateDownload } from "../api";

const repo = "risingstarmier/opportunity-radar-oss";
const channelKey = "or-update-channel";
const versionRe = /^v?(\d+)\.(\d+)\.(\d+)(?:-beta\.(\d+))?$/;

function newer(candidate: string, current: string) {
  const a = versionRe.exec(candidate);
  const b = versionRe.exec(current);
  if (!a || !b) return false;
  for (let n = 1; n <= 4; n++) {
    const left = Number(a[n] ?? Infinity);
    const right = Number(b[n] ?? Infinity);
    if (left !== right) return left > right;
  }
  return false;
}

function formatSize(bytes?: number) {
  if (!bytes) return "";
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function DesktopAbout() {
  const qc = useQueryClient();
  const dialog = useRef<HTMLDialogElement>(null);
  const [visible, setVisible] = useState(false);
  const [beta, setBeta] = useState(() => localStorage.getItem(channelKey) === "beta");
  const [confirmImport, setConfirmImport] = useState(false);
  const [message, tell] = useState("");
  const [staged, setStaged] = useState<DesktopUpdateDownload | null>(null);
  const [updateError, setUpdateError] = useState("");

  useEffect(() => {
    const show = () => {
      setVisible(true);
      dialog.current?.showModal();
    };
    window.addEventListener("or-about", show);
    return () => window.removeEventListener("or-about", show);
  }, []);

  const health = useQuery({
    queryKey: ["or-runtime"],
    queryFn: async () => {
      const r = await fetch("/api/v1/health", { cache: "no-store" });
      if (!r.ok) throw Error();
      return r.json() as Promise<{ version: string; desktop: boolean; index: string; schema: string }>;
    },
  });
  const info = health.data;
  const host = useQuery({
    queryKey: ["host"],
    queryFn: () => api.host(),
    enabled: !!info?.desktop && visible,
    staleTime: 0,
  });
  const h = host.data;

  const configure = useMutation({
    mutationFn: api.host,
    onSuccess: (data, input) => {
      qc.setQueryData(["host"], data);
      if (input?.copy_stable) {
        setConfirmImport(false);
        tell("已导入。请检查看板和申请记录。");
        window.dispatchEvent(new Event("or-imported"));
        void qc.invalidateQueries();
      } else {
        tell("设置已保存");
      }
    },
    onError: (e: Error) => tell(e.message),
  });

  const channel: "stable" | "beta" = beta ? "beta" : "stable";
  const check = useMutation({
    mutationFn: async (): Promise<DesktopUpdateCheck> => {
      setStaged(null);
      setUpdateError("");
      if (info?.desktop) {
        return api.checkDesktopUpdate(channel);
      }
      const response = await fetch(`https://api.github.com/repos/${repo}/releases?per_page=30`, {
        credentials: "omit",
        signal: AbortSignal.timeout(10000),
      });
      if (!response.ok) throw Error("暂时无法连接 GitHub 检查更新，请稍后再试。");
      const releases = (await response.json()) as { tag_name: string; draft: boolean; prerelease: boolean }[];
      const tag = releases
        .filter((r) => !r.draft && (beta || !r.prerelease))
        .reduce((v, r) => (newer(r.tag_name, v) ? r.tag_name : v), info!.version);
      const hasUpdate = tag !== info!.version;
      return {
        ok: true,
        has_update: hasUpdate,
        current_version: info!.version,
        latest_version: hasUpdate ? tag.replace(/^v/, "") : info!.version,
        tag: hasUpdate ? tag : undefined,
        channel,
        platform: "web",
        verified: false,
        can_install: false,
        release_url: `https://github.com/${repo}/releases${hasUpdate ? "/tag/" + tag : ""}`,
        message: hasUpdate ? `发现新版本 ${tag}，请前往 GitHub 发布页查看并手动更新。` : "此频道暂无更高版本。",
      };
    },
    onError: (e: Error) => setUpdateError(e.message || "暂时无法检查更新，当前版本可正常使用。"),
  });

  const downloadMut = useMutation({
    mutationFn: () => {
      if (!check.data?.manifest) throw Error("缺少可验证的发布清单。");
      setUpdateError("");
      return api.downloadDesktopUpdate(check.data.manifest, channel);
    },
    onSuccess: (res) => setStaged(res),
    onError: (e: Error) => setUpdateError(e.message),
  });

  const installMut = useMutation({
    mutationFn: () => {
      if (!staged) throw Error("请先下载并校验安装包。");
      setUpdateError("");
      return api.installDesktopUpdate(staged.filename);
    },
    onSuccess: (res) => {
      tell(`已创建升级前备份（${res.backup || "完成"}）并启动安装程序，当前窗口即将安全退出。`);
    },
    onError: (e: Error) => setUpdateError(e.message),
  });

  const updateInfo = check.data;

  return (
    <dialog
      aria-label="关于机会雷达"
      ref={dialog}
      className="activity-panel host-panel"
      onClose={() => {
        setVisible(false);
        setConfirmImport(false);
      }}
    >
      <header>
        <strong>关于机会雷达</strong>
        <button aria-label="关闭关于" onClick={() => dialog.current?.close()}>
          <X size={18} />
        </button>
      </header>
      <section>
        <div className="host-brand">
          <img src="/icon-192.png" alt="" />
          <div>
            <h2>机会雷达</h2>
            <p>
              {info?.desktop ? "桌面版" : "网页服务"} · {info?.version || "读取版本中"}
            </p>
          </div>
        </div>
        {h && (
          <>
            <label>
              <input
                type="checkbox"
                checked={!h.close_exits}
                disabled={configure.isPending}
                onChange={(e) => configure.mutate({ close_exits: !e.target.checked })}
              />{" "}
              关闭窗口后在托盘继续运行
            </label>
            <p>从托盘可暂停采集或完全退出。{h.paused ? "当前已暂停。" : ""}</p>
            <label>
              手机访问
              <select
                className="input"
                value={h.lan}
                disabled={configure.isPending}
                onChange={(e) => configure.mutate({ lan: e.target.value })}
              >
                <option value="">仅本机</option>
                {h.addresses.map((ip) => (
                  <option key={ip}>{ip}</option>
                ))}
              </select>
            </label>
            <p>
              {h.lan
                ? `在同一网络打开 http://${h.lan}:${h.port}`
                : "先在手机访问设置中启用 PIN。仅在可信网络选择地址，退出后自动关闭。"}
            </p>
            {h.stable && (
              <button className="btn sm" onClick={() => setConfirmImport(true)}>
                从正式版导入资料
              </button>
            )}
            {confirmImport && (
              <article>
                <p>只在空库中复制信源、机会、收藏与申请记录。不会改动正式版，不导入模型密钥和推送设置。同步前请核对信源。</p>
                <button
                  className="btn primary"
                  disabled={configure.isPending}
                  onClick={() => configure.mutate({ copy_stable: true })}
                >
                  复制资料
                </button>
                <button className="btn" onClick={() => setConfirmImport(false)}>
                  取消
                </button>
              </article>
            )}
            {message && <p role="status">{message}</p>}
          </>
        )}
        <h3>版本更新</h3>
        <div className="scope-tabs">
          {["稳定版", "含测试版"].map((v, i) => (
            <button
              key={v}
              disabled={check.isPending || downloadMut.isPending || installMut.isPending}
              aria-pressed={beta === !!i}
              onClick={() => {
                localStorage.setItem(channelKey, i ? "beta" : "stable");
                setBeta(!!i);
                setStaged(null);
                setUpdateError("");
                check.reset();
              }}
            >
              {v}
            </button>
          ))}
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <button
            className="btn"
            disabled={!info || check.isPending || downloadMut.isPending || installMut.isPending}
            onClick={() => check.mutate()}
          >
            {check.isPending ? "正在检查…" : "检查更新"}
          </button>
          <a
            href={updateInfo?.release_url || `https://github.com/${repo}/releases`}
            target="_blank"
            rel="noopener noreferrer"
          >
            查看发布记录 <ArrowUpRight size={14} />
          </a>
        </div>
        {updateError && (
          <p role="alert" style={{ color: "var(--danger)" }}>
            {updateError}
          </p>
        )}
        {!updateError && (
          <p role="status">
            {updateInfo
              ? updateInfo.message
              : "仅在点击时通过 HTTPS 检查更新。自动下载与安装需通过 Ed25519 签名与 SHA-256 校验，并在安装前自动备份本地数据。"}
          </p>
        )}
        {updateInfo?.has_update && updateInfo.can_install && updateInfo.asset && (
          <article>
            <p style={{ color: "var(--ok)", fontWeight: 600, display: "flex", alignItems: "center", gap: 6 }}>
              <ShieldCheck size={15} /> Ed25519 签名已校验 · {updateInfo.latest_version}（{formatSize(updateInfo.asset.size)}）
            </p>
            <p style={{ fontFamily: "ui-monospace, monospace", fontSize: 12 }}>
              SHA-256: {updateInfo.asset.sha256.slice(0, 24)}…
            </p>
            {!staged ? (
              <button
                className="btn primary"
                disabled={downloadMut.isPending}
                onClick={() => downloadMut.mutate()}
              >
                <Download size={14} /> {downloadMut.isPending ? "正在下载并校验…" : "下载并校验安装包"}
              </button>
            ) : (
              <div style={{ display: "grid", gap: 8 }}>
                <p style={{ color: "var(--ok)", margin: 0, display: "flex", alignItems: "center", gap: 6 }}>
                  <CheckCircle2 size={15} /> 已校验通过（{staged.filename}）
                </p>
                <button
                  className="btn primary"
                  disabled={installMut.isPending}
                  onClick={() => installMut.mutate()}
                >
                  {installMut.isPending ? "正在备份并启动安装器…" : "备份数据并启动安装"}
                </button>
              </div>
            )}
          </article>
        )}
        <details>
          <summary>
            <span>诊断信息</span>
            <ChevronRight size={15} />
          </summary>
          <p>
            后端 {info?.version} · 数据结构 {info?.schema} · 索引 {info?.index}
          </p>
          {h && (
            <p>
              应用 {h.version} · 平台 {h.platform || "desktop"} · 构建 {h.build} · 端口 {h.port}
            </p>
          )}
        </details>
      </section>
    </dialog>
  );
}
