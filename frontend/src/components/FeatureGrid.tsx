import { Link } from "react-router-dom";

interface Feature {
  title: string;
  text: string;
  to: string;
}

export const FEATURES: Feature[] = [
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

/** The same feature cards on the landing page (locked) and the dashboard (open). */
export function FeatureGrid({ locked }: { locked: boolean }) {
  return (
    <div className="feature-grid">
      {FEATURES.map((f) => (
        <Link key={f.title} className="feature card" to={f.to}>
          <h3>
            {f.title}
            {locked && (
              <svg className="lock" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
                <rect x="3" y="7" width="10" height="7" rx="1.5" fill="currentColor" />
                <path d="M5 7V5a3 3 0 0 1 6 0v2" fill="none" stroke="currentColor" strokeWidth="1.6" />
              </svg>
            )}
          </h3>
          <p>{f.text}</p>
          <span className="muted small">{locked ? "Sign in to open" : "Open"}</span>
        </Link>
      ))}
    </div>
  );
}
