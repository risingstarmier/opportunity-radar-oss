import { useQuery } from "@tanstack/react-query";
import { Bot, Copy, ExternalLink, Plug, Rss, Terminal } from "lucide-react";
import { api } from "../api";
import { HelpTip } from "./HelpTip";

interface Props {
  onToast: (msg: string) => void;
}

export function IntegrationsPanel({ onToast }: Props) {
  const infoQ = useQuery({ queryKey: ["integrations-info"], queryFn: api.integrationsInfo });
  const info = infoQ.data;

  const copyText = (text: string, label: string) => {
    void navigator.clipboard.writeText(text).then(
      () => onToast(`已复制「${label}」到剪贴板`),
      () => onToast("复制失败，请手动选中复制"),
    );
  };

  if (infoQ.isLoading || !info) {
    return <div className="muted" style={{ fontSize: 13 }}>正在读取本机生态接口与路径…</div>;
  }

  const mcpJsonText = JSON.stringify(info.mcp.config_json, null, 2);

  return (
    <div className="ai-setup-stack">
      <div className="muted" style={{ fontSize: 12.5, lineHeight: 1.55, display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
        <span>
          在其他应用中阅读项目、订阅简报或查询本地记录。
        </span>
        <HelpTip title="本机地址" items={[{ text: "本机地址只能由这台电脑上的应用访问。" }]} />
      </div>

      {/* 1. AI One-Click Deploy Prompt */}
      <div className="ai-step2-box">
        <div className="row-between" style={{ marginBottom: 6, gap: 8 }}>
          <div className="field-label" style={{ display: "flex", alignItems: "center", gap: 5 }}>
            <Bot size={13} color="var(--accent)" /> 安装说明（{info.agent_skill.skill_path}）
          </div>
          <button
            type="button"
            className="btn sm primary"
            onClick={() => copyText(info.agent_skill.ai_deploy_prompt, "AI 部署口令")}
          >
            <Copy size={11} /> 复制口令
          </button>
        </div>
        <div className="code-snippet-box">{info.agent_skill.ai_deploy_prompt}</div>
      </div>

      {/* 2. Outbound RSS 2.0 Feeds */}
      <div className="ai-step2-box">
        <div className="field-label" style={{ display: "flex", alignItems: "center", gap: 5, marginBottom: 8 }}>
          <Rss size={13} color="var(--warn)" /> 出站 RSS 2.0 订阅源（兼容 Follow / NetNewsWire / Reeder / Inoreader / Obsidian）
        </div>
        <div className="list" style={{ gap: 7 }}>
          {[
            { label: "精选机会 RSS 流", url: info.rss.opportunities_url },
            { label: "高匹配筛选示例（≥80分）", url: info.rss.opportunities_filtered_example },
            { label: "每日简报 RSS 流", url: info.rss.daily_reports_url },
            { label: "截止日历订阅 (.ics)", url: info.rss.calendar_ics_url },
          ].map((row) => (
            <div key={row.url} className="backup-row">
              <div style={{ minWidth: 0, flex: 1 }}>
                <div style={{ fontSize: 12, fontWeight: 700 }}>{row.label}</div>
                <code style={{ fontSize: 11.5, color: "var(--muted)" }}>{row.url}</code>
              </div>
              <div style={{ display: "flex", gap: 6, flexShrink: 0 }}>
                <button
                  type="button"
                  className="btn sm"
                  onClick={() => copyText(row.url, row.label)}
                >
                  <Copy size={11} /> 复制
                </button>
                <a className="btn sm" href={row.url} target="_blank" rel="noreferrer">
                  <ExternalLink size={11} /> 打开
                </a>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* 3. Native MCP Server JSON */}
      <div className="ai-step2-box">
        <div className="row-between" style={{ marginBottom: 6, gap: 8 }}>
          <div className="field-label" style={{ display: "flex", alignItems: "center", gap: 5 }}>
            <Plug size={13} color="var(--ok)" /> 原生 MCP Server（Claude Desktop / Claude Code / Cursor / Antigravity）
          </div>
          <button
            type="button"
            className="btn sm"
            onClick={() => copyText(mcpJsonText, "MCP Server JSON 配置")}
          >
            <Copy size={11} /> 复制 JSON
          </button>
        </div>
        <pre className="code-snippet-box" style={{ margin: "0 0 8px", overflowX: "auto" }}>
          {mcpJsonText}
        </pre>
        <div className="memory-tags-row">
          <span className="muted" style={{ fontSize: 11.5 }}>内置 9 个工具：</span>
          {info.mcp.tools.map((t) => (
            <span key={t} className="chip">{t}</span>
          ))}
        </div>
      </div>

      {/* 4. REST API & CLI */}
      <div className="ai-step2-box">
        <div className="row-between" style={{ marginBottom: 8, gap: 8, flexWrap: "wrap" }}>
          <div className="field-label" style={{ display: "flex", alignItems: "center", gap: 5 }}>
            <Terminal size={13} /> REST API 与命令行 CLI 速查
          </div>
          <a
            className="btn sm"
            href={info.rest_api.openapi_docs_url}
            target="_blank"
            rel="noreferrer"
          >
            <ExternalLink size={11} /> 打开 Swagger API 文档 (/docs)
          </a>
        </div>
        <div className="list" style={{ gap: 6 }}>
          {info.cli_examples.map((cmd) => (
            <div key={cmd} className="backup-row">
              <code style={{ fontSize: 11.5, overflowWrap: "anywhere" }}>{cmd}</code>
              <button
                type="button"
                className="btn sm"
                onClick={() => copyText(cmd, "CLI 命令")}
              >
                <Copy size={11} /> 复制
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
