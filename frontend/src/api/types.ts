// Mirrors the backend schemas. Decimals (prices, quantities, cost) arrive as strings.

export interface User {
  id: string;
  email: string;
  is_active: boolean;
  is_admin: boolean;
  created_at: string;
}

export interface Asset {
  id: string;
  symbol: string;
  name: string;
  asset_class: string;
  instrument_type: string;
  exchange: string;
  country: string;
  currency: string;
  price_unit: string;
  timezone: string;
  is_active: boolean;
}

export interface PriceBar {
  trade_date: string;
  open: string;
  high: string;
  low: string;
  close: string;
  adjusted_close: string | null;
  volume: string | null;
}

export interface PricePage {
  items: PriceBar[];
  next_cursor: string | null;
}

export interface IndicatorRow {
  as_of: string;
  values: Record<string, number | null>;
}

export interface IndicatorsOut {
  asset_id: string;
  symbol: string;
  currency: string;
  indicators: string[];
  synthetic_data: boolean;
  rows: IndicatorRow[];
}

export interface MaxDrawdown {
  depth: number;
  peak_date: string | null;
  trough_date: string | null;
}

export interface RiskMetrics {
  asset_id: string;
  symbol: string;
  currency: string;
  window: number;
  observations: number;
  start_date: string;
  end_date: string;
  synthetic_data: boolean;
  confidence: number;
  risk_free_rate: number;
  annualized_return: number;
  annualized_volatility: number;
  sharpe_ratio: number | null;
  sortino_ratio: number | null;
  max_drawdown: MaxDrawdown;
  value_at_risk_1d: number;
  expected_shortfall_1d: number;
  notes: string[];
}

export interface Portfolio {
  id: string;
  name: string;
  base_currency: string;
  created_at: string;
}

export type Side = "BUY" | "SELL";

export interface Transaction {
  id: string;
  asset_id: string;
  side: Side;
  trade_date: string;
  quantity: string;
  price: string;
  fees: string;
}

export interface NewTransaction {
  asset_id: string;
  side: Side;
  trade_date: string;
  quantity: string;
  price: string;
  fees: string;
}

export interface Position {
  asset_id: string;
  symbol: string;
  currency: string;
  quantity: string;
  average_cost: string;
  cost_basis: string;
  realized_pnl: string;
  last_price: number | null;
  last_price_date: string | null;
  market_value: number | null;
  unrealized_pnl: number | null;
  market_value_base: number | null;
  cost_basis_base: number;
  unrealized_pnl_base: number | null;
  realized_pnl_base: number;
  weight: number | null;
  synthetic_data: boolean;
}

export interface PortfolioSummary {
  portfolio_id: string;
  base_currency: string;
  total_market_value_base: number;
  total_cost_basis_base: number;
  total_unrealized_pnl_base: number;
  total_realized_pnl_base: number;
  positions: Position[];
  notes: string[];
}

export interface RiskContribution {
  asset_id: string;
  symbol: string;
  weight: number;
  risk_share: number;
}

export interface PortfolioRisk extends Omit<RiskMetrics, "asset_id" | "symbol"> {
  portfolio_id: string;
  contributions: RiskContribution[];
  correlations: Record<string, Record<string, number | null>>;
}

export type Objective = "min_variance" | "max_sharpe" | "risk_parity";

export interface Allocation {
  asset_id: string;
  symbol: string;
  current_weight: number;
  target_weight: number;
}

export interface PortfolioStats {
  annualized_return: number;
  annualized_volatility: number;
  sharpe_ratio: number | null;
}

export interface Optimization {
  portfolio_id: string;
  objective: Objective;
  currency: string;
  window: number;
  observations: number;
  max_weight: number;
  risk_free_rate: number;
  converged: boolean;
  synthetic_data: boolean;
  allocations: Allocation[];
  current: PortfolioStats;
  target: PortfolioStats;
  notes: string[];
}

export interface Shock {
  name: string;
  equity: number;
  gold: number;
  fx: number;
}

export interface PositionImpact {
  asset_id: string;
  symbol: string;
  change_base: number;
  change_pct: number;
}

export interface Scenario {
  name: string;
  description: string;
  custom: boolean;
  equity: number;
  gold: number;
  fx: number;
  change_base: number;
  change_pct: number;
  value_after_base: number;
  positions: PositionImpact[];
}

export interface HistoricalWindow {
  horizon_days: number;
  worst_return: number;
  change_base: number;
  start_date: string;
  end_date: string;
}

export interface StressResult {
  portfolio_id: string;
  currency: string;
  total_value_base: number;
  window: number;
  observations: number;
  synthetic_data: boolean;
  scenarios: Scenario[];
  historical: HistoricalWindow[];
  notes: string[];
}

export type SimulationMethod = "bootstrap" | "normal";

export interface BandPoint {
  day: number;
  p5: number;
  p25: number;
  p50: number;
  p75: number;
  p95: number;
}

export interface SimulationResult {
  portfolio_id: string;
  currency: string;
  start_value_base: number;
  horizon: number;
  paths: number;
  method: SimulationMethod;
  seed: number;
  window: number;
  observations: number;
  synthetic_data: boolean;
  expected_return: number;
  probability_of_loss: number;
  expected_shortfall_5pct: number;
  terminal_value_base: Record<string, number>;
  max_drawdown_median: number;
  max_drawdown_p95: number;
  bands: BandPoint[];
  notes: string[];
}

export interface OutlookFactor {
  name: string;
  weight: number;
  score: number;
  value: number;
  explanation: string;
}

export interface Outlook {
  asset_id: string;
  symbol: string;
  as_of: string;
  score: number;
  label: string;
  factors: OutlookFactor[];
  synthetic_data: boolean;
  notes: string[];
}

export interface CurvePoint {
  date: string;
  value: number;
}

export interface BacktestStrategy {
  strategy: string;
  total_return: number;
  annualized_return: number;
  annualized_volatility: number;
  sharpe_ratio: number | null;
  max_drawdown: number;
  average_turnover: number;
  rebalances: number;
  fallbacks: number;
  final_weights: Record<string, number>;
  curve: CurvePoint[];
}

export interface BacktestResult {
  portfolio_id: string;
  currency: string;
  window: number;
  lookback: number;
  rebalance_every: number;
  cost_bps: number;
  max_weight: number;
  start_date: string;
  end_date: string;
  synthetic_data: boolean;
  strategies: BacktestStrategy[];
  notes: string[];
}

export interface PerformancePoint {
  date: string;
  value_base: number;
  net_invested_base: number;
  twr_index: number;
}

export interface PerformanceResult {
  portfolio_id: string;
  currency: string;
  start_date: string;
  end_date: string;
  current_value_base: number;
  net_invested_base: number;
  gain_base: number;
  twr_total: number;
  twr_annualized: number | null;
  annualized_volatility: number | null;
  max_drawdown: number;
  synthetic_data: boolean;
  curve: PerformancePoint[];
  notes: string[];
}

export interface PatternHit {
  date: string;
  pattern: string;
  label: string;
  kind: string;
  direction: "bullish" | "bearish" | "neutral";
  description: string;
  close: number;
}

export interface PatternsResult {
  asset_id: string;
  symbol: string;
  as_of: string;
  days: number;
  counts: Record<string, number>;
  patterns: PatternHit[];
  synthetic_data: boolean;
  notes: string[];
}

export interface Calibration {
  forecasts: number;
  coverage_90: number;
  coverage_50: number;
  median_abs_error: number;
}

export interface Forecast {
  asset_id: string;
  symbol: string;
  currency: string;
  as_of: string;
  last_price: number;
  horizon: number;
  drift: string;
  daily_volatility: number;
  annualized_volatility: number;
  historical_annualized_volatility: number;
  cone: BandPoint[];
  calibration: Calibration | null;
  synthetic_data: boolean;
  notes: string[];
}

export interface JobRun {
  id: string;
  name: string;
  status: "running" | "succeeded" | "failed";
  attempt: number;
  started_at: string;
  finished_at: string | null;
  result: Record<string, unknown> | null;
  error: string | null;
}

export type RiskProfile = "conservative" | "balanced" | "aggressive";

export interface RecommendationBand {
  day: number;
  p5: number;
  p25: number;
  p50: number;
  p75: number;
  p95: number;
}

export interface RecommendationProjection {
  horizon_days: number;
  paths: number;
  expected_return: number;
  probability_of_loss: number;
  expected_shortfall_5pct: number;
  terminal_value: Record<string, number>;
  max_drawdown_median: number;
  bands: RecommendationBand[];
}

export interface RecommendationAllocation {
  asset_id: string;
  symbol: string;
  name: string;
  asset_class: string;
  weight: number;
  amount: number;
  price: number;
  units: number;
  outlook_score: number;
  outlook_label: string;
}

export interface RecommendationProfile {
  risk: RiskProfile;
  title: string;
  description: string;
  objective: string;
  converged: boolean;
  historical_return: number;
  historical_volatility: number;
  historical_sharpe: number | null;
  allocations: RecommendationAllocation[];
  projection: RecommendationProjection;
}

export interface RecommendationRank {
  rank: number;
  asset_id: string;
  symbol: string;
  name: string;
  asset_class: string;
  rank_score: number;
  outlook_score: number;
  outlook_label: string;
  annual_return: number;
  annual_volatility: number;
  sharpe: number | null;
}

export interface Recommendation {
  amount: number;
  currency: string;
  horizon_years: number;
  risk: RiskProfile;
  window: number;
  observations: number;
  synthetic_data: boolean;
  recommended: RecommendationProfile;
  profiles: RecommendationProfile[];
  ranking: RecommendationRank[];
  notes: string[];
}

export interface AssetVerdict {
  asset_id: string;
  symbol: string;
  name: string;
  asset_class: string;
  verdict: "viable" | "mixed" | "avoid";
  reasons: string[];
  outlook_score: number;
  outlook_label: string;
  annual_return: number;
  annual_volatility: number;
  sharpe: number | null;
  weight: number;
  amount: number;
  price: number;
  units: number;
}

export interface Assessment {
  capital: number;
  currency: string;
  horizon_years: number;
  risk: RiskProfile;
  max_loss_accepted: number;
  verdict: "viable" | "mixed" | "avoid";
  headline: string;
  invest_amount: number;
  keep_amount: number;
  invested_share: number;
  worst_case_loss_total: number;
  synthetic_data: boolean;
  observations: number;
  assets: AssetVerdict[];
  projection: RecommendationProjection | null;
  notes: string[];
}
