import { useState } from "react";

import { usePatterns } from "../api/hooks";
import { Card, Empty, ErrorNotice, Loading, Notes } from "../components/ui";
import { formatDate } from "../format";

const LIMIT = 12;

export function PatternsCard({ assetId }: { assetId: string }) {
  const [days, setDays] = useState(90);
  const [showAll, setShowAll] = useState(false);
  const { data, error, isLoading } = usePatterns(assetId, days);
  return (
    <Card title="Pattern detection">
      <div className="form-row">
        <label>
          Look back
          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
          >
            {[30, 90, 250, 500].map((n) => (
              <option key={n} value={n}>{`${n} trading days`}</option>
            ))}
          </select>
        </label>
      </div>
      <ErrorNotice error={error} />
      {isLoading && <Loading />}
      {data && data.patterns.length === 0 && (
        <Empty>No patterns in this period.</Empty>
      )}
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
              {(showAll ? data.patterns : data.patterns.slice(0, LIMIT)).map(
                (p) => (
                  <tr key={`${p.date}-${p.pattern}`}>
                    <td>{formatDate(p.date)}</td>
                    <th scope="row">{p.label}</th>
                    <td
                      className={
                        p.direction === "bullish"
                          ? "pos"
                          : p.direction === "bearish"
                            ? "neg"
                            : ""
                      }
                    >
                      {p.direction}
                    </td>
                    <td className="muted small">{p.description}</td>
                  </tr>
                ),
              )}
            </tbody>
          </table>
        </div>
      )}
      {data && data.patterns.length > LIMIT && (
        <button
          type="button"
          className="button ghost"
          onClick={() => setShowAll((v) => !v)}
        >
          {showAll ? "Show fewer" : `Show all ${data.patterns.length}`}
        </button>
      )}
      {data && <Notes notes={data.notes} />}
    </Card>
  );
}
