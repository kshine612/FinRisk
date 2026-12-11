import { useOutlook } from "../api/hooks";
import { Card, ErrorNotice, Loading, Notes } from "../components/ui";

const FACTOR_LABELS: Record<string, string> = {
  momentum: "Momentum",
  trend: "Trend",
  volatility: "Calm (volatility)",
  drawdown: "Distance from high",
  rsi: "RSI balance",
};

export function OutlookCard({ assetId }: { assetId: string }) {
  const { data, error, isLoading } = useOutlook(assetId);
  return (
    <Card title="Outlook score">
      <ErrorNotice error={error} />
      {isLoading && <Loading />}
      {data && (
        <>
          <p className="score-line">
            <strong className="big" aria-label="Outlook score">
              {data.score.toFixed(0)}
            </strong>
            <span className="muted"> / 100 · </span>
            <span className="badge">{data.label}</span>
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Factor</th>
                  <th className="num">Score</th>
                  <th className="num">Weight</th>
                  <th>What it measures</th>
                </tr>
              </thead>
              <tbody>
                {data.factors.map((f) => (
                  <tr key={f.name}>
                    <td>{FACTOR_LABELS[f.name] ?? f.name}</td>
                    <td className="num">{f.score.toFixed(0)}</td>
                    <td className="num">{Math.round(f.weight * 100)}%</td>
                    <td className="muted small">{f.explanation}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Notes notes={data.notes} />
        </>
      )}
    </Card>
  );
}
