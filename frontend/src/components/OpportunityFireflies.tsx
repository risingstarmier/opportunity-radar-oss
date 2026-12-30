import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Building2,
  CalendarClock,
  Coins,
  ExternalLink,
  Map as MapIcon,
  MapPin,
  Sparkles,
  X,
} from "lucide-react";
import { api } from "../api";
import type { BriefingArticle } from "../types";
import { HelpTip } from "./HelpTip";
import {
  CAT_META,
  FUNDING_META,
  FUNDING_ORDER,
  MAP_H,
  MAP_W,
  WORLD_LANDS,
  categoryMetaFor,
  formatDeadline,
  fundingKey,
  platformOf,
  project,
  resolvePlace,
  safeExternalHref,
  seeded,
  type CatFilter,
  type FundingKey,
} from "../lib/opportunity";
import {
  CHINA_MAP_H,
  CHINA_MAP_W,
  CHINA_PROVINCES,
  CHINA_PROVINCE_BY_SHORT,
  classifyChinaLocation,
  type ChinaLocationBucket,
} from "../lib/chinaMap";

type FireflyView = "constellation" | "timeline" | "map" | "china";

const DEFAULT_FILTER_CATS: Array<[CatFilter, string]> = [
  ["phd", "全奖博士"],
  ["master", "全奖硕士"],
  ["summer_intern", "暑研 / 实习"],
  ["job", "科研岗位"],
  ["conference", "国际会议"],
];

const VIEW_OPTIONS: Array<{ key: FireflyView; label: string }> = [
  { key: "constellation", label: "星座星图" },
  { key: "timeline", label: "截止时间轴" },
  { key: "map", label: "世界地图" },
  { key: "china", label: "中国分区" },
];

const CHINA_BUCKET_LABEL: Record<ChinaLocationBucket, string> = {
  province: "省份",
  remote: "远程 / 线上",
  nationwide: "全国 / 多地",
  overseas: "海外 / 其他地区",
  unknown: "地点待确认",
};
const CHINA_BUCKET_ORDER: ChinaLocationBucket[] = ["remote", "nationwide", "overseas", "unknown"];


function clusterRingRadius(count: number): number {
  return Math.min(92, 44 + Math.sqrt(count) * 9);
}

interface Cluster {
  platform: string;
  cx: number;
  cy: number;
  items: BriefingArticle[];
  points: Array<{ art: BriefingArticle; x: number; y: number; color: string }>;
}

function FireflyDetail({
  art,
  onClose,
}: {
  art: BriefingArticle;
  onClose: () => void;
}) {
  const opp = art.opportunity;
  const dl = formatDeadline(opp?.deadline);
  const funding = fundingKey(opp?.funding, opp?.funding_tier);
  const place = resolvePlace(opp?.location);
  return (
    <aside className="opp-firefly-detail fade-in">
      <div className="row-between" style={{ marginBottom: 8 }}>
        <div className="opp-card-tags" style={{ marginBottom: 0 }}>
          <span className={CAT_META[opp?.category || art.type]?.cls || "opp-cat phd"}>
            {opp?.category_label || CAT_META[opp?.category || "phd"]?.label || "机会"}
          </span>
          <span className="platform-pill">
            <Building2 size={11} /> {platformOf(art)}
          </span>
          <span className={`opp-tag funding-tag ${FUNDING_META[funding].cls}`}>
            <Coins size={11} /> {FUNDING_META[funding].short}
          </span>
          <span className={`opp-tag time-tag tone-${dl.tone}`}>
            <CalendarClock size={11} /> {dl.tagText}
          </span>
        </div>
        <button type="button" className="icon-btn" onClick={onClose} aria-label="关闭机会详情">
          <X size={13} />
        </button>
      </div>
      <h3 className="opp-firefly-detail-title">
        {opp?.zh_title || art.zh_title || art.title}
      </h3>
      <p className="muted" style={{ margin: "4px 0 10px", fontSize: 12.5 }}>
        {opp?.institution || art.source} · <MapPin size={11} /> {opp?.location || place.label}
      </p>
      <p className="opp-firefly-detail-oneliner">
        {opp?.zh_oneliner || art.zh_oneliner || art.reason}
      </p>
      <div className="opp-firefly-detail-meta">
        <span>
          <Coins size={12} /> {opp?.funding || "资助条款见官网"}
        </span>
        <span>
          <CalendarClock size={12} /> {dl.text}
        </span>
        <span>
          <MapPin size={12} /> {opp?.eligibility || "详见官方申请说明"}
        </span>
      </div>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 12 }}>
        <a
          className="btn sm primary"
          href={safeExternalHref(opp?.apply_url || art.url)}
          target="_blank"
          rel="noreferrer"
        >
          前往官方页面 <ExternalLink size={12} />
        </a>
      </div>
    </aside>
  );
}

export function OpportunityFireflies() {
  const briefingQ = useQuery({ queryKey: ["briefing"], queryFn: api.briefing });
  const [view, setView] = useState<FireflyView>("constellation");
  const [cat, setCat] = useState<CatFilter>("all");
  const [fundingFilter, setFundingFilter] = useState<"all" | FundingKey>("all");
  const [selected, setSelected] = useState<BriefingArticle | null>(null);
  const [selectedRegion, setSelectedRegion] = useState<string>("all");

  const allItems = useMemo(
    () => (briefingQ.data?.opportunities ?? []).filter((it) => it.opportunity?.fit_label !== "irrelevant"),
    [briefingQ.data?.opportunities],
  );

  const filterCats = useMemo<Array<[CatFilter, string]>>(() => {
    const dyn = briefingQ.data?.categories;
    const base: Array<[CatFilter, string]> =
      dyn && dyn.length > 0
        ? dyn.map((c) => [c.key, c.label])
        : DEFAULT_FILTER_CATS;
    const known = new Set(base.map(([k]) => k));
    const extras: Array<[CatFilter, string]> = [];
    for (const art of allItems) {
      const k = art.opportunity?.category || art.type || "phd";
      if (!known.has(k)) {
        known.add(k);
        extras.push([k, categoryMetaFor(k, dyn).label]);
      }
    }
    return [["all", "全部"], ...base, ...extras];
  }, [briefingQ.data?.categories, allItems]);

  const filtered = useMemo(() => {
    return allItems.filter((art) => {
      const itemCat = art.opportunity?.category || art.type || "phd";
      if (cat !== "all" && itemCat !== cat) return false;
      if (fundingFilter !== "all" && fundingKey(art.opportunity?.funding, art.opportunity?.funding_tier) !== fundingFilter) {
        return false;
      }
      return true;
    });
  }, [allItems, cat, fundingFilter]);

  const catCounts = useMemo(() => {
    const counts: Record<string, number> = { all: allItems.length };
    for (const art of allItems) {
      const key = art.opportunity?.category || art.type || "phd";
      counts[key] = (counts[key] || 0) + 1;
    }
    return counts;
  }, [allItems]);

  const fundingCounts = useMemo(() => {
    const counts: Record<string, number> = { all: allItems.length };
    for (const art of allItems) {
      const key = fundingKey(art.opportunity?.funding, art.opportunity?.funding_tier);
      counts[key] = (counts[key] || 0) + 1;
    }
    return counts;
  }, [allItems]);

  const deadlines = useMemo(() => {
    return filtered.map((art) => ({
      art,
      dl: formatDeadline(art.opportunity?.deadline),
      funding: fundingKey(art.opportunity?.funding, art.opportunity?.funding_tier),
    }));
  }, [filtered]);

  const urgentCount = useMemo(
    () => deadlines.filter((item) => item.dl.tone === "urgent" && item.dl.days !== null).length,
    [deadlines],
  );

  const platformGroups = useMemo(() => {
    const map = new Map<string, BriefingArticle[]>();
    for (const art of filtered) {
      const key = platformOf(art);
      const list = map.get(key) ?? [];
      list.push(art);
      map.set(key, list);
    }
    return [...map.entries()].sort((a, b) => b[1].length - a[1].length);
  }, [filtered]);

  const [motion,setMotion] = useState(()=>!matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [hovered, setHovered] = useState<BriefingArticle | null>(null);
  const [narrow,setNarrow] = useState(()=>matchMedia("(max-width:720px)").matches);
  useEffect(()=>{
    const screen = matchMedia("(max-width:720px)");
    const resize = ()=>setNarrow(screen.matches);
    screen.addEventListener("change",resize);
    return ()=>screen.removeEventListener("change",resize);
  },[]);
  const cols = Math.max(1, Math.min(narrow ? 2 : 3, platformGroups.length));
  const starWidth = cols * 306;
  const starHeight = Math.max(222, Math.ceil(platformGroups.length/cols) * 222);
  const clusters = useMemo<Cluster[]>(() => {
    const groups = platformGroups;
    if (!groups.length) return [];
    return groups.map(([platform, items], idx) => {
      const col = idx % cols;
      const row = Math.floor(idx / cols);
      const cx = (col + 0.5) * 306;
      const cy = row * 222 + 124;
      const points = items.map((art, i) => {
        const theta = i * 2.399963 + seeded(art.id) * 0.22;
        const radius = items.length === 1 ? 0 :
          Math.sqrt((i + 0.5) / items.length) * Math.min(78, 30 + Math.sqrt(items.length) * 7);
        const x = cx + Math.cos(theta) * radius * 1.35;
        const y = cy + Math.sin(theta) * radius;
        const color = FUNDING_META[fundingKey(art.opportunity?.funding, art.opportunity?.funding_tier)].color;
        return { art, x, y, color };
      });
      return { platform, cx, cy, items, points };
    });
  }, [platformGroups,cols]);

  const timelineMonths = useMemo(() => {
    const groups = new Map<string, Array<{ art: BriefingArticle; dl: ReturnType<typeof formatDeadline>; funding: FundingKey }>>();
    for (const row of deadlines) {
      const key = row.dl.isoDate ? row.dl.isoDate.slice(0, 7) : "rolling";
      const list = groups.get(key) ?? [];
      list.push(row);
      groups.set(key, list);
    }
    return [...groups.entries()]
      .sort(([a], [b]) => {
        if (a === "rolling") return 1;
        if (b === "rolling") return -1;
        return a.localeCompare(b);
      })
      .map(([month, rows]) => ({
        month,
        label:
          month === "rolling"
            ? "滚动申请或日期待核实"
            : `${month.slice(0, 4)} 年 ${Number(month.slice(5, 7))} 月`,
        rows: rows.sort((a, b) => {
          const da = a.dl.isoDate || "9999-99-99";
          const db = b.dl.isoDate || "9999-99-99";
          return da.localeCompare(db);
        }),
      }));
  }, [deadlines]);

  const mapPoints = useMemo(() => {
    return filtered.map((art) => {
      const place = resolvePlace(art.opportunity?.location);
      const funding = fundingKey(art.opportunity?.funding, art.opportunity?.funding_tier);
      let x: number | null = null;
      let y: number | null = null;
      if (place.lat != null && place.lon != null) {
        const base = project(place.lat, place.lon);
        x = base.x + (seeded(art.id * 3) - 0.5) * 22;
        y = base.y + (seeded(art.id * 7) - 0.5) * 18;
      }
      return { art, place, funding, color: FUNDING_META[funding].color, x, y };
    });
  }, [filtered]);

  const mapRegionGroups = useMemo(() => {
    const groups = new Map<string, { label: string; count: number; x: number | null; y: number | null }>();
    for (const row of mapPoints) {
      const current = groups.get(row.place.key);
      if (current) {
        current.count += 1;
      } else {
        groups.set(row.place.key, {
          label: row.place.label,
          count: 1,
          x: row.x,
          y: row.y,
        });
      }
    }
    return [...groups.entries()].sort((a, b) => b[1].count - a[1].count);
  }, [mapPoints]);

  const mapVisible = useMemo(() => {
    if (selectedRegion === "all") return mapPoints;
    return mapPoints.filter((row) => row.place.key === selectedRegion);
  }, [mapPoints, selectedRegion]);

  const chinaRows = useMemo(() => {
    return filtered.map((art) => {
      const loc = classifyChinaLocation(art.opportunity?.location || "", {
        isChina: art.opportunity?.is_china,
      });
      const funding = fundingKey(art.opportunity?.funding, art.opportunity?.funding_tier);
      return { art, loc, funding, color: FUNDING_META[funding].color };
    });
  }, [filtered]);

  const chinaProvinceCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const row of chinaRows) {
      for (const province of row.loc.provinces) {
        counts[province] = (counts[province] || 0) + 1;
      }
    }
    return counts;
  }, [chinaRows]);

  const chinaBucketCounts = useMemo(() => {
    const counts: Partial<Record<ChinaLocationBucket, number>> = {};
    for (const row of chinaRows) {
      if (row.loc.bucket === "province") continue;
      counts[row.loc.bucket] = (counts[row.loc.bucket] || 0) + 1;
    }
    return counts;
  }, [chinaRows]);

  const chinaGroups = useMemo(() => {
    const groups: Array<[string, { label: string; count: number }]> = [];
    for (const province of CHINA_PROVINCES) {
      const count = chinaProvinceCounts[province.short] || 0;
      if (count > 0) {
        groups.push([province.short, { label: province.short, count }]);
      }
    }
    groups.sort((a, b) => b[1].count - a[1].count);
    for (const bucket of CHINA_BUCKET_ORDER) {
      const count = chinaBucketCounts[bucket] || 0;
      if (count > 0) {
        groups.push([`__${bucket}__`, { label: CHINA_BUCKET_LABEL[bucket], count }]);
      }
    }
    return groups;
  }, [chinaProvinceCounts, chinaBucketCounts]);

  const chinaVisible = useMemo(() => {
    if (selectedRegion === "all") return chinaRows;
    return chinaRows.filter(
      (row) =>
        row.loc.provinces.includes(selectedRegion) ||
        `__${row.loc.bucket}__` === selectedRegion,
    );
  }, [chinaRows, selectedRegion]);

  const isChinaMap = view === "china";

  const chinaMapDots = useMemo(() => {
    const dots: Array<{
      key: string;
      art: BriefingArticle;
      province: string;
      x: number;
      y: number;
      funding: FundingKey;
      color: string;
    }> = [];
    for (const row of chinaVisible) {
      for (const province of row.loc.provinces) {
        const anchor = CHINA_PROVINCE_BY_SHORT[province]?.label;
        if (!anchor) continue;
        const spread = 15;
        const jx = (seeded(row.art.id * 17 + province.charCodeAt(0) * 3) - 0.5) * spread * 2;
        const jy = (seeded(row.art.id * 29 + province.charCodeAt(1)) - 0.5) * spread * 1.5;
        dots.push({
          key: `${row.art.id}-${province}`,
          art: row.art,
          province,
          x: Math.max(8, Math.min(CHINA_MAP_W - 8, anchor[0] + jx)),
          y: Math.max(8, Math.min(CHINA_MAP_H - 8, anchor[1] + 8 + jy * 0.55)),
          funding: row.funding,
          color: row.color,
        });
      }
    }
    return dots;
  }, [chinaVisible]);

  const totalPlatforms = platformGroups.length;

  return (
    <div className="opp-firefly-page">
      <section className="editorial-masthead fade-in opp-firefly-masthead">
        <div className="masthead-meta">
          <span className="issue-badge">
            <Sparkles size={13} /> 星图
          </span>
          <HelpTip title="星图" items={[{ text: "每个点代表一条机会，颜色表示资助类型。" }]} />
          <span className="muted">
            {filtered.length} / {allItems.length} 个机会
          </span>
          <span className="muted">{totalPlatforms} 个来源平台</span>
          <span className="muted">14 天内截止 {urgentCount}</span>

        </div>
        <h1 className="masthead-headline" style={{ fontSize: 22 }}>按地区和日期浏览</h1>
        <div className="opp-firefly-controls">
          <div className="opp-filter-row" style={{ marginTop: 4 }}>
            {filterCats.map(([key, label]) => (
              <button
                key={key}
                type="button"
                className={`subtab-btn ${cat === key ? "active" : ""}`}
                onClick={() => {
                  setCat(key);
                  setSelected(null);
                }}
              >
                {label} ({catCounts[key] ?? 0})
              </button>
            ))}
          </div>
          <div className="opp-firefly-funding-filter">
            <button
              type="button"
              className={`subtab-btn ${fundingFilter === "all" ? "active" : ""}`}
              onClick={() => {
                setFundingFilter("all");
                setSelected(null);
              }}
            >
              全部资助 ({fundingCounts.all ?? 0})
            </button>
            {FUNDING_ORDER.map((key) => (
              <button
                key={key}
                type="button"
                className={`subtab-btn opp-funding-chip ${fundingFilter === key ? "active" : ""}`}
                onClick={() => {
                  setFundingFilter(key);
                  setSelected(null);
                }}
              >
                <span
                  className="funding-dot"
                  style={{ background: FUNDING_META[key].color }}
                />
                {FUNDING_META[key].label} ({fundingCounts[key] ?? 0})
              </button>
            ))}
          </div>
          <div className="opp-view-row" style={{ borderTop: "none", paddingTop: 0, marginTop: 6 }}>
            <span className="opp-view-label">星图视角</span>
            {VIEW_OPTIONS.map((option) => (
              <button
                key={option.key}
                type="button"
                className={`subtab-btn opp-view-btn ${view === option.key ? "active" : ""}`}
                onClick={() => {
                  setView(option.key);
                  setSelectedRegion("all");
                }}
              >
                {option.key === "constellation" && <Sparkles size={13} />}
                {option.key === "timeline" && <CalendarClock size={13} />}
                {option.key === "map" && <MapIcon size={13} />}
                {option.key === "china" && <MapPin size={13} />}
                {option.label}
              </button>
            ))}
          </div>
        </div>
      </section>

      {!allItems.length && (
        <div className="editorial-sheet muted" style={{ textAlign: "center" }}>
          {briefingQ.isLoading ? "正在收集机会萤火虫…" : "当前还没有机会数据，请先在机会看板刷新。"}
        </div>
      )}

      {Boolean(allItems.length) && view === "constellation" && (
        <section className="opp-firefly-stage-card fade-in">
          {clusters.length === 0 ? (
            <div className="editorial-sheet muted" style={{ textAlign: "center" }}>
              当前筛选下暂无机会，试试切换分类或资助类型。
            </div>
          ) : (
            <div className="opp-constellation-wrap">
              <div className="row-between star-controls" style={{ gap: 10, flexWrap: "wrap" }}>
                <div className="star-hud-line">
                  <span>{clusters.length} 个平台 · {filtered.length} 条机会</span>
                  {(hovered || selected) ? (
                    <span className="star-hud-preview">
                      <i
                        style={{
                          background:
                            FUNDING_META[
                              fundingKey(
                                (hovered || selected)!.opportunity?.funding,
                                (hovered || selected)!.opportunity?.funding_tier,
                              )
                            ].color,
                        }}
                      />
                      <strong>{(hovered || selected)!.opportunity?.zh_title || (hovered || selected)!.title}</strong>
                      <span className="muted">
                        · {formatDeadline((hovered || selected)!.opportunity?.deadline).tagText}
                      </span>
                    </span>
                  ) : (
                    <span className="star-hud-hint">悬停光点预览 · 点击查看申请条件</span>
                  )}
                </div>
                <button type="button" className="btn sm" aria-pressed={motion} onClick={() => setMotion((v) => !v)}>
                  {motion ? "暂停动效" : "开启动效"}
                </button>
              </div>
              <div className="star-scroll">
                <svg
                  className={"opp-constellation-svg" + (motion ? " in-motion" : "")}
                  viewBox={`0 0 ${starWidth} ${starHeight}`}
                  style={{ maxWidth: starWidth }}
                  role="group"
                  aria-label="按平台聚合的机会萤火虫星座图"
                >
                  <defs>
                    <radialGradient id="cluster-nebula-glow">
                      <stop offset="0%" stopColor="var(--accent)" stopOpacity="0.16" />
                      <stop offset="58%" stopColor="var(--accent)" stopOpacity="0.045" />
                      <stop offset="100%" stopColor="var(--accent)" stopOpacity="0" />
                    </radialGradient>
                    {Object.entries(FUNDING_META).map(([key, meta]) => (
                      <radialGradient key={key} id={`firefly-glow-${key}`}>
                        <stop offset="0%" stopColor={meta.color} stopOpacity="0.72" />
                        <stop offset="42%" stopColor={meta.color} stopOpacity="0.28" />
                        <stop offset="100%" stopColor={meta.color} stopOpacity="0" />
                      </radialGradient>
                    ))}
                  </defs>
                  <g className="constellation-stars">
                    {Array.from({ length: 96 }, (_, i) => (
                      <circle
                        key={i}
                        className={i % 3 === 0 ? "bg-twinkle" : undefined}
                        style={i % 3 === 0 ? { animationDelay: `-${(i * 0.43).toFixed(2)}s` } : undefined}
                        cx={seeded(i + 11) * starWidth}
                        cy={seeded(i + 311) * starHeight}
                        r={0.65 + seeded(i + 91) * 1.35}
                        opacity={0.18 + seeded(i + 7) * 0.28}
                      />
                    ))}
                  </g>
                  {clusters.map((cluster) => {
                    const ringR = clusterRingRadius(cluster.items.length);
                    const labelText = `${cluster.platform.length > 20 ? cluster.platform.slice(0, 19) + "…" : cluster.platform} · ${cluster.items.length}`;
                    const pillW = Math.min(256, Math.max(108, labelText.length * 10.5 + 26));
                    return (
                      <g key={cluster.platform} className="constellation-cluster">
                        <circle
                          cx={cluster.cx}
                          cy={cluster.cy}
                          r={ringR * 1.35}
                          fill="url(#cluster-nebula-glow)"
                          pointerEvents="none"
                        />
                        <circle
                          className="constellation-hub-ring"
                          cx={cluster.cx}
                          cy={cluster.cy}
                          r={ringR}
                        />
                        <circle
                          className="constellation-hub-inner"
                          cx={cluster.cx}
                          cy={cluster.cy}
                          r={Math.max(18, ringR * 0.56)}
                        />
                        <circle
                          cx={cluster.cx}
                          cy={cluster.cy}
                          r={2.4}
                          fill="var(--accent)"
                          opacity={0.35}
                          pointerEvents="none"
                        />
                        {cluster.points.map(({ art, x, y, color }) => {
                          const mx = (cluster.cx + x) * 0.5 + (y - cluster.cy) * 0.14;
                          const my = (cluster.cy + y) * 0.5 - (x - cluster.cx) * 0.14;
                          const isHi = hovered?.id === art.id || selected?.id === art.id;
                          return (
                            <path
                              key={`line-${art.id}`}
                              className={`constellation-filament ${isHi ? "is-hi" : ""}`}
                              d={`M ${cluster.cx.toFixed(1)} ${cluster.cy.toFixed(1)} Q ${mx.toFixed(1)} ${my.toFixed(1)} ${x.toFixed(1)} ${y.toFixed(1)}`}
                              fill="none"
                              stroke={color}
                              strokeOpacity={isHi ? 0.58 : 0.2}
                              strokeWidth={isHi ? 1.45 : 0.9}
                            />
                          );
                        })}
                        <g transform={`translate(${cluster.cx}, ${cluster.cy - 92})`}>
                          <rect
                            className="constellation-label-pill"
                            x={-pillW / 2}
                            y={-13}
                            width={pillW}
                            height={22}
                            rx={11}
                          />
                          <text className="constellation-platform-label" x={0} y={2} textAnchor="middle">
                            {labelText}
                            <title>{cluster.platform}</title>
                          </text>
                        </g>
                        {cluster.points.map(({ art, x, y, color }) => {
                          const fkey = fundingKey(art.opportunity?.funding, art.opportunity?.funding_tier);
                          const dl = formatDeadline(art.opportunity?.deadline);
                          const urgent = dl.tone === "urgent" && dl.days !== null;
                          const score = art.opportunity?.fit_score ?? art.score ?? 7.5;
                          const r = 3.2 + Math.max(0, Math.min(3.2, (score - 6) * 0.36));
                          const active = selected?.id === art.id;
                          return (
                            <g
                              key={art.id}
                              className={`constellation-firefly ${urgent ? "is-urgent" : ""}`}
                              aria-label={art.opportunity?.zh_title || art.title}
                              style={{ animationDelay: `-${(seeded(art.id) * 5.2).toFixed(2)}s` }}
                              role="button"
                              tabIndex={0}
                              onMouseEnter={() => setHovered(art)}
                              onMouseLeave={() => setHovered((cur) => (cur?.id === art.id ? null : cur))}
                              onFocus={() => setHovered(art)}
                              onBlur={() => setHovered((cur) => (cur?.id === art.id ? null : cur))}
                              onClick={() => setSelected(art)}
                              onKeyDown={(event) => {
                                if (event.key === "Enter" || event.key === " ") {
                                  event.preventDefault();
                                  setSelected(art);
                                }
                              }}
                            >
                              <title>{`${art.opportunity?.zh_title || art.title} · ${dl.tagText} · ${FUNDING_META[fkey].label}`}</title>
                              <g className="firefly-floater" style={{ animationDelay: `-${(seeded(art.id * 5) * 6).toFixed(2)}s` }}>
                                <circle
                                  className="firefly-halo"
                                  cx={x}
                                  cy={y}
                                  r={r * 5.0}
                                  fill={`url(#firefly-glow-${fkey})`}
                                />
                                {urgent && (
                                  <circle
                                    className="firefly-urgent-ring"
                                    cx={x}
                                    cy={y}
                                    r={r + 4.5}
                                    fill="none"
                                    stroke={color}
                                    strokeWidth={1.1}
                                  />
                                )}
                                {active && (
                                  <circle cx={x} cy={y} r={r + 6} fill="none" stroke={color} strokeWidth={1.8} />
                                )}
                                <circle
                                  className="firefly-core"
                                  cx={x}
                                  cy={y}
                                  r={r}
                                  fill={color}
                                  stroke="var(--surface)"
                                  strokeWidth={1.0}
                                />
                              </g>
                            </g>
                          );
                        })}
                      </g>
                    );
                  })}
                </svg>
              </div>
              <div className="opp-firefly-legend">
                {FUNDING_ORDER.map((key) => (
                  <span key={key}>
                    <i style={{ background: FUNDING_META[key].color }} />
                    {FUNDING_META[key].label}
                  </span>
                ))}
                <span className="muted">圆点越大 · 匹配度越高</span>
              </div>
            </div>
          )}
        </section>
      )}

      {Boolean(allItems.length) && view === "timeline" && (
        <section className="opp-firefly-stage-card fade-in">
          {timelineMonths.length === 0 ? (
            <div className="editorial-sheet muted" style={{ textAlign: "center" }}>
              当前筛选下暂无机会。
            </div>
          ) : (
            <div className="opp-timeline-scroll">
              <div className="opp-timeline" style={{ minWidth: `${Math.max(1, timelineMonths.length) * 204}px` }}>
                {timelineMonths.map((group) => (
                  <div className="opp-timeline-col" key={group.month}>
                    <div className="opp-timeline-head">
                      <span className="opp-timeline-dot" />
                      <strong>{group.label}</strong>
                      <span>{group.rows.length}</span>
                    </div>
                    <div className="opp-timeline-items">
                      {group.rows.map(({ art, dl, funding }) => {
                        const opp = art.opportunity;
                        const place = resolvePlace(opp?.location);
                        return (
                          <button
                            key={art.id}
                            type="button"
                            className={`opp-timeline-item ${selected?.id === art.id ? "active" : ""}`}
                            onClick={() => setSelected(art)}
                          >
                            <span
                              className="opp-timeline-bar"
                              style={{ background: FUNDING_META[funding].color }}
                            />
                            <span className="opp-timeline-title">
                              {opp?.zh_title || art.zh_title || art.title}
                            </span>
                            <span className="opp-timeline-meta">
                              <span className={`opp-tag funding-tag ${FUNDING_META[funding].cls}`}>
                                {FUNDING_META[funding].short}
                              </span>
                              <span className={`opp-tag time-tag tone-${dl.tone}`}>{dl.tagText}</span>
                              <span className="muted">{place.label}</span>
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
      )}

      {Boolean(allItems.length) && (view === "map" || view === "china") && (
        <section className="opp-firefly-stage-card fade-in">
          <div className="opp-firefly-map-layout">
            <div className="opp-map-canvas-card">
              <div className="opp-firefly-map-head">
                <div>
                  <div className="opp-group-title">
                    {isChinaMap ? <MapPin size={15} /> : <MapIcon size={15} />}
                    {isChinaMap ? "中国省份分布" : "世界地图分布"}
                  </div>
                  <p className="muted" style={{ fontSize: 12.5, margin: "4px 0 0" }}>
                    {isChinaMap
                      ? "点击地区筛选机会，圆点颜色表示资助类型"
                      : "每只萤火虫落在对应国家附近 · 颜色表示资助力度 · 点击查看"}
                  </p>
                </div>
                {selectedRegion !== "all" && (
                  <button
                    type="button"
                    className="subtab-btn active"
                    onClick={() => setSelectedRegion("all")}
                  >
                    全部地区
                  </button>
                )}
              </div>
              {isChinaMap ? (
                <div className="opp-china-map-scroll">
                <svg
                  className="opp-map-svg opp-china-map-svg"
                  viewBox={`0 0 ${CHINA_MAP_W} ${CHINA_MAP_H}`}
                  role="img"
                  aria-label="中国各地区机会分布"
                >
                  <defs>
                    {Object.entries(FUNDING_META).map(([key, meta]) => (
                      <radialGradient key={key} id={`map-firefly-${key}`}>
                        <stop offset="0%" stopColor={meta.color} stopOpacity="0.42" />
                        <stop offset="100%" stopColor={meta.color} stopOpacity="0" />
                      </radialGradient>
                    ))}
                  </defs>
                  <g className="map-grid">
                    {[0, 80, 160, 240, 320, 400, 480, 560, 640].map((x) => (
                      <line key={`cvx-${x}`} x1={x} y1={0} x2={x} y2={CHINA_MAP_H} />
                    ))}
                    {[0, 60, 120, 180, 240, 300, 360, 420].map((y) => (
                      <line key={`chy-${y}`} x1={0} y1={y} x2={CHINA_MAP_W} y2={y} />
                    ))}
                  </g>
                  <g className="china-province-layer">
                    {CHINA_PROVINCES.map((province) => {
                      const count = chinaProvinceCounts[province.short] || 0;
                      const active = selectedRegion === province.short;
                      const selectable = count > 0;
                      const select = () => {
                        if (!selectable) return;
                        setSelectedRegion(active ? "all" : province.short);
                        setSelected(null);
                      };
                      return (
                        <g
                          key={province.short}
                          className={`china-province ${selectable ? "has-data" : ""} ${active ? "active" : ""}`}
                          role={selectable ? "button" : undefined}
                          tabIndex={selectable ? 0 : undefined}
                          onClick={select}
                          onKeyDown={(event) => {
                            if (selectable && (event.key === "Enter" || event.key === " ")) {
                              event.preventDefault();
                              select();
                            }
                          }}
                        >
                          <title>{`${province.name} · ${count} 个机会`}</title>
                          {province.paths.map((d, idx) => (
                            <path key={idx} d={d} />
                          ))}
                        </g>
                      );
                    })}
                  </g>
                  <g>
                    {chinaMapDots.map((point) => {
                      const r = 2.7;
                      return (
                        <g
                          key={point.key}
                          className="map-firefly"
                          role="button"
                          tabIndex={0}
                          onClick={() => setSelected(point.art)}
                          onKeyDown={(event) => {
                            if (event.key === "Enter" || event.key === " ") {
                              event.preventDefault();
                              setSelected(point.art);
                            }
                          }}
                        >
                          <title>{`${point.art.opportunity?.zh_title || point.art.title} · ${point.province}`}</title>
                          <circle cx={point.x} cy={point.y} r={r * 3.5} fill={`url(#map-firefly-${point.funding})`} />
                          <circle
                            cx={point.x}
                            cy={point.y}
                            r={r}
                            fill={point.color}
                            stroke="var(--surface)"
                            strokeWidth={0.7}
                          />
                        </g>
                      );
                    })}
                  </g>
                  <g className="china-province-labels" aria-hidden="true">
                    {CHINA_PROVINCES.map((province) => {
                      const count = chinaProvinceCounts[province.short] || 0;
                      const offset = [0, -6];
                      const x = province.label[0] + offset[0];
                      const y = province.label[1] + offset[1];
                      return (
                        <text
                          key={province.short}
                          x={x}
                          y={y}
                          className={`china-province-label ${count > 0 ? "has-data" : ""}`}
                          textAnchor="middle"
                        >
                          {province.short}
                          {count > 0 ? (
                            <tspan className="china-province-label-count" dx="2">· {count}</tspan>
                          ) : null}
                        </text>
                      );
                    })}
                  </g>
                </svg>
                </div>
              ) : (
                <svg
                  className="opp-map-svg"
                  viewBox={`0 0 ${MAP_W} ${MAP_H}`}
                  role="img"
                  aria-label="机会萤火虫世界地图分布"
                >
                  <defs>
                    {Object.entries(FUNDING_META).map(([key, meta]) => (
                      <radialGradient key={key} id={`map-firefly-${key}`}>
                        <stop offset="0%" stopColor={meta.color} stopOpacity="0.42" />
                        <stop offset="100%" stopColor={meta.color} stopOpacity="0" />
                      </radialGradient>
                    ))}
                  </defs>
                  <g className="map-grid">
                    {[0, 60, 120, 180, 240, 300, 360, 420, 480, 540, 600, 660, 720].map((x) => (
                      <line key={`mvx-${x}`} x1={x} y1={0} x2={x} y2={MAP_H} />
                    ))}
                    {[40, 80, 120, 160, 200, 240, 280].map((y) => (
                      <line key={`mhy-${y}`} x1={0} y1={y} x2={MAP_W} y2={y} />
                    ))}
                  </g>
                  <g className="map-land">
                    {WORLD_LANDS.map((poly, i) => (
                      <polygon
                        key={`mland-${i}`}
                        points={poly
                          .map(([lon, lat]) => {
                            const { x, y } = project(lat, lon);
                            return `${x.toFixed(1)},${y.toFixed(1)}`;
                          })
                          .join(" ")}
                      />
                    ))}
                  </g>
                  <g>
                    {mapVisible.map((point) => {
                      if (point.x == null || point.y == null) return null;
                      const fkey = point.funding;
                      const r = 2.8;
                      return (
                        <g
                          key={point.art.id}
                          className="map-firefly"
                          role="button"
                          tabIndex={0}
                          onClick={() => setSelected(point.art)}
                          onKeyDown={(event) => {
                            if (event.key === "Enter" || event.key === " ") {
                              event.preventDefault();
                              setSelected(point.art);
                            }
                          }}
                        >
                          <title>{`${point.art.opportunity?.zh_title || point.art.title} · ${point.place.label}`}</title>
                          <circle cx={point.x} cy={point.y} r={r * 4.2} fill={`url(#map-firefly-${fkey})`} />
                          <circle
                            cx={point.x}
                            cy={point.y}
                            r={r}
                            fill={point.color}
                            stroke="var(--surface)"
                            strokeWidth={0.7}
                          />
                        </g>
                      );
                    })}
                  </g>
                </svg>
              )}
              {isChinaMap && chinaGroups.length === 0 && (
                <p className="muted" style={{ fontSize: 12.5, margin: "8px 0 0" }}>
                  当前筛选下暂无可定位到省份的机会。
                </p>
              )}
              <div className="opp-firefly-legend">
                {FUNDING_ORDER.map((key) => (
                  <span key={key}>
                    <i style={{ background: FUNDING_META[key].color }} />
                    {FUNDING_META[key].label}
                  </span>
                ))}
              </div>
            </div>
            <aside className="opp-map-side opp-firefly-regions">
              <div className="opp-group-head" style={{ marginBottom: 8 }}>
                <div className="opp-group-title">
                  <MapPin size={14} /> {isChinaMap ? "省份分布" : "地区分布"}
                </div>
                <span className="opp-group-count">
                  {isChinaMap ? chinaVisible.length : mapVisible.length} 个机会
                </span>
              </div>
              <div className="opp-map-region-list">
                {(isChinaMap ? chinaGroups : mapRegionGroups).map(([key, group]) => (
                  <button
                    key={key}
                    type="button"
                    className={`opp-map-region ${selectedRegion === key ? "active" : ""}`}
                    onClick={() => {
                      setSelectedRegion(selectedRegion === key ? "all" : key);
                      setSelected(null);
                    }}
                  >
                    <span>{group.label}</span>
                    <strong>{group.count}</strong>
                  </button>
                ))}
              </div>
              {isChinaMap && (
                <p className="muted opp-map-list-note">
                  多地点岗位按省份分别计数；点击省份可查看对应机会。
                </p>
              )}
              {isChinaMap && selectedRegion !== "all" && (
                <div className="opp-china-visible-list">
                  {chinaVisible.length === 0 ? (
                    <span className="muted" style={{ fontSize: 12 }}>该筛选下暂无机会</span>
                  ) : (
                    chinaVisible.map((row) => (
                      <button
                        key={row.art.id}
                        type="button"
                        className={`opp-china-visible-item ${selected?.id === row.art.id ? "active" : ""}`}
                        onClick={() => setSelected(row.art)}
                      >
                        <span>{row.art.opportunity?.zh_title || row.art.title}</span>
                        <small>{row.art.opportunity?.location || "地点待确认"}</small>
                      </button>
                    ))
                  )}
                </div>
              )}
            </aside>
          </div>
        </section>
      )}

      {selected && (
        <div style={{ marginTop: 16 }}>
          <FireflyDetail art={selected} onClose={() => setSelected(null)} />
        </div>
      )}
    </div>
  );
}
