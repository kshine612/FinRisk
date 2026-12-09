import { useState } from "react";

import { usePortfolioRisk } from "../../api/hooks";
import { COLORS, PercentBarChart } from "../../components/charts";
import { Card, ErrorNotice, Loading, Metric, Notes, SyntheticBadge } from "../../components/ui";
import { formatDate, formatNumber, formatPercent } from "../../format";

export function RiskPanel({ portfolioId }: { portfolioId: string }) {
  const [window, setWindow] = useState(252);
  const { data, error, isLoading } = usePortfolioRisk(portfolioId, window, true);

  return (
    <>
      <Card
        title="Portfolio risk"
        action={
          <label className="inline">
            Window
            <select value={window} onChange={(e) => setWindow(Number(e.target.value))}>
              <option value={252}>1 year</option>
              <option value={504}>2 years</option>
              <option value={756}>3 years</option>
            </select>
          </label>
        }
      >
        <ErrorNotice error={error} />
        {isLoading && <Loading />}
        {data && (
          <>
            <div className="metrics">
              <Metric label="Annual return" value={formatPercent(data.annualized_return)} />
              <Metric label="Volatility" value={formatPercent(data.annualized_volatility)} />
              <Metric label="Sharpe" value={formatNumber(data.sharpe_ratio)} />
              <Metric label="Sortino" value={formatNumber(data.sortino_ratio)} />
              <Metric
                label="Max drawdown"
                value={formatPercent(data.max_drawdown.depth)}
                hint={`${formatDate(data.max_drawdown.peak_date)} to ${formatDate(data.max_drawdown.trough_date)}`}
              />
              <Metric label="1-day VaR (95%)" value={formatPercent(data.value_at_risk_1d)} hint="Loss exceeded on about 5% of days" />
              <Metric label="1-day shortfall" value={formatPercent(data.expected_shortfall_1d)} hint="Average loss on those days" />
            </div>
            <p className="muted small">
              {data.observations} daily returns, {formatDate(data.start_date)} to {formatDate(data.end_date)}, in{" "}
              {data.currency}. <SyntheticBadge show={data.synthetic_data} />
            </p>
            <Notes notes={data.notes} />
          </>
        )}
      </Card>

      {data && (
        <>
          <Card title="Where the risk comes from">
            <PercentBarChart
              label="Weight and share of risk by asset"
              rows={data.contributions.map((c) => ({ name: c.symbol, weight: c.weight, risk: c.risk_share }))}
              bars={[
                { key: "weight", label: "Weight", color: COLORS.a },
                { key: "risk", label: "Share of risk", color: COLORS.b },
              ]}
            />
            <p className="muted small">
              An asset whose share of risk is larger than its weight adds more volatility than its size suggests.
            </p>
          </Card>
          <Card title="Correlations">
            <Correlations matrix={data.correlations} />
          </Card>
        </>
      )}
    </>
  );
}

function Correlations({ matrix }: { matrix: Record<string, Record<string, number | null>> }) {
  const names = Object.keys(matrix);
  return (
    <div className="table-wrap">
      <table className="corr">
        <thead>
          <tr>
            <th />
            {names.map((n) => (
              <th key={n} className="num">
                {n}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {names.map((row) => (
            <tr key={row}>
              <th scope="row">{row}</th>
              {names.map((col) => {
                const value = matrix[row]?.[col] ?? null;
                const strength = value === null ? 0 : Math.min(Math.abs(value), 1);
                const tone = value !== null && value < 0 ? "var(--c-b)" : "var(--c-a)";
                return (
                  <td
                    key={col}
                    className="num"
                    style={{ background: `color-mix(in srgb, ${tone} ${Math.round(strength * 40)}%, transparent)` }}
                  >
                    {formatNumber(value)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
