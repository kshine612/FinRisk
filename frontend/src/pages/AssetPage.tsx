import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { useAssetRisk, useAssets, useIndicators, usePrices } from "../api/hooks";
import { COLORS, TimeSeriesChart, type ChartRow, type SeriesSpec } from "../components/charts";
import { ForecastCard } from "./ForecastCard";
import { OutlookCard } from "./OutlookCard";
import { PatternsCard } from "./PatternsCard";
import { Card, Empty, ErrorNotice, Loading, Metric, Notes, SyntheticBadge } from "../components/ui";
import { formatDate, formatNumber, formatPercent } from "../format";

const INDICATORS = "sma_20,sma_50,bollinger,rsi_14";
const RANGES = [
  { label: "3M", days: 63 },
  { label: "6M", days: 126 },
  { label: "1Y", days: 252 },
  { label: "All", days: Infinity },
] as const;

const OVERLAYS: Array<SeriesSpec & { on: boolean }> = [
  { key: "sma_20", label: "SMA 20", color: COLORS.a, on: true },
  { key: "sma_50", label: "SMA 50", color: COLORS.b, on: true },
  { key: "bollinger_upper", label: "Bollinger upper", color: COLORS.band, dashed: true, on: false },
  { key: "bollinger_lower", label: "Bollinger lower", color: COLORS.band, dashed: true, on: false },
];

export function AssetPage() {
  const { assetId = "" } = useParams();
  const assets = useAssets();
  const asset = assets.data?.find((a) => a.id === assetId);
  const prices = usePrices(assetId);
  const indicators = useIndicators(assetId, INDICATORS);
  const [range, setRange] = useState<(typeof RANGES)[number]["label"]>("1Y");
  const [shown, setShown] = useState<Record<string, boolean>>(
    Object.fromEntries(OVERLAYS.map((o) => [o.key, o.on])),
  );
  const [window, setWindow] = useState(252);
  const [base, setBase] = useState("");
  const risk = useAssetRisk(assetId, window, base);

  const rows = useMemo<ChartRow[]>(() => {
    const bars = prices.data?.items ?? [];
    const byDate = new Map(indicators.data?.rows.map((r) => [r.as_of, r.values]));
    const merged = bars.map((bar) => ({
      date: bar.trade_date,
      price: Number(bar.adjusted_close ?? bar.close),
      ...(byDate.get(bar.trade_date) ?? {}),
    }));
    const limit = RANGES.find((r) => r.label === range)?.days ?? Infinity;
    return Number.isFinite(limit) ? merged.slice(-limit) : merged;
  }, [prices.data, indicators.data, range]);

  const series: SeriesSpec[] = [
    { key: "price", label: "Adjusted close", color: COLORS.price },
    ...OVERLAYS.filter((o) => shown[o.key]),
  ];
  const noPrices = prices.data && prices.data.items.length === 0;
  const currency = asset?.currency ?? "";

  return (
    <>
      <p className="crumbs">
        <Link to="/assets">Assets</Link> / {asset?.symbol ?? "…"}
      </p>
      <div className="page-head">
        <div>
          <h1>
            {asset?.symbol} <span className="muted light">{asset?.name}</span>
          </h1>
          <p className="muted small">
            {asset && `${asset.exchange} · ${asset.currency} · ${asset.price_unit.replace("_", " ").toLowerCase()}`}{" "}
            <SyntheticBadge show={indicators.data?.synthetic_data ?? false} />
          </p>
        </div>
      </div>

      <ErrorNotice error={prices.error ?? assets.error} />
      {(prices.isLoading || assets.isLoading) && <Loading />}
      {noPrices && <Empty>No prices stored for this asset yet. Run the ingest command on the backend.</Empty>}

      {assetId && !noPrices && <OutlookCard assetId={assetId} />}
      {assetId && !noPrices && <ForecastCard assetId={assetId} />}
      {assetId && !noPrices && <PatternsCard assetId={assetId} />}

      {rows.length > 0 && (
        <Card
          title="Price"
          action={
            <div className="segmented" role="group" aria-label="Date range">
              {RANGES.map((r) => (
                <button
                  key={r.label}
                  type="button"
                  aria-pressed={range === r.label}
                  onClick={() => setRange(r.label)}
                >
                  {r.label}
                </button>
              ))}
            </div>
          }
        >
          <div className="toggles">
            {OVERLAYS.map((o) => (
              <label key={o.key} className="check">
                <input
                  type="checkbox"
                  checked={shown[o.key] ?? false}
                  onChange={(e) => setShown({ ...shown, [o.key]: e.target.checked })}
                />
                {o.label}
              </label>
            ))}
          </div>
          <TimeSeriesChart rows={rows} series={series} label={`${asset?.symbol ?? "Asset"} price chart`} />
          <ErrorNotice error={indicators.error} />
          <h3>RSI (14)</h3>
          <TimeSeriesChart
            rows={rows}
            series={[{ key: "rsi_14", label: "RSI 14", color: COLORS.a }]}
            height={160}
            yDomain={[0, 100]}
            referenceLines={[30, 70]}
            label={`${asset?.symbol ?? "Asset"} RSI chart`}
          />
        </Card>
      )}

      {!noPrices && (
        <Card
          title="Risk"
          action={
            <div className="controls">
              <label className="inline">
                Window
                <select value={window} onChange={(e) => setWindow(Number(e.target.value))}>
                  <option value={252}>1 year</option>
                  <option value={504}>2 years</option>
                  <option value={756}>3 years</option>
                </select>
              </label>
              <label className="inline">
                Measure in
                <select value={base} onChange={(e) => setBase(e.target.value)}>
                  <option value="">{currency || "Asset currency"}</option>
                  {["INR", "USD"].filter((c) => c !== currency).map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          }
        >
          <ErrorNotice error={risk.error} />
          {risk.isLoading && <Loading />}
          {risk.data && (
            <>
              <div className="metrics">
                <Metric label="Annual return" value={formatPercent(risk.data.annualized_return)} />
                <Metric label="Volatility" value={formatPercent(risk.data.annualized_volatility)} />
                <Metric label="Sharpe" value={formatNumber(risk.data.sharpe_ratio)} />
                <Metric label="Sortino" value={formatNumber(risk.data.sortino_ratio)} />
                <Metric
                  label="Max drawdown"
                  value={formatPercent(risk.data.max_drawdown.depth)}
                  hint={`${formatDate(risk.data.max_drawdown.peak_date)} to ${formatDate(risk.data.max_drawdown.trough_date)}`}
                />
                <Metric label="1-day VaR (95%)" value={formatPercent(risk.data.value_at_risk_1d)} hint="Loss exceeded on about 5% of days" />
                <Metric label="1-day shortfall" value={formatPercent(risk.data.expected_shortfall_1d)} hint="Average loss on those days" />
              </div>
              <Notes notes={risk.data.notes} />
            </>
          )}
        </Card>
      )}
    </>
  );
}
