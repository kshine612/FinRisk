import { useState } from "react";

import { useSimulation } from "../../api/hooks";
import type { SimulationMethod } from "../../api/types";
import { FanChart } from "../../components/charts";
import { Card, ErrorNotice, Loading, Metric, Notes, SyntheticBadge } from "../../components/ui";
import { formatMoney, formatPercent } from "../../format";

const HORIZONS = [
  { days: 63, label: "3 months" },
  { days: 126, label: "6 months" },
  { days: 252, label: "1 year" },
  { days: 504, label: "2 years" },
  { days: 756, label: "3 years" },
];

export function SimulationPanel({ portfolioId }: { portfolioId: string }) {
  const [horizon, setHorizon] = useState(252);
  const [paths, setPaths] = useState(2000);
  const [method, setMethod] = useState<SimulationMethod>("bootstrap");
  const [seed, setSeed] = useState(42);
  const { data, error, isLoading, isFetching } = useSimulation(portfolioId, { horizon, paths, method, seed });
  const currency = data?.currency ?? "";
  const money = (v: number) => formatMoney(Math.round(v), currency);

  return (
    <>
      <Card
        title="Where could this portfolio be?"
        action={
          <button type="button" className="button" disabled={isFetching} onClick={() => setSeed(Math.floor(Math.random() * 1_000_000))}>
            Run again with a new seed
          </button>
        }
      >
        <div className="form-row">
          <label>
            Look ahead
            <select value={horizon} onChange={(e) => setHorizon(Number(e.target.value))}>
              {HORIZONS.map((h) => (
                <option key={h.days} value={h.days}>
                  {h.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Simulated paths
            <select value={paths} onChange={(e) => setPaths(Number(e.target.value))}>
              {[1000, 2000, 5000].map((n) => (
                <option key={n} value={n}>
                  {n.toLocaleString("en-US")}
                </option>
              ))}
            </select>
          </label>
          <label>
            Method
            <select value={method} onChange={(e) => setMethod(e.target.value as SimulationMethod)}>
              <option value="bootstrap">Resample history</option>
              <option value="normal">Normal distribution</option>
            </select>
          </label>
        </div>
        <ErrorNotice error={error} />
        {isLoading && <Loading label="Simulating" />}
      </Card>

      {data && (
        <>
          <Card title="Range of outcomes">
            <FanChart
              label="Simulated portfolio value over time"
              points={data.bands}
              startValue={data.start_value_base}
              formatValue={(v) => formatMoney(Math.round(v), currency)}
            />
            <p className="muted small">
              Dotted line: today&apos;s value. In 9 of 10 simulated futures the portfolio ended between the 5th and 95th
              percentile lines.
            </p>
            <div className="metrics">
              <Metric label="Median outcome" value={money(data.terminal_value_base.p50 ?? 0)} />
              <Metric
                label="Likely range (5th–95th)"
                value={`${money(data.terminal_value_base.p5 ?? 0)} – ${money(data.terminal_value_base.p95 ?? 0)}`}
              />
              <Metric label="Chance of ending lower" value={formatPercent(data.probability_of_loss, 1)} />
              <Metric
                label="Average loss in the worst 5%"
                value={formatPercent(data.expected_shortfall_5pct, 1)}
                hint="Average fall, among the 5% of simulated futures that ended lowest"
              />
              <Metric label="Typical worst dip" value={formatPercent(data.max_drawdown_median, 1)} hint="Median of the largest peak-to-trough fall in each path" />
              <Metric label="Bad-case dip (95th)" value={formatPercent(data.max_drawdown_p95, 1)} hint="1 in 20 paths had a larger fall than this" />
            </div>
            <p className="muted small">
              {data.paths.toLocaleString("en-US")} paths, seed {data.seed}, fitted to {data.observations} days of history.{" "}
              <SyntheticBadge show={data.synthetic_data} />
            </p>
            <Notes notes={data.notes} />
          </Card>
        </>
      )}
    </>
  );
}
