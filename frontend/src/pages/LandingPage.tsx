import { Link, Navigate } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { BrandMark } from "../components/BrandMark";
import { FeatureGrid } from "../components/FeatureGrid";
import { SiteSections, useHashScroll } from "../components/SiteSections";
import { Loading } from "../components/ui";

export function LandingPage() {
  const { status } = useAuth();
  useHashScroll();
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
          <nav aria-label="Main">
            <a href="#about">About</a>
            <a href="#contact">Contact</a>
          </nav>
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
        <FeatureGrid locked />

        <SiteSections />
      </main>
    </div>
  );
}
