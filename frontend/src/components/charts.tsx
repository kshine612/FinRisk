import {
  Bar,
  BarChart,
  CartesianGrid,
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
