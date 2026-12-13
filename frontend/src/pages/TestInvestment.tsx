import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { useAssessment, useAssets, type AssessmentParams } from "../api/hooks";
import type { AssetVerdict, RiskProfile } from "../api/types";
import { FanChart } from "../components/charts";
import { Card, ErrorNotice, Loading, Metric, Notes, SyntheticBadge } from "../components/ui";
import { formatMoney, formatNumber, formatPercent } from "../format";

const HORIZONS = [1, 2, 3, 5, 10];
const VERDICT_TEXT = { viable: "Looks viable", mixed: "Mixed", avoid: "Not recommended" } as const;
const VERDICT_CLASS = { viable: "badge ok", mixed: "badge warn", avoid: "badge bad" } as const;

function Verdict({ verdict }: { verdict: AssetVerdict["verdict"] }) {
  return <span className={VERDICT_CLASS[verdict]}>{VERDICT_TEXT[verdict]}</span>;
}

export function TestInvestment() {
  const assets = useAssets();
  const [selected, setSelected] = useState<string[]>([]);
  const [capital, setCapital] = useState("100000");
  const [currency, setCurrency] = useState("INR");
  const [horizon, setHorizon] = useState(3);
  const [risk, setRisk] = useState<RiskProfile>("balanced");
  const [submitted, setSubmitted] = useState<AssessmentParams | null>(null);
  const { data, error, isFetching } = useAssessment(submitted);

  function toggle(id: string) {
    setSelected((current) => (current.includes(id) ? current.filter((x) => x !== id) : [...current, id]));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const value = Number(capital);
    if (selected.length === 0 || !(value > 0)) return;
    setSubmitted({ asset_ids: selected, capital: value, currency, horizon_years: horizon, risk });
  }

  const money = (v: number) => formatMoney(Math.round(v), data?.currency ?? currency);

  return (
    <>
      <div className="page-head">
        <h1>Test my idea</h1>
      </div>

      <Card title="Which assets are you thinking of investing in?">
        <ErrorNotice error={assets.error} />
        {assets.isLoading && <Loading />}
        <form onSubmit={submit}>
          <fieldset className="asset-picks">
            <legend className="muted small">Pick one or more</legend>
            {assets.data?.map((a) => (
              <label key={a.id} className="pick">
                <input type="checkbox" checked={selected.includes(a.id)} onChange={() => toggle(a.id)} />
                <span>
                  <strong>{a.symbol}</strong> <span className="muted small">{a.name}</span>
                </span>
              </label>
            ))}
          </fieldset>
          <div className="form-row">
            <label>
              Money available
              <input
                type="number"
                required
                min={1}
                step="any"
                inputMode="decimal"
                value={capital}
                onChange={(e) => setCapital(e.target.value)}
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
                    {h} year{h === 1 ? "" : "s"}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Comfort with ups and downs
              <select value={risk} onChange={(e) => setRisk(e.target.value as RiskProfile)}>
                <option value="conservative">Conservative</option>
                <option value="balanced">Balanced</option>
                <option value="aggressive">Growth</option>
              </select>
            </label>
            <button type="submit" className="button primary" disabled={selected.length === 0 || isFetching}>
              {isFetching ? "Working…" : "Is it viable?"}
            </button>
          </div>
        </form>
        <p className="muted small">
          Educational tool on sample data. Past behaviour does not guarantee future results, and this is not advice.
        </p>
        <ErrorNotice error={error} />
      </Card>

      {data && (
        <>
          <Card title="Verdict">
            <p className="verdict-line">
              <Verdict verdict={data.verdict} /> {data.headline}
            </p>
            <div className="metrics">
              <Metric label="Suggested to invest" value={money(data.invest_amount)} hint={`${formatPercent(data.invested_share, 0)} of what you have`} />
              <Metric label="Keep aside" value={money(data.keep_amount)} />
              <Metric
                label="Bad-case loss on everything you have"
                value={formatPercent(data.worst_case_loss_total, 1)}
                hint="5th-percentile outcome over your period, relative to all the money available"
              />
              <Metric label="Loss you said you can accept" value={`up to ${formatPercent(data.max_loss_accepted, 0)}`} />
            </div>
          </Card>

          <Card title="Asset by asset">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Asset</th>
                    <th>Verdict</th>
                    <th>Put in</th>
                    <th>≈ Units</th>
                    <th>Past return / yr</th>
                    <th>Volatility</th>
                  </tr>
                </thead>
                <tbody>
                  {data.assets.map((a) => (
                    <tr key={a.asset_id}>
                      <td>
                        <Link to={`/assets/${a.asset_id}`}>{a.symbol}</Link>
                        <div className="muted small">{a.name}</div>
                      </td>
                      <td>
                        <Verdict verdict={a.verdict} />
                        <ul className="notes">
                          {a.reasons.map((r) => (
                            <li key={r}>{r}</li>
                          ))}
                        </ul>
                      </td>
                      <td>{a.amount > 0 ? `${money(a.amount)} (${formatPercent(a.weight, 0)})` : "—"}</td>
                      <td>{a.amount > 0 ? formatNumber(a.units, 3) : "—"}</td>
                      <td>{formatPercent(a.annual_return, 1)}</td>
                      <td>{formatPercent(a.annual_volatility, 1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          {data.projection && (
            <Card title={`Where ${money(data.invest_amount)} could be in ${data.horizon_years} year${data.horizon_years === 1 ? "" : "s"}`}>
              <FanChart
                label="Projected value of the suggested investment"
                points={data.projection.bands}
                startValue={data.invest_amount}
                formatValue={money}
              />
              <div className="metrics">
                <Metric label="Middle outcome" value={money(data.projection.terminal_value.p50 ?? 0)} />
                <Metric
                  label="Likely range (5th–95th)"
                  value={`${money(data.projection.terminal_value.p5 ?? 0)} – ${money(data.projection.terminal_value.p95 ?? 0)}`}
                />
                <Metric label="Chance of ending lower" value={formatPercent(data.projection.probability_of_loss, 1)} />
              </div>
              <p className="muted small">
                {data.projection.paths.toLocaleString("en-US")} simulated futures built from past daily moves.{" "}
                <SyntheticBadge show={data.synthetic_data} />
              </p>
            </Card>
          )}
          <Card>
            <Notes notes={data.notes} />
          </Card>
        </>
      )}
      {isFetching && !data && <Loading label="Assessing" />}
    </>
  );
}
