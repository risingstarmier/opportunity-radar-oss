import type { ReactNode } from "react";
import { safeExternalHref } from "../lib/opportunity";

interface Props {
  content: string;
  onSelectOpportunity?: (id: number) => void;
}

/**
 * Zero-dependency, XSS-safe Apple-styled Markdown renderer for AI Assistant responses.
 * Renders headings, tables, bold, italic, inline code, safe links, bullet/numbered lists,
 * blockquotes, and clickable [#ID] opportunity pills — zero raw Markdown syntax leaks.
 */
function renderInline(text: string, onSelectOpportunity?: (id: number) => void): ReactNode[] {
  const tokenRe =
    /(\*\*[^*\n]+\*\*|(?<!\*)\*[^*\n]+\*(?!\*)|`[^`\n]+`|\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)|\[?#(\d+)\])/g;
  const parts: ReactNode[] = [];
  let last = 0;
  let m: RegExpExecArray | null;
  let key = 0;

  while ((m = tokenRe.exec(text)) !== null) {
    if (m.index > last) {
      parts.push(text.slice(last, m.index));
    }
    const raw = m[0];
    if (raw.startsWith("**") && raw.endsWith("**")) {
      const inner = raw.slice(2, -2);
      parts.push(
        <strong key={key++}>
          {inner.includes("`") || inner.includes("#")
            ? renderInline(inner, onSelectOpportunity)
            : inner}
        </strong>,
      );
    } else if (raw.startsWith("*") && raw.endsWith("*") && raw.length > 2) {
      parts.push(<em key={key++}>{raw.slice(1, -1)}</em>);
    } else if (raw.startsWith("`") && raw.endsWith("`")) {
      parts.push(<code key={key++}>{raw.slice(1, -1)}</code>);
    } else if (m[2] && m[3]) {
      parts.push(
        <a
          key={key++}
          className="rich-link"
          href={safeExternalHref(m[3])}
          target="_blank"
          rel="noreferrer"
        >
          {m[2]}
        </a>,
      );
    } else if (m[4]) {
      const oid = Number(m[4]);
      parts.push(
        <button
          key={key++}
          type="button"
          className="inline-cite-pill"
          onClick={() => onSelectOpportunity?.(oid)}
          title={`点击打开 #${oid} 机会详情`}
        >
          #{oid}
        </button>,
      );
    } else {
      parts.push(raw);
    }
    last = m.index + raw.length;
  }
  if (last < text.length) {
    parts.push(text.slice(last));
  }
  return parts;
}

function isTableDivider(line: string): boolean {
  return /^\|?[\s:\-|]+\|?$/.test(line) && line.includes("---");
}

function parseTableRow(line: string): string[] {
  const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed.split("|").map((c) => c.trim());
}

export function RichMessage({ content, onSelectOpportunity }: Props) {
  const lines = (content || "").replace(/\r\n/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  let bKey = 0;

  while (i < lines.length) {
    const line = lines[i].trim();
    if (!line) {
      i += 1;
      continue;
    }

    if (/^-{3,}$|^\*{3,}$/.test(line)) {
      blocks.push(<hr key={bKey++} className="rich-hr" />);
      i += 1;
      continue;
    }

    // Markdown table: header row with "|" followed by "|---|---|" divider
    if (line.includes("|") && i + 1 < lines.length && isTableDivider(lines[i + 1].trim())) {
      const headers = parseTableRow(line);
      i += 2;
      const bodyRows: string[][] = [];
      while (i < lines.length && lines[i].trim().includes("|") && !isTableDivider(lines[i].trim())) {
        bodyRows.push(parseTableRow(lines[i].trim()));
        i += 1;
      }
      blocks.push(
        <div key={bKey++} className="rich-table-wrap">
          <table className="rich-table">
            <thead>
              <tr>
                {headers.map((h, hIdx) => (
                  <th key={hIdx}>{renderInline(h, onSelectOpportunity)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {bodyRows.map((row, rIdx) => (
                <tr key={rIdx}>
                  {headers.map((_, cIdx) => (
                    <td key={cIdx}>{renderInline(row[cIdx] ?? "", onSelectOpportunity)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }

    const headingMatch = line.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      blocks.push(
        <div key={bKey++} className="rich-heading">
          {renderInline(headingMatch[2], onSelectOpportunity)}
        </div>,
      );
      i += 1;
      continue;
    }

    // Bullet list
    if (/^[-*•]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^[-*•]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*•]\s+/, ""));
        i += 1;
      }
      blocks.push(
        <ul key={bKey++} className="rich-list">
          {items.map((it, idx) => (
            <li key={idx}>{renderInline(it, onSelectOpportunity)}</li>
          ))}
        </ul>,
      );
      continue;
    }

    // Numbered list
    if (/^\d+[.)、]\s*/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\d+[.)、]\s*/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+[.)、]\s*/, ""));
        i += 1;
      }
      blocks.push(
        <ol key={bKey++} className="rich-list ordered">
          {items.map((it, idx) => (
            <li key={idx}>{renderInline(it, onSelectOpportunity)}</li>
          ))}
        </ol>,
      );
      continue;
    }

    // Quote
    if (line.startsWith(">")) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ""));
        i += 1;
      }
      blocks.push(
        <blockquote key={bKey++} className="rich-quote">
          {renderInline(quoteLines.join(" "), onSelectOpportunity)}
        </blockquote>,
      );
      continue;
    }

    // Regular paragraph (merge consecutive plain lines, stopping before tables/headings/lists)
    const paraLines: string[] = [line];
    i += 1;
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^(#{1,4}\s+|[-*•]\s+|\d+[.)、]\s*|>|-{3,}|\*{3,})/.test(lines[i].trim()) &&
      !(lines[i].trim().includes("|") && i + 1 < lines.length && isTableDivider(lines[i + 1].trim()))
    ) {
      paraLines.push(lines[i].trim());
      i += 1;
    }
    blocks.push(
      <p key={bKey++} className="rich-p">
        {renderInline(paraLines.join(" "), onSelectOpportunity)}
      </p>,
    );
  }

  return <div className="rich-msg">{blocks}</div>;
}
