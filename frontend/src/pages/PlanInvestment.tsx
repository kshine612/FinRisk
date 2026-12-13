import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { useRecommendation, type RecommendationParams } from "../api/hooks";
import type { RecommendationProfile, RiskProfile } from "../api/types";
import { FanChart } from "../components/charts";
import { Card, ErrorNotice, Loading, Metric, Notes, SyntheticBadge } from "../components/ui";
import { formatMoney, formatNumber, formatPercent } from "../format";

const HORIZONS = [1, 2, 3, 5, 10];
const RISKS: Array<{ value: RiskProfile; label: string }> = [
  { value: "conservative", label: "Conservative" },
  { value: "balanced", label: "Balanced" },
  { value: "aggressive", label: "Growth" },
];

function outlookClass(label: string): string {
  if (label === "Strong" || label === "Positive") return "badge ok";
  if (label === "Weak" || label === "Poor") return "badge bad";
  return "badge";
}

function years(n: number): string {
  return `${n} year${n === 1 ? "" : "s"}`;
}

export function PlanInvestment() {
  const [searchParams] = useSearchParams();
  const initialAmount = Number(searchParams.get("amount"));
  const [amount, setAmount] = useState(initialAmount > 0 ? String(initialAmount) : "100000");
  const [currency, setCurrency] = useState("INR");
  const [horizon, setHorizon] = useState(3);
  const [risk, setRisk] = useState<RiskProfile>("balanced");
  const [submitted, setSubmitted] = useState<RecommendationParams | null>(
    initialAmount > 0 ? { amount: initialAmount, currency: "INR", horizon_years: 3, risk: "balanced" } : null,
  );
  const [shown, setShown] = useState<RiskProfile | null>(null);
  const { data, error, isFetching } = useRecommendation(submitted);

  function submit(event: FormEvent) {
    event.preventDefault();
    const value = Number(amount);
    if (!(value > 0)) return;
    setShown(null);
    setSubmitted({ amount: value, currency, horizon_years: horizon, risk });
  }

  const money = (v: number) => formatMoney(Math.round(v), data?.currency ?? currency);
  const profile: RecommendationProfile | undefined =
    data?.profiles.find((p) => p.risk === shown) ?? data?.recommended;
  const best = data?.ranking[0];

  return (
    <>
      <div className="page-head">
        <h1>Plan my investment</h1>
      </div>

      <Card title="How much do you want to invest?">
        <form className="form-row" onSubmit={submit}>
          <label>
            Amount
            <input
              type="number"
              required
              min={1}
              step="any"
              inputMode="decimal"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
            />
          </label>
          <label>
            Currency
            <select value={currency} onChange={(e) => setCurrency(e.target.value)}>
              <option>INR</option>
              <option>USD</option>
            </select>
          </label>
          <label>
            For how long
            <select value={horizon} onChange={(e) => setHorizon(Number(e.target.value))}>
              {HORIZONS.map((h) => (
                <option key={h} value={h}>
                  {years(h)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Comfort with ups and downs
            <select value={risk} onChange={(e) => setRisk(e.target.value as RiskProfile)}>
              {RISKS.map((r) => (
                <option key={r.value} value={r.value}>
                  {r.label}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" className="button primary" disabled={isFetching}>
            {isFetching ? "Working…" : "Get recommendation"}
          </button>
        </form>
        <p className="muted small">
          Educational tool on sample data. It shows how a mix could have behaved and a range of possible futures, not
          advice or a promise.
        </p>
        <ErrorNotice error={error} />
        {isFetching && !data && <Loading label="Building your recommendation" />}
      </Card>

      {data && profile && (
        <>
          {best && (
            <Card title="Best single pick right now">
              <p>
                <strong>
                  {best.symbol} — {best.name}
                </strong>{" "}
                <span className={outlookClass(best.outlook_label)}>{best.outlook_label}</span>
              </p>
              <p className="muted small">
                Ranked first of {data.ranking.length} assets by outlook score and past return per unit of risk. Putting
                everything in one asset is riskier than the mixes below, which spread {money(data.amount)} across
                several.
              </p>
            </Card>
          )}

          <Card title={`Recommended split of ${money(data.amount)}`}>
            <div className="form-row" role="group" aria-label="Risk profile">
              {data.profiles.map((p) => (
                <button
                  key={p.risk}
                  type="button"
                  className={`button${p.risk === profile.risk ? " primary" : ""}`}
                  aria-pressed={p.risk === profile.risk}
                  onClick={() => setShown(p.risk)}
                >
                  {p.title}
                </button>
              ))}
            </div>
            <p className="muted small">{profile.description}</p>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Asset</th>
                    <th>Share</th>
                    <th>Amount</th>
                    <th>≈ Units</th>
                    <th>Outlook</th>
                  </tr>
                </thead>
                <tbody>
                  {profile.allocations.map((a) => (
                    <tr key={a.asset_id}>
                      <td>
                        <Link to={`/assets/${a.asset_id}`}>{a.symbol}</Link>
                        <div className="muted small">{a.name}</div>
                      </td>
                      <td>
                        <div className="share-bar" aria-hidden="true">
                          <span style={{ width: `${Math.round(a.weight * 100)}%` }} />
                        </div>
                        {formatPercent(a.weight, 1)}
                      </td>
                      <td>{money(a.amount)}</td>
                      <td title={`at ${formatMoney(a.price, data.currency)} each`}>{formatNumber(a.units, 3)}</td>
                      <td>
                        <span className={outlookClass(a.outlook_label)}>{a.outlook_label}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="metrics">
              <Metric
                label="Past yearly return of this mix"
                value={formatPercent(profile.historical_return, 1)}
                hint={`Over the last ${data.observations} trading days. Past results do not repeat.`}
              />
              <Metric label="Past yearly volatility" value={formatPercent(profile.historical_volatility, 1)} />
              <Metric label="Past Sharpe ratio" value={formatNumber(profile.historical_sharpe)} />
            </div>
          </Card>

          <Card title={`Where ${money(data.amount)} could be in ${years(data.horizon_years)}`}>
            <FanChart
              label="Projected value of the investment over time"
              points={profile.projection.bands}
              startValue={data.amount}
              formatValue={money}
            />
            <div className="metrics">
              <Metric label="Middle outcome" value={money(profile.projection.terminal_value.p50 ?? 0)} />
              <Metric
                label="Likely range (5th–95th)"
                value={`${money(profile.projection.terminal_value.p5 ?? 0)} – ${money(profile.projection.terminal_value.p95 ?? 0)}`}
              />
              <Metric label="Chance of ending lower" value={formatPercent(profile.projection.probability_of_loss, 1)} />
              <Metric
                label="Average loss in the worst 5%"
                value={formatPercent(profile.projection.expected_shortfall_5pct, 1)}
              />
              <Metric
                label="Typical worst dip on the way"
                value={formatPercent(profile.projection.max_drawdown_median, 1)}
              />
            </div>
            <p className="muted small">
              {profile.projection.paths.toLocaleString("en-US")} simulated futures built from past daily moves.{" "}
              <SyntheticBadge show={data.synthetic_data} />
            </p>
          </Card>

          <Card title="Compare the three styles">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Style</th>
                    <th>Past return / yr</th>
                    <th>Past volatility</th>
                    <th>Middle outcome</th>
                    <th>Likely range</th>
                    <th>Chance of loss</th>
                  </tr>
                </thead>
                <tbody>
                  {data.profiles.map((p) => (
                    <tr key={p.risk}>
                      <td>{p.title}</td>
                      <td>{formatPercent(p.historical_return, 1)}</td>
                      <td>{formatPercent(p.historical_volatility, 1)}</td>
                      <td>{money(p.projection.terminal_value.p50 ?? 0)}</td>
                      <td>
                        {money(p.projection.terminal_value.p5 ?? 0)} – {money(p.projection.terminal_value.p95 ?? 0)}
                      </td>
                      <td>{formatPercent(p.projection.probability_of_loss, 1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card title="All assets ranked">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Asset</th>
                    <th>Outlook</th>
                    <th>Past return / yr</th>
                    <th>Volatility</th>
                    <th>Sharpe</th>
                  </tr>
                </thead>
                <tbody>
                  {data.ranking.map((r) => (
                    <tr key={r.asset_id}>
                      <td>{r.rank}</td>
                      <td>
                        <Link to={`/assets/${r.asset_id}`}>{r.symbol}</Link>
                        <div className="muted small">{r.name}</div>
                      </td>
                      <td>
                        <span className={outlookClass(r.outlook_label)}>{r.outlook_label}</span> {Math.round(r.outlook_score)}
                      </td>
                      <td>{formatPercent(r.annual_return, 1)}</td>
                      <td>{formatPercent(r.annual_volatility, 1)}</td>
                      <td>{formatNumber(r.sharpe)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Notes notes={data.notes} />
          </Card>
        </>
      )}
    </>
  );
}
