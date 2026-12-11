import { usePerformance } from "../../api/hooks";
import { GrowthChart } from "../../components/charts";
import { Card, ErrorNotice, Loading, Metric, Notes, SyntheticBadge } from "../../components/ui";
import { formatDate, formatMoney, formatPercent } from "../../format";

export function PerformancePanel({ portfolioId }: { portfolioId: string }) {
  const { data, error, isLoading } = usePerformance(portfolioId);
  return (
    <>
      <ErrorNotice error={error} />
      {isLoading && <Loading label="Replaying your transactions" />}
      {data && (
        <>
          <Card title="Performance">
            <div className="metrics">
              <Metric label="Current value" value={formatMoney(data.current_value_base, data.currency)} />
              <Metric label="Money put in (net)" value={formatMoney(data.net_invested_base, data.currency)} />
              <Metric
                label="Gain"
                value={formatMoney(data.gain_base, data.currency)}
                hint="Current value minus net money put in"
              />
              <Metric label="Time-weighted return" value={formatPercent(data.twr_total, 1)} hint="Ignores the timing of deposits" />
              <Metric
                label="Per year"
                value={data.twr_annualized === null ? "–" : formatPercent(data.twr_annualized, 1)}
                hint={data.twr_annualized === null ? "Needs at least 60 days of history" : undefined}
              />
              <Metric label="Worst fall" value={formatPercent(-data.max_drawdown, 1)} />
            </div>
            <p className="muted small">
              {formatDate(data.start_date)} to {formatDate(data.end_date)} · <SyntheticBadge show={data.synthetic_data} />
            </p>
          </Card>
          <Card title="Value and money put in">
            <GrowthChart
              label="Portfolio value compared with net money invested"
              series={[
                {
                  name: "Value",
                  color: "var(--c-price)",
                  points: data.curve.map((p) => ({ date: p.date, value: p.value_base })),
                },
                {
                  name: "Net invested",
                  color: "var(--c-b)",
                  points: data.curve.map((p) => ({ date: p.date, value: p.net_invested_base })),
                },
              ]}
              baseline={null}
            />
          </Card>
          <Card title="Growth of 1.00 (time-weighted)">
            <GrowthChart
              label="Time-weighted growth of one unit"
              series={[
                {
                  name: "Portfolio",
                  color: "var(--c-a)",
                  points: data.curve.map((p) => ({ date: p.date, value: p.twr_index })),
                },
              ]}
            />
            <Notes notes={data.notes} />
          </Card>
        </>
      )}
    </>
  );
}
