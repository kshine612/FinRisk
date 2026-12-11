import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { usePortfolio } from "../api/hooks";
import { ErrorNotice, Loading } from "../components/ui";
import { OptimizePanel } from "./portfolio/OptimizePanel";
import { PositionsPanel } from "./portfolio/PositionsPanel";
import { RiskPanel } from "./portfolio/RiskPanel";
import { SimulationPanel } from "./portfolio/SimulationPanel";
import { PerformancePanel } from "./portfolio/PerformancePanel";
import { BacktestPanel } from "./portfolio/BacktestPanel";
import { StressPanel } from "./portfolio/StressPanel";
import { TransactionsPanel } from "./portfolio/TransactionsPanel";

const TABS = [
  { id: "positions", label: "Positions" },
  { id: "transactions", label: "Transactions" },
  { id: "performance", label: "Performance" },
  { id: "risk", label: "Risk" },
  { id: "optimize", label: "Optimize" },
  { id: "stress", label: "Stress test" },
  { id: "simulation", label: "Simulation" },
  { id: "backtest", label: "Backtest" },
] as const;
type TabId = (typeof TABS)[number]["id"];

export function PortfolioPage() {
  const { portfolioId = "" } = useParams();
  const portfolio = usePortfolio(portfolioId);
  const [tab, setTab] = useState<TabId>("positions");

  if (portfolio.isLoading) return <Loading />;
  if (portfolio.error || !portfolio.data) {
    return (
      <>
        <ErrorNotice error={portfolio.error} />
        <p>
          <Link to="/portfolios">Back to portfolios</Link>
        </p>
      </>
    );
  }
  const { name, base_currency: baseCurrency } = portfolio.data;

  return (
    <>
      <p className="crumbs">
        <Link to="/portfolios">Portfolios</Link> / {name}
      </p>
      <div className="page-head">
        <h1>
          {name} <span className="muted light">{baseCurrency}</span>
        </h1>
      </div>
      <div className="tabs" role="tablist" aria-label="Portfolio sections">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel">
        {tab === "positions" && <PositionsPanel portfolioId={portfolioId} />}
        {tab === "transactions" && <TransactionsPanel portfolioId={portfolioId} />}
        {tab === "risk" && <RiskPanel portfolioId={portfolioId} />}
        {tab === "optimize" && <OptimizePanel portfolioId={portfolioId} />}
        {tab === "stress" && <StressPanel portfolioId={portfolioId} />}
        {tab === "simulation" && <SimulationPanel portfolioId={portfolioId} />}
        {tab === "performance" && <PerformancePanel portfolioId={portfolioId} />}
        {tab === "backtest" && <BacktestPanel portfolioId={portfolioId} />}
      </div>
    </>
  );
}
