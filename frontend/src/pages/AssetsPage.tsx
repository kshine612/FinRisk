import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { useAssets } from "../api/hooks";
import { Card, Empty, ErrorNotice, Loading } from "../components/ui";

export function AssetsPage() {
  const { data, error, isLoading } = useAssets();
  const [filter, setFilter] = useState("all");

  const visible = useMemo(
    () => (data ?? []).filter((a) => filter === "all" || a.asset_class === filter),
    [data, filter],
  );

  return (
    <>
      <div className="page-head">
        <h1>Assets</h1>
        <label className="inline">
          Class
          <select value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="all">All</option>
            <option value="EQUITY">Equity</option>
            <option value="GOLD">Gold</option>
          </select>
        </label>
      </div>
      <ErrorNotice error={error} />
      {isLoading && <Loading />}
      {data && (
        <Card>
          {visible.length === 0 ? (
            <Empty>No assets yet. Seed the reference data on the backend.</Empty>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Symbol</th>
                    <th>Name</th>
                    <th>Class</th>
                    <th>Exchange</th>
                    <th>Currency</th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map((asset) => (
                    <tr key={asset.id}>
                      <td>
                        <Link to={`/assets/${asset.id}`}>{asset.symbol}</Link>
                      </td>
                      <td>{asset.name}</td>
                      <td>{asset.asset_class === "GOLD" ? "Gold" : "Equity"}</td>
                      <td>{asset.exchange}</td>
                      <td>{asset.currency}</td>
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
