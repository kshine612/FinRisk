import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { useCreatePortfolio, useDeletePortfolio, usePortfolios } from "../api/hooks";
import { Card, Empty, ErrorNotice, Loading } from "../components/ui";
import { formatDate } from "../format";

const CURRENCIES = ["INR", "USD"];

export function PortfoliosPage() {
  const { data, error, isLoading } = usePortfolios();
  const create = useCreatePortfolio();
  const remove = useDeletePortfolio();
  const [name, setName] = useState("");
  const [currency, setCurrency] = useState("INR");

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate({ name: name.trim(), base_currency: currency }, { onSuccess: () => setName("") });
  }

  return (
    <>
      <div className="page-head">
        <h1>Portfolios</h1>
      </div>

      <Card title="New portfolio">
        <form className="form-row" onSubmit={submit}>
          <label>
            Name
            <input required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label>
            Base currency
            <select value={currency} onChange={(e) => setCurrency(e.target.value)}>
              {CURRENCIES.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <button type="submit" className="button primary" disabled={create.isPending || !name.trim()}>
            Create
          </button>
        </form>
        <ErrorNotice error={create.error} />
      </Card>

      <ErrorNotice error={error ?? remove.error} />
      {isLoading && <Loading />}
      {data && data.length === 0 && <Empty>No portfolios yet. Create one above to start recording trades.</Empty>}
      {data && data.length > 0 && (
        <Card>
          <ul className="list">
            {data.map((p) => (
              <li key={p.id}>
                <div>
                  <Link to={`/portfolios/${p.id}`}>{p.name}</Link>
                  <span className="muted small">
                    {" "}
                    · {p.base_currency} · created {formatDate(p.created_at.slice(0, 10))}
                  </span>
                </div>
                <button
                  type="button"
                  className="button ghost danger"
                  disabled={remove.isPending}
                  onClick={() => {
                    if (window.confirm(`Delete "${p.name}" and all its transactions?`)) remove.mutate(p.id);
                  }}
                >
                  Delete
                </button>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}
