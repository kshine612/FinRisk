import { usePositions } from "../../api/hooks";
import { COLORS, PercentBarChart } from "../../components/charts";
import { Card, Empty, ErrorNotice, Loading, Metric, Notes, SyntheticBadge } from "../../components/ui";
import { formatMoney, formatPercent, trimDecimal } from "../../format";

export function PositionsPanel({ portfolioId }: { portfolioId: string }) {
  const { data, error, isLoading } = usePositions(portfolioId);
  if (isLoading) return <Loading />;
  if (error) return <ErrorNotice error={error} />;
  if (!data) return null;

  if (data.positions.length === 0) {
    return <Empty>No open positions. Record a buy on the Transactions tab.</Empty>;
  }
  const base = data.base_currency;
  const weighted = data.positions.filter((p) => p.weight !== null);

  return (
    <>
      <Card>
        <div className="metrics">
          <Metric label={`Total value (${base})`} value={formatMoney(data.total_market_value_base, base)} />
          <Metric label={`Cost basis (${base})`} value={formatMoney(data.total_cost_basis_base, base)} hint="At the exchange rate on each trade date" />
          <PnlMetric label="Unrealized P&L" value={data.total_unrealized_pnl_base} base={base} />
          <PnlMetric label="Realized P&L" value={data.total_realized_pnl_base} base={base} hint="Includes positions you have since closed" />
        </div>
        <SyntheticBadge show={data.positions.some((p) => p.synthetic_data)} />
      </Card>

      <Card title="Positions">
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Symbol</th>
                <th className="num">Quantity</th>
                <th className="num">Avg cost</th>
                <th className="num">Last price</th>
                <th className="num">Cost ({base})</th>
                <th className="num">Value ({base})</th>
                <th className="num">Unrealized P&amp;L ({base})</th>
                <th className="num">Return</th>
                <th className="num">Weight</th>
              </tr>
            </thead>
            <tbody>
              {data.positions.map((p) => {
                const pnl = p.unrealized_pnl_base;
                const ret = pnl !== null && p.cost_basis_base > 0 ? pnl / p.cost_basis_base : null;
                return (
                  <tr key={p.asset_id}>
                    <td>
                      {p.symbol} <span className="muted small">{p.currency}</span>
                    </td>
                    <td className="num">{trimDecimal(p.quantity)}</td>
                    <td className="num">{formatMoney(p.average_cost, p.currency)}</td>
                    <td className="num">{formatMoney(p.last_price, p.currency)}</td>
                    <td className="num">{formatMoney(p.cost_basis_base, base)}</td>
                    <td className="num">{formatMoney(p.market_value_base, base)}</td>
                    <td
                      className={`num ${(pnl ?? 0) < 0 ? "neg" : "pos"}`}
                      title={`In ${p.currency}: ${formatMoney(p.unrealized_pnl, p.currency)} (price moves only)`}
                    >
                      {formatMoney(pnl, base)}
                    </td>
                    <td className={`num ${(ret ?? 0) < 0 ? "neg" : "pos"}`}>{formatPercent(ret, 1)}</td>
                    <td className="num">{formatPercent(p.weight, 1)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <Notes notes={data.notes} />
      </Card>

      {weighted.length > 0 && (
        <Card title="Allocation">
          <PercentBarChart
            label="Portfolio weights by asset"
            rows={weighted.map((p) => ({ name: p.symbol, weight: p.weight ?? 0 }))}
            bars={[{ key: "weight", label: "Weight", color: COLORS.a }]}
          />
        </Card>
      )}
    </>
  );
}

function PnlMetric({ label, value, base, hint }: { label: string; value: number; base: string; hint?: string }) {
  return (
    <div className="metric" title={hint}>
      <span className="metric-label">{label} ({base})</span>
      <span className={`metric-value ${value < 0 ? "neg" : "pos"}`}>{formatMoney(value, base)}</span>
    </div>
  );
}
