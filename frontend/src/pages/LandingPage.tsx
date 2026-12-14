import { Link, Navigate } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { BrandMark } from "../components/BrandMark";
import { Loading } from "../components/ui";

interface Feature {
  title: string;
  text: string;
  to: string;
}

const FEATURES: Feature[] = [
  {
    title: "Test an idea",
    text: "Pick the assets you are considering and see whether each looks viable, with reasons and how much of your money to put in.",
    to: "/invest?mode=test",
  },
  {
    title: "Plan my investment",
    text: "Enter an amount and get a suggested split across stocks and gold, plus the range it could grow into over 1–10 years.",
    to: "/invest?mode=plan",
  },
  {
    title: "Market data",
    text: "Indian and US equities plus Indian and international gold, with daily prices and a technical indicator toolkit.",
    to: "/assets",
  },
  {
    title: "Outlook score",
    text: "A transparent 0–100 scorecard per asset built from momentum, trend, volatility, drawdown and RSI.",
    to: "/assets",
  },
  {
    title: "Forecast and patterns",
    text: "Price probability cones with a check of how often past cones held, plus candlestick and breakout pattern detection.",
    to: "/assets",
  },
  {
    title: "Risk metrics",
    text: "Volatility, Sharpe and Sortino, maximum drawdown, Value at Risk and expected shortfall for any asset or portfolio.",
    to: "/portfolios",
  },
  {
    title: "Portfolio tracking",
    text: "Record trades in rupees or dollars, with cost basis converted at each trade date's exchange rate, and see gains and time-weighted performance.",
    to: "/portfolios",
  },
  {
    title: "Optimization",
    text: "Minimum variance, risk parity and maximum Sharpe allocations to compare against what you hold.",
    to: "/portfolios",
  },
  {
    title: "Stress tests and simulation",
    text: "See how your portfolio would have fared in past crises, and a fan of thousands of simulated futures.",
    to: "/portfolios",
  },
  {
    title: "Backtesting",
    text: "Walk-forward comparison of allocation strategies with trading costs, so you see what would have worked.",
    to: "/portfolios",
  },
];

export function LandingPage() {
  const { status } = useAuth();
  if (status === "loading") return <Loading label="Loading" />;
  if (status === "authenticated") return <Navigate to="/dashboard" replace />;

  return (
    <div className="landing">
      <header className="topbar">
        <div className="topbar-inner">
          <span className="brand">
            <BrandMark />
            FinRisk
          </span>
          <span className="spacer" />
          <Link className="button" to="/login">
            Log in
          </Link>
          <Link className="button primary" to="/login?mode=signup">
            Sign up
          </Link>
        </div>
      </header>

      <main className="page">
        <section className="hero-block card">
          <h1>Understand the risk before you invest.</h1>
          <p className="lead">
            FinRisk is a financial intelligence platform for Indian and US stocks and for gold. It measures risk,
            scores each asset&apos;s outlook, designs diversified portfolios, stress-tests them and shows a range of
            possible futures, so decisions rest on evidence rather than hunches.
          </p>
          <div className="hero">
            <Link className="button primary" to="/login?mode=signup">
              Create a free account
            </Link>
            <Link className="button" to="/login">
              I already have an account
            </Link>
          </div>
          <p className="muted small">
            Educational tool running on sample data. Nothing here is financial advice or a promise of returns.
          </p>
        </section>

        <h2 className="section-title">What you get</h2>
        <p className="muted">Sign in to use any of these. Choosing one takes you to the login page first.</p>
        <div className="feature-grid">
          {FEATURES.map((f) => (
            <Link key={f.title} className="feature card" to={f.to}>
              <h3>
                {f.title} <svg className="lock" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
                  <rect x="3" y="7" width="10" height="7" rx="1.5" fill="currentColor" />
                  <path d="M5 7V5a3 3 0 0 1 6 0v2" fill="none" stroke="currentColor" strokeWidth="1.6" />
                </svg>
              </h3>
              <p>{f.text}</p>
              <span className="muted small">Sign in to open</span>
            </Link>
          ))}
        </div>
      </main>
    </div>
  );
}
