import { useState } from "react";

import { useOptimization } from "../../api/hooks";
import type { Objective } from "../../api/types";
import { COLORS, PercentBarChart } from "../../components/charts";
import { Card, ErrorNotice, Loading, Notes, SyntheticBadge } from "../../components/ui";
import { OBJECTIVE_LABELS, formatNumber, formatPercent } from "../../format";

const DESCRIPTIONS: Record<Objective, string> = {
  min_variance: "Finds the mix that would have had the smallest swings over the window.",
  max_sharpe: "Finds the mix with the best return per unit of risk over the window.",
  risk_parity: "Spreads risk, not money, as evenly as possible across the holdings.",
};

export function OptimizePanel({ portfolioId }: { portfolioId: string }) {
  const [objective, setObjective] = useState<Objective>("min_variance");
  const [maxPercent, setMaxPercent] = useState(60);
  const [window, setWindow] = useState(252);
  const { data, error, isLoading } = useOptimization(portfolioId, objective, maxPercent / 100, window, true);

  return (
    <>
      <Card title="Optimize allocation">
        <div className="form-row">
          <label>
            Objective
            <select value={objective} onChange={(e) => setObjective(e.target.value as Objective)}>
              {(Object.keys(OBJECTIVE_LABELS) as Objective[]).map((o) => (
                <option key={o} value={o}>
                  {OBJECTIVE_LABELS[o]}
                </option>
              ))}
            </select>
          </label>
          <label>
            Max weight per asset: {maxPercent}%
            <input
              type="range"
              min={10}
              max={100}
              step={5}
              value={maxPercent}
              onChange={(e) => setMaxPercent(Number(e.target.value))}
            />
          </label>
          <label>
            Window
            <select value={window} onChange={(e) => setWindow(Number(e.target.value))}>
              <option value={252}>1 year</option>
              <option value={504}>2 years</option>
              <option value={756}>3 years</option>
            </select>
          </label>
        </div>
        <p className="muted small">{DESCRIPTIONS[objective]}</p>
        <ErrorNotice error={error} />
        {isLoading && <Loading />}
      </Card>

      {data && (
        <>
          <Card title="Current vs suggested">
            <PercentBarChart
              label="Current and suggested weights by asset"
              rows={data.allocations.map((a) => ({
                name: a.symbol,
                current: a.current_weight,
                target: a.target_weight,
              }))}
              bars={[
                { key: "current", label: "Current", color: COLORS.b },
                { key: "target", label: "Suggested", color: COLORS.a },
              ]}
            />
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th />
                    <th className="num">Annual return</th>
                    <th className="num">Volatility</th>
                    <th className="num">Sharpe</th>
                  </tr>
                </thead>
                <tbody>
                  {(["current", "target"] as const).map((k) => (
                    <tr key={k}>
                      <th scope="row">{k === "current" ? "Current" : "Suggested"}</th>
                      <td className="num">{formatPercent(data[k].annualized_return)}</td>
                      <td className="num">{formatPercent(data[k].annualized_volatility)}</td>
                      <td className="num">{formatNumber(data[k].sharpe_ratio)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!data.converged && (
              <div className="notice warn">The optimizer did not fully converge; treat this result with care.</div>
            )}
            <div className="notice info">
              This is measured on the same history it was fitted to, so it shows what would have worked, not what will.
              It ignores trading costs and taxes and does not change your portfolio.
            </div>
            <p className="muted small">
              {data.observations} daily returns in {data.currency}. <SyntheticBadge show={data.synthetic_data} />
            </p>
            <Notes notes={data.notes} />
          </Card>
        </>
      )}
    </>
  );
}
