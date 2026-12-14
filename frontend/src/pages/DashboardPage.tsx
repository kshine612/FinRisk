import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { useAssets, useOutlook, usePortfolios, usePositions } from "../api/hooks";
import type { Asset, Portfolio } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { FeatureGrid } from "../components/FeatureGrid";
import { SiteSections, useHashScroll } from "../components/SiteSections";
import { Card, Empty, ErrorNotice, Loading } from "../components/ui";
import { formatMoney, formatPercent } from "../format";

function PortfolioRow({ portfolio }: { portfolio: Portfolio }) {
  const { data, isLoading } = usePositions(portfolio.id);
  const pnl = data?.total_unrealized_pnl_base ?? 0;
  const cost = data?.total_cost_basis_base ?? 0;
  return (
    <tr>
      <td>
        <Link to={`/portfolios/${portfolio.id}`}>{portfolio.name}</Link>
      </td>
      <td>{isLoading ? "…" : data ? formatMoney(data.total_market_value_base, portfolio.base_currency) : "—"}</td>
      <td className={pnl < 0 ? "neg" : pnl > 0 ? "pos" : undefined}>
        {data ? `${formatMoney(pnl, portfolio.base_currency)}${cost > 0 ? ` (${formatPercent(pnl / cost, 1)})` : ""}` : "—"}
      </td>
    </tr>
  );
}

function MarketRow({ asset }: { asset: Asset }) {
  const { data } = useOutlook(asset.id);
  return (
    <tr>
      <td>
        <Link to={`/assets/${asset.id}`}>{asset.symbol}</Link>
        <div className="muted small">{asset.name}</div>
      </td>
      <td>{asset.asset_class}</td>
      <td>{data ? `${data.label} (${Math.round(data.score)})` : "…"}</td>
    </tr>
  );
}

export function DashboardPage() {
  useHashScroll();
  const { user } = useAuth();
  const navigate = useNavigate();
  const [amount, setAmount] = useState("100000");
  const portfolios = usePortfolios();
  const assets = useAssets();

  function submit(event: FormEvent) {
    event.preventDefault();
    if (Number(amount) > 0) navigate(`/invest?mode=plan&amount=${encodeURIComponent(amount)}`);
  }

  return (
    <>
      <section className="hero-block card">
        <h1>Dashboard</h1>
        <p className="lead">
          Welcome back{user ? `, ${user.email}` : ""}. Put an amount to work, test an idea, or pick up where you left
          off below.
        </p>
        <form className="hero" onSubmit={submit}>
          <label>
            Amount to invest
            <input type="number" required min={1} step="any" value={amount} onChange={(e) => setAmount(e.target.value)} />
          </label>
          <button type="submit" className="button primary">
            Plan my investment
          </button>
          <Link className="button" to="/invest?mode=test">
            Test an idea
          </Link>
        </form>
      </section>

      <h2 className="section-title">What you can do</h2>
      <FeatureGrid locked={false} />

      <Card
        title="Your portfolios"
        action={
          <Link className="button" to="/portfolios">
            Manage
          </Link>
        }
      >
        <ErrorNotice error={portfolios.error} />
        {portfolios.isLoading && <Loading />}
        {portfolios.data && portfolios.data.length === 0 && (
          <Empty>No portfolios yet. Create one under Portfolios to track what you hold.</Empty>
        )}
        {portfolios.data && portfolios.data.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Portfolio</th>
                  <th>Value</th>
                  <th>Unrealised gain / loss</th>
                </tr>
              </thead>
              <tbody>
                {portfolios.data.map((p) => (
                  <PortfolioRow key={p.id} portfolio={p} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card title="Market snapshot">
        <ErrorNotice error={assets.error} />
        {assets.isLoading && <Loading />}
        {assets.data && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Asset</th>
                  <th>Class</th>
                  <th>Outlook score</th>
                </tr>
              </thead>
              <tbody>
                {assets.data.map((a) => (
                  <MarketRow key={a.id} asset={a} />
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="muted small">Outlook scores summarise recent price behaviour; they are not predictions.</p>
      </Card>

      <SiteSections />
    </>
  );
}
