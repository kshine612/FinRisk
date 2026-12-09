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
          <Metric label="Open positions" value={String(data.positions.length)} />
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
                <th className="num">Value ({base})</th>
                <th className="num">Unrealized P&amp;L</th>
                <th className="num">Realized P&amp;L</th>
                <th className="num">Weight</th>
              </tr>
            </thead>
            <tbody>
              {data.positions.map((p) => (
                <tr key={p.asset_id}>
                  <td>
                    {p.symbol} <span className="muted small">{p.currency}</span>
                  </td>
                  <td className="num">{trimDecimal(p.quantity)}</td>
                  <td className="num">{formatMoney(p.average_cost, p.currency)}</td>
                  <td className="num">{formatMoney(p.last_price, p.currency)}</td>
                  <td className="num">{formatMoney(p.market_value_base, base)}</td>
                  <td className={`num ${(p.unrealized_pnl ?? 0) < 0 ? "neg" : "pos"}`}>
                    {formatMoney(p.unrealized_pnl, p.currency)}
                  </td>
                  <td className={`num ${Number(p.realized_pnl) < 0 ? "neg" : "pos"}`}>
                    {formatMoney(p.realized_pnl, p.currency)}
                  </td>
                  <td className="num">{formatPercent(p.weight, 1)}</td>
                </tr>
              ))}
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
