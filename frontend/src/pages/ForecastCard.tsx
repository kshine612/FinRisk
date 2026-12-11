import { useState } from "react";

import { useForecast } from "../api/hooks";
import { FanChart } from "../components/charts";
import { Card, ErrorNotice, Loading, Metric, Notes, SyntheticBadge } from "../components/ui";
import { formatDate, formatMoney, formatPercent } from "../format";

const HORIZONS = [
  { days: 5, label: "1 week" },
  { days: 21, label: "1 month" },
  { days: 63, label: "3 months" },
  { days: 126, label: "6 months" },
];

export function ForecastCard({ assetId }: { assetId: string }) {
  const [horizon, setHorizon] = useState(21);
  const [drift, setDrift] = useState("zero");
  const { data, error, isLoading } = useForecast(assetId, horizon, drift);
  return (
    <Card title="Price range forecast">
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
          Assumed drift
          <select value={drift} onChange={(e) => setDrift(e.target.value)}>
            <option value="zero">None (flat middle)</option>
            <option value="historical">Past average return</option>
          </select>
        </label>
      </div>
      <ErrorNotice error={error} />
      {isLoading && <Loading />}
      {data && (
        <>
          <FanChart
            label={`Plausible price range for ${data.symbol}`}
            points={data.cone}
            startValue={data.last_price}
            formatValue={(v) => formatMoney(v, data.currency)}
          />
          <div className="metrics">
            <Metric label="Last price" value={formatMoney(data.last_price, data.currency)} />
            <Metric label="Likely range (90%)" value={`${formatMoney(data.cone[data.cone.length - 1]?.p5 ?? 0, data.currency)} to ${formatMoney(data.cone[data.cone.length - 1]?.p95 ?? 0, data.currency)}`} />
            <Metric label="Volatility now (per year)" value={formatPercent(data.annualized_volatility, 1)} hint="Recent days weigh more" />
            {data.calibration && (
              <Metric
                label="Past accuracy of the 90% range"
                value={formatPercent(data.calibration.coverage_90, 0)}
                hint={`Tested on ${data.calibration.forecasts} past forecasts; 90% would be ideal`}
              />
            )}
          </div>
          <p className="muted small">
            As of {formatDate(data.as_of)} · <SyntheticBadge show={data.synthetic_data} />
          </p>
          <Notes notes={data.notes} />
        </>
      )}
    </Card>
  );
}
