import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatDate, formatNumber, formatPercent } from "../format";

export const COLORS = {
  price: "var(--c-price)",
  a: "var(--c-a)",
  b: "var(--c-b)",
  band: "var(--c-band)",
  grid: "var(--border)",
  text: "var(--muted)",
};

const axisProps = { stroke: COLORS.text, tick: { fill: COLORS.text, fontSize: 12 } } as const;

export interface SeriesSpec {
  key: string;
  label: string;
  color: string;
  dashed?: boolean;
}

export interface ChartRow {
  date: string;
  [key: string]: number | string | null;
}

export function TimeSeriesChart({
  rows,
  series,
  height = 320,
  yDomain,
  referenceLines = [],
  label,
}: {
  rows: ChartRow[];
  series: SeriesSpec[];
  height?: number;
  yDomain?: [number | "auto", number | "auto"];
  referenceLines?: number[];
  label: string;
}) {
  return (
    <div role="img" aria-label={label} style={{ width: "100%", height }}>
      <ResponsiveContainer>
        <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid stroke={COLORS.grid} strokeDasharray="3 3" />
          <XAxis dataKey="date" tickFormatter={formatDate} minTickGap={48} {...axisProps} />
          <YAxis domain={yDomain ?? ["auto", "auto"]} width={64} tickFormatter={(v: number) => formatNumber(v, 0)} {...axisProps} />
          <Tooltip
            labelFormatter={(value) => formatDate(String(value))}
            formatter={(value, name) => [formatNumber(typeof value === "number" ? value : null), String(name)]}
            contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)" }}
          />
          <Legend />
          {referenceLines.map((y) => (
            <ReferenceLine key={y} y={y} stroke={COLORS.text} strokeDasharray="4 4" />
          ))}
          {series.map((s) => (
            <Line
              key={s.key}
              type="monotone"
              dataKey={s.key}
              name={s.label}
              stroke={s.color}
              strokeWidth={s.key === "price" ? 2 : 1.5}
              strokeDasharray={s.dashed ? "5 4" : undefined}
              dot={false}
              isAnimationActive={false}
              connectNulls={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export interface BarSpec {
  key: string;
  label: string;
  color: string;
}

export function PercentBarChart({
  rows,
  bars,
  label,
  height = 260,
}: {
  rows: Array<{ name: string } & Record<string, number | string>>;
  bars: BarSpec[];
  label: string;
  height?: number;
}) {
  return (
    <div role="img" aria-label={label} style={{ width: "100%", height }}>
      <ResponsiveContainer>
        <BarChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid stroke={COLORS.grid} strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="name" {...axisProps} />
          <YAxis tickFormatter={(v: number) => formatPercent(v, 0)} width={52} {...axisProps} />
          <Tooltip
            formatter={(value, name) => [formatPercent(typeof value === "number" ? value : null), String(name)]}
            contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)" }}
          />
          {bars.length > 1 && <Legend />}
          {bars.map((b) => (
            <Bar key={b.key} dataKey={b.key} name={b.label} fill={b.color} isAnimationActive={false} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Short axis labels such as 3.9M or 1,820, so they fit on a phone. */
function compactTick(v: number): string {
  return Math.abs(v) >= 10000
    ? new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(v)
    : Math.abs(v) >= 100
      ? v.toFixed(0)
      : v.toFixed(2);
}

export interface FanPoint {
  day: number;
  p5: number;
  p25: number;
  p50: number;
  p75: number;
  p95: number;
}

export function FanChart({
  points,
  startValue,
  formatValue,
  label,
  height = 340,
}: {
  points: FanPoint[];
  startValue: number;
  formatValue: (value: number) => string;
  label: string;
  height?: number;
}) {
  const lines: Array<{ key: keyof FanPoint; name: string; color: string; dash?: string; width: number }> = [
    { key: "p95", name: "95th percentile", color: COLORS.band, dash: "5 4", width: 1.5 },
    { key: "p75", name: "75th", color: COLORS.a, dash: "2 3", width: 1.5 },
    { key: "p50", name: "Median", color: COLORS.price, width: 2.25 },
    { key: "p25", name: "25th", color: COLORS.b, dash: "2 3", width: 1.5 },
    { key: "p5", name: "5th percentile", color: COLORS.band, dash: "5 4", width: 1.5 },
  ];
  return (
    <div role="img" aria-label={label} style={{ width: "100%", height }}>
      <ResponsiveContainer>
        <LineChart data={points} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid stroke={COLORS.grid} strokeDasharray="3 3" />
          <XAxis dataKey="day" type="number" domain={[0, "dataMax"]} tickFormatter={(d: number) => `${d}d`} {...axisProps} />
          <YAxis width={56} domain={["auto", "auto"]} tickFormatter={compactTick} {...axisProps} />
          <Tooltip
            labelFormatter={(d) => `Day ${String(d)}`}
            formatter={(value, name) => [formatValue(typeof value === "number" ? value : 0), String(name)]}
            contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)" }}
          />
          <Legend />
          <ReferenceLine y={startValue} stroke={COLORS.text} strokeDasharray="4 4" />
          {lines.map((l) => (
            <Line
              key={l.key}
              type="monotone"
              dataKey={l.key}
              name={l.name}
              stroke={l.color}
              strokeWidth={l.width}
              strokeDasharray={l.dash}
              dot={false}
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function HorizontalImpactChart({
  rows,
  label,
  height = 300,
}: {
  rows: Array<{ name: string; value: number }>;
  label: string;
  height?: number;
}) {
  return (
    <div role="img" aria-label={label} style={{ width: "100%", height }}>
      <ResponsiveContainer>
        <BarChart data={rows} layout="vertical" margin={{ top: 8, right: 24, bottom: 0, left: 8 }}>
          <CartesianGrid stroke={COLORS.grid} strokeDasharray="3 3" horizontal={false} />
          <XAxis type="number" tickFormatter={(v: number) => formatPercent(v, 0)} {...axisProps} />
          <YAxis type="category" dataKey="name" width={170} {...axisProps} />
          <ReferenceLine x={0} stroke={COLORS.text} />
          <Tooltip
            formatter={(value) => [formatPercent(typeof value === "number" ? value : null), "Portfolio change"]}
            contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)" }}
          />
          <Bar dataKey="value" isAnimationActive={false}>
            {rows.map((r) => (
              <Cell key={r.name} fill={r.value < 0 ? "var(--neg)" : "var(--pos)"} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export interface CurveSeries {
  name: string;
  color: string;
  points: Array<{ date: string; value: number }>;
}

export const STRATEGY_COLORS = ["var(--c-price)", "var(--c-a)", "var(--c-b)", "#b45309", "#7c3aed"];

export function GrowthChart({
  series,
  label,
  height = 340,
  baseline = 1,
}: {
  series: CurveSeries[];
  label: string;
  height?: number;
  baseline?: number | null;
}) {
  const byDate = new Map<string, Record<string, number | string>>();
  for (const s of series) {
    for (const p of s.points) {
      const row = byDate.get(p.date) ?? { date: p.date };
      row[s.name] = p.value;
      byDate.set(p.date, row);
    }
  }
  const data = [...byDate.values()].sort((a, b) => String(a.date).localeCompare(String(b.date)));
  return (
    <div role="img" aria-label={label} style={{ width: "100%", height }}>
      <ResponsiveContainer>
        <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid stroke={COLORS.grid} strokeDasharray="3 3" />
          <XAxis dataKey="date" tickFormatter={(d: string) => formatDate(d)} minTickGap={48} {...axisProps} />
          <YAxis width={56} domain={["auto", "auto"]} tickFormatter={compactTick} {...axisProps} />
          <Tooltip
            labelFormatter={(d) => formatDate(String(d))}
            formatter={(value, name) => [typeof value === "number" ? (Math.abs(value) >= 1000 ? value.toLocaleString("en", { maximumFractionDigits: 0 }) : value.toFixed(3)) : String(value), String(name)]}
            contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)" }}
          />
          <Legend />
          {baseline !== null && <ReferenceLine y={baseline} stroke={COLORS.text} strokeDasharray="4 4" />}
          {series.map((s) => (
            <Line key={s.name} type="monotone" dataKey={s.name} stroke={s.color} strokeWidth={2} dot={false} isAnimationActive={false} />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
