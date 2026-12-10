import { useState, type FormEvent } from "react";

import { useStress } from "../../api/hooks";
import type { Shock } from "../../api/types";
import { HorizontalImpactChart } from "../../components/charts";
import { Card, ErrorNotice, Loading, Notes, SyntheticBadge } from "../../components/ui";
import { formatDate, formatMoney, formatPercent } from "../../format";

const HORIZON_LABELS: Record<number, string> = { 1: "Worst single day", 5: "Worst 5 days", 21: "Worst 21 days" };

function toFraction(text: string): number {
  const value = Number(text);
  return Number.isFinite(value) ? value / 100 : 0;
}

export function StressPanel({ portfolioId }: { portfolioId: string }) {
  const [custom, setCustom] = useState<Shock[]>([]);
  const [name, setName] = useState("");
  const [equity, setEquity] = useState("-10");
  const [gold, setGold] = useState("0");
  const [fx, setFx] = useState("0");
  const { data, error, isLoading } = useStress(portfolioId, custom, true);

  function addScenario(event: FormEvent) {
    event.preventDefault();
    setCustom([
      ...custom,
      { name: name.trim(), equity: toFraction(equity), gold: toFraction(gold), fx: toFraction(fx) },
    ]);
    setName("");
  }

  const currency = data?.currency ?? "";
  return (
    <>
      <Card title="What if…">
        <p className="muted small">
          Each scenario applies a one-off price change to every asset of that class at once. They are assumptions to
          test your portfolio against, not predictions.
        </p>
        <ErrorNotice error={error} />
        {isLoading && <Loading />}
        {data && (
          <>
            <HorizontalImpactChart
              label="Portfolio change under each scenario"
              rows={data.scenarios.map((s) => ({ name: s.name, value: s.change_pct }))}
            />
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Scenario</th>
                    <th className="num">Equities</th>
                    <th className="num">Gold</th>
                    <th className="num">FX</th>
                    <th className="num">Change ({currency})</th>
                    <th className="num">Change</th>
                    <th className="num">Value after</th>
                  </tr>
                </thead>
                <tbody>
                  {data.scenarios.map((s) => (
                    <tr key={s.name} title={s.description}>
                      <td>
                        {s.name} {s.custom && <span className="badge">Yours</span>}
                      </td>
                      <td className="num">{formatPercent(s.equity, 0)}</td>
                      <td className="num">{formatPercent(s.gold, 0)}</td>
                      <td className="num">{formatPercent(s.fx, 0)}</td>
                      <td className={`num ${s.change_base < 0 ? "neg" : "pos"}`}>{formatMoney(s.change_base, currency)}</td>
                      <td className={`num ${s.change_pct < 0 ? "neg" : "pos"}`}>{formatPercent(s.change_pct, 1)}</td>
                      <td className="num">{formatMoney(s.value_after_base, currency)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </Card>

      <Card title="Try your own scenario">
        <form className="form-grid" onSubmit={addScenario}>
          <label>
            Name
            <input required maxLength={60} value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label>
            Equities (%)
            <input type="number" step="any" min={-99} max={500} value={equity} onChange={(e) => setEquity(e.target.value)} />
          </label>
          <label>
            Gold (%)
            <input type="number" step="any" min={-99} max={500} value={gold} onChange={(e) => setGold(e.target.value)} />
          </label>
          <label>
            Foreign currencies vs {currency || "base"} (%)
            <input type="number" step="any" min={-90} max={500} value={fx} onChange={(e) => setFx(e.target.value)} />
          </label>
          <button type="submit" className="button primary" disabled={!name.trim() || custom.length >= 10}>
            Add scenario
          </button>
        </form>
        {custom.length > 0 && (
          <p>
            <button type="button" className="button link" onClick={() => setCustom([])}>
              Remove my {custom.length} scenario{custom.length > 1 ? "s" : ""}
            </button>
          </p>
        )}
      </Card>

      {data && (
        <Card title="Worst moments in the history">
          <p className="muted small">
            The worst stretches of your current mix over the last {data.observations} trading days, applied to today&apos;s
            value. History can be beaten.
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th />
                  <th className="num">Return</th>
                  <th className="num">Change ({currency})</th>
                  <th>When</th>
                </tr>
              </thead>
              <tbody>
                {data.historical.map((w) => (
                  <tr key={w.horizon_days}>
                    <th scope="row">{HORIZON_LABELS[w.horizon_days] ?? `Worst ${w.horizon_days} days`}</th>
                    <td className="num neg">{formatPercent(w.worst_return, 2)}</td>
                    <td className="num neg">{formatMoney(w.change_base, currency)}</td>
                    <td>
                      {w.start_date === w.end_date
                        ? formatDate(w.start_date)
                        : `${formatDate(w.start_date)} to ${formatDate(w.end_date)}`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted small">
            <SyntheticBadge show={data.synthetic_data} />
          </p>
          <Notes notes={data.notes} />
        </Card>
      )}
    </>
  );
}
