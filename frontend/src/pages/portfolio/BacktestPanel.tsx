import { useState } from "react";

import { useBacktest } from "../../api/hooks";
import { GrowthChart, STRATEGY_COLORS } from "../../components/charts";
import { Card, ErrorNotice, Loading, Notes, SyntheticBadge } from "../../components/ui";
import { formatDate, formatPercent } from "../../format";

const NAMES: Record<string, string> = {
  equal_weight: "Equal weight",
  min_variance: "Minimum variance",
  risk_parity: "Risk parity",
  max_sharpe: "Maximum Sharpe",
  current: "Current weights (reference)",
};

export function BacktestPanel({ portfolioId }: { portfolioId: string }) {
  const [lookback, setLookback] = useState(252);
  const [rebalance, setRebalance] = useState(21);
  const [costBps, setCostBps] = useState(10);
  const [maxWeight, setMaxWeight] = useState(1);
  const { data, error, isLoading } = useBacktest(portfolioId, {
    lookback,
    rebalance_every: rebalance,
    cost_bps: costBps,
    max_weight: maxWeight,
  });

  return (
    <>
      <Card title="How would each strategy have done?">
        <p className="muted small">
          Each strategy chooses weights using only the days before every rebalance, then holds them until the next one.
          This is a test on history, not a promise.
        </p>
        <div className="form-row">
          <label>
            Look-back
            <select value={lookback} onChange={(e) => setLookback(Number(e.target.value))}>
              {[126, 252, 378, 504].map((n) => (
                <option key={n} value={n}>{`${n} days`}</option>
              ))}
            </select>
          </label>
          <label>
            Rebalance every
            <select value={rebalance} onChange={(e) => setRebalance(Number(e.target.value))}>
              {[
                [5, "week"],
                [21, "month"],
                [63, "quarter"],
              ].map(([n, name]) => (
                <option key={n} value={n}>{`${String(name)} (${n} days)`}</option>
              ))}
            </select>
          </label>
          <label>
            Trading cost (basis points)
            <input type="number" min={0} max={500} step={1} value={costBps} onChange={(e) => setCostBps(Number(e.target.value))} />
          </label>
          <label>
            Max weight per asset
            <select value={maxWeight} onChange={(e) => setMaxWeight(Number(e.target.value))}>
              {[1, 0.7, 0.5, 0.4].map((n) => (
                <option key={n} value={n}>{formatPercent(n, 0)}</option>
              ))}
            </select>
          </label>
        </div>
        <ErrorNotice error={error} />
        {isLoading && <Loading label="Backtesting" />}
      </Card>

      {data && (
        <Card title="Growth of 1.00">
          <GrowthChart
            label="Growth of one unit invested in each strategy"
            series={data.strategies.map((s, i) => ({
              name: NAMES[s.strategy] ?? s.strategy,
              color: STRATEGY_COLORS[i % STRATEGY_COLORS.length] ?? "var(--c-price)",
              points: s.curve,
            }))}
          />
          <p className="muted small">
            {formatDate(data.start_date)} to {formatDate(data.end_date)} · <SyntheticBadge show={data.synthetic_data} />
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Strategy</th>
                  <th className="num">Total return</th>
                  <th className="num">Per year</th>
                  <th className="num">Volatility</th>
                  <th className="num">Sharpe</th>
                  <th className="num">Worst fall</th>
                  <th className="num">Turnover / rebalance</th>
                </tr>
              </thead>
              <tbody>
                {data.strategies.map((s) => (
                  <tr key={s.strategy}>
                    <th scope="row">{NAMES[s.strategy] ?? s.strategy}</th>
                    <td className={`num ${s.total_return < 0 ? "neg" : "pos"}`}>{formatPercent(s.total_return, 1)}</td>
                    <td className="num">{formatPercent(s.annualized_return, 1)}</td>
                    <td className="num">{formatPercent(s.annualized_volatility, 1)}</td>
                    <td className="num">{s.sharpe_ratio === null ? "–" : s.sharpe_ratio.toFixed(2)}</td>
                    <td className="num neg">{formatPercent(-s.max_drawdown, 1)}</td>
                    <td className="num">{formatPercent(s.average_turnover, 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Notes notes={data.notes} />
        </Card>
      )}
    </>
  );
}
