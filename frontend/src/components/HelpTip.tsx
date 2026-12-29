import { useCallback, useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";

export interface HelpTipEntry {
  kind?: "tip" | "warn";
  text: string;
}

interface Props {
  title: string;
  items: HelpTipEntry[];
  align?: "left" | "right" | "center";
}

interface PopPos {
  top: number;
  left: number;
  placement: "bottom" | "top";
}

export function HelpTip({ title, items, align = "left" }: Props) {
  const helpId = useId();
  const [open, setOpen] = useState(false);
  const [pinned, setPinned] = useState(false);
  const [pos, setPos] = useState<PopPos | null>(null);
  const btnRef = useRef<HTMLButtonElement | null>(null);
  const popRef = useRef<HTMLDivElement | null>(null);
  const closeTimerRef = useRef<number | null>(null);

  const clearTimer = () => {
    if (closeTimerRef.current !== null) {
      window.clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
  };

  const computePos = useCallback(() => {
    const el = btnRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const popWidth = Math.min(340, window.innerWidth - 24);
    const estHeight = Math.min(260, 56 + items.length * 46);
    const margin = 12;

    let left = rect.left;
    if (align === "right") left = rect.right - popWidth;
    else if (align === "center") left = rect.left + rect.width / 2 - popWidth / 2;

    left = Math.max(margin, Math.min(left, window.innerWidth - popWidth - margin));

    const spaceBelow = window.innerHeight - rect.bottom;
    const placeTop = spaceBelow < estHeight + 16 && rect.top > estHeight + 16;
    const top = placeTop ? rect.top - 10 : rect.bottom + 8;

    setPos({ top, left, placement: placeTop ? "top" : "bottom" });
  }, [align, items.length]);

  const showNow = () => {
    clearTimer();
    computePos();
    setOpen(true);
  };

  const scheduleHide = () => {
    if (pinned) return;
    clearTimer();
    closeTimerRef.current = window.setTimeout(() => {
      setOpen(false);
    }, 140);
  };

  useEffect(() => {
    if (!open && !pinned) return;
    const onOutside = (e: MouseEvent) => {
      const target = e.target as Node;
      if (btnRef.current?.contains(target) || popRef.current?.contains(target)) return;
      setPinned(false);
      setOpen(false);
    };
    const onReposition = () => computePos();
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.stopPropagation();
      setPinned(false);
      setOpen(false);
    };
    window.addEventListener("keydown", onKey, true);
    window.addEventListener("mousedown", onOutside);
    window.addEventListener("scroll", onReposition, true);
    window.addEventListener("resize", onReposition);
    return () => {
      window.removeEventListener("keydown", onKey, true);
      window.removeEventListener("mousedown", onOutside);
      window.removeEventListener("scroll", onReposition, true);
      window.removeEventListener("resize", onReposition);
    };
  }, [open, pinned, computePos]);

  useEffect(() => () => clearTimer(), []);

  const visible = (open || pinned) && pos !== null;

  return (
    <span
      className={`help-tip-wrap${visible ? " active" : ""}`}
      onClick={(e) => e.stopPropagation()}
      onMouseEnter={showNow}
      onMouseLeave={scheduleHide}
    >
      <button
        ref={btnRef}
        type="button"
        className="help-tip-btn"
        aria-label={title}
        aria-describedby={visible ? helpId : undefined}
        aria-expanded={visible}
        onFocus={showNow}
        onBlur={() => { setPinned(false); setOpen(false); }}
        onClick={(e) => {
          e.stopPropagation();
          computePos();
          setPinned((v) => {
            const next = !v;
            setOpen(next);
            return next;
          });
        }}
      >
        ?
      </button>
      {visible &&
        createPortal(
          <div
            ref={popRef}
            className={`help-tip-popover is-open place-${pos.placement}`}
            id={helpId}
            role="tooltip"
            style={{ top: pos.top, left: pos.left }}
            onMouseEnter={clearTimer}
            onMouseLeave={scheduleHide}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="help-tip-title">{title}</div>
            <ul className="help-tip-list">
              {items.map((it, idx) => (
                <li key={idx} className={it.kind === "warn" ? "is-warn" : ""}>
                  <span className="help-tip-dot">{it.kind === "warn" ? "⚠" : "•"}</span>
                  <span>{it.text}</span>
                </li>
              ))}
            </ul>
          </div>,
          document.body,
        )}
    </span>
  );
}
