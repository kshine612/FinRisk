import { useState } from "react";

import { useJobRuns } from "../api/hooks";
import { useAuth } from "../auth/AuthContext";
import { Card, Empty, ErrorNotice, Loading } from "../components/ui";
import { formatDateTime, formatDuration } from "../format";

const NAMES: Record<string, string> = { daily_ingestion: "Daily data ingestion" };

function summary(result: Record<string, unknown> | null): string {
  if (!result) return "";
  return Object.entries(result)
    .map(([key, value]) => {
      const label = key.replace(/_/g, " ");
      if (value !== null && typeof value === "object") {
        const count = Array.isArray(value) ? value.length : Object.keys(value).length;
        return count > 0 ? `${label}: ${count}` : "";
      }
      return `${label}: ${String(value)}`;
    })
    .filter(Boolean)
    .join(" · ");
}

export function JobsPage() {
  const { user } = useAuth();
  if (user && !user.is_admin) return <AdminOnly />;
  return <JobsList />;
}

function AdminOnly() {
  return (
    <Card title="Administrators only">
      <p>Background job history is visible to administrators. Ask an administrator for access.</p>
    </Card>
  );
}

function JobsList() {
  const [name, setName] = useState("");
  const { data, error, isLoading, refetch, isFetching } = useJobRuns(name);

  return (
    <>
      <div className="page-head">
        <h1>Background jobs</h1>
        <label className="inline">
          Job
          <select value={name} onChange={(e) => setName(e.target.value)}>
            <option value="">All</option>
            <option value="daily_ingestion">Daily data ingestion</option>
          </select>
        </label>
        <button type="button" className="button ghost" onClick={() => void refetch()} disabled={isFetching}>
          Refresh
        </button>
      </div>
      <ErrorNotice error={error} />
      {isLoading && <Loading />}
      {data && (
        <Card>
          {data.length === 0 ? (
            <Empty>No runs yet. The daily ingestion records a run each time it executes.</Empty>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Started</th>
                    <th>Job</th>
                    <th>Status</th>
                    <th className="num">Try</th>
                    <th className="num">Took</th>
                    <th>Details</th>
                  </tr>
                </thead>
                <tbody>
                  {data.map((run) => (
                    <tr key={run.id}>
                      <td>{formatDateTime(run.started_at)}</td>
                      <th scope="row">{NAMES[run.name] ?? run.name}</th>
                      <td>
                        <span className={`badge ${run.status === "succeeded" ? "ok" : run.status === "failed" ? "bad" : "warn"}`}>
                          {run.status}
                        </span>
                      </td>
                      <td className="num">{run.attempt}</td>
                      <td className="num">{formatDuration(run.started_at, run.finished_at)}</td>
                      <td className="small">
                        {run.error ? <span className="neg">{run.error}</span> : <span className="muted">{summary(run.result)}</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </>
  );
}
