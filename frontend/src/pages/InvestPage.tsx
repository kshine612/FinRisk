import { Link, useSearchParams } from "react-router-dom";

import { PlanInvestment } from "./PlanInvestment";
import { TestInvestment } from "./TestInvestment";

export function InvestPage() {
  const [params] = useSearchParams();
  const mode = params.get("mode");
  if (mode === "plan" || mode === "test") {
    return (
      <>
        <p>
          <Link to="/invest">← Choose a different option</Link>
        </p>
        {mode === "plan" ? <PlanInvestment /> : <TestInvestment />}
      </>
    );
  }
  return (
    <>
      <div className="page-head">
        <h1>Test or invest your money</h1>
      </div>
      <div className="choices">
        <Link className="choice card" to="/invest?mode=test">
          <h2>Test an idea</h2>
          <p>
            Pick the assets you are thinking about. We check whether each looks viable on its recent record and
            suggest how much of your money to put in.
          </p>
          <span className="button primary">Test my idea</span>
        </Link>
        <Link className="choice card" to="/invest?mode=plan">
          <h2>Plan my investment</h2>
          <p>
            Enter an amount. We design the split for you, such as how much in each stock and how much in gold, and show
            what it could grow to.
          </p>
          <span className="button primary">Plan my investment</span>
        </Link>
      </div>
      <p className="muted small">
        Educational tool on sample data. Nothing can guarantee a profit; the aim is the best balance of return and risk
        based on past behaviour.
      </p>
    </>
  );
}
