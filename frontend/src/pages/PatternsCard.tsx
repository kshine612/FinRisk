import { useState } from "react";

import { usePatterns } from "../api/hooks";
import { Card, Empty, ErrorNotice, Loading, Notes } from "../components/ui";
import { formatDate } from "../format";

export function PatternsCard({ assetId }: { assetId: string }) {
  const [days, setDays] = useState(90);
  const { data, error, isLoading } = usePatterns(assetId, days);
  return (
    <Card title="Pattern detection">
      <label>
        Look back
        <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
          {[30, 90, 250, 500].map((n) => (
            <option key={n} value={n}>{`${n} trading days`}</option>
          ))}
        </select>
      </label>
      <ErrorNotice error={error} />
      {isLoading && <Loading />}
      {data && data.patterns.length === 0 && <Empty>No patterns in this period.</Empty>}
      {data && data.patterns.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Pattern</th>
                <th>Reading</th>
                <th>What it means</th>
              </tr>
            </thead>
            <tbody>
              {data.patterns.map((p) => (
                <tr key={`${p.date}-${p.pattern}`}>
                  <td>{formatDate(p.date)}</td>
                  <th scope="row">{p.label}</th>
                  <td className={p.direction === "bullish" ? "pos" : p.direction === "bearish" ? "neg" : ""}>
                    {p.direction}
                  </td>
                  <td className="muted small">{p.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && <Notes notes={data.notes} />}
    </Card>
  );
}
