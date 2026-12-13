import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { request } from "./client";
import type {
  Asset,
  IndicatorsOut,
  NewTransaction,
  Objective,
  Optimization,
  Portfolio,
  PortfolioRisk,
  SimulationMethod,
  SimulationResult,
  Shock,
  StressResult,
  PortfolioSummary,
  PricePage,
  RiskMetrics,
  Transaction,
  Assessment,
  BacktestResult,
  Forecast,
  JobRun,
  Outlook,
  PatternsResult,
  PerformanceResult,
  Recommendation,
  RiskProfile,
} from "./types";

export const keys = {
  assets: ["assets"] as const,
  prices: (id: string) => ["prices", id] as const,
  indicators: (id: string, list: string) => ["indicators", id, list] as const,
  outlook: (id: string) => ["outlook", id] as const,
  assetRisk: (id: string, window: number, base: string) => ["asset-risk", id, window, base] as const,
  portfolios: ["portfolios"] as const,
  portfolio: (id: string) => ["portfolio", id] as const,
  transactions: (id: string) => ["portfolio", id, "transactions"] as const,
  positions: (id: string) => ["portfolio", id, "positions"] as const,
  risk: (id: string, window: number) => ["portfolio", id, "risk", window] as const,
  optimization: (id: string, objective: string, maxWeight: number, window: number) =>
    ["portfolio", id, "optimization", objective, maxWeight, window] as const,
};

export const useAssets = () =>
  useQuery({ queryKey: keys.assets, queryFn: () => request<Asset[]>("/assets") });

export const usePrices = (assetId: string) =>
  useQuery({
    queryKey: keys.prices(assetId),
    queryFn: () =>
      request<PricePage>(`/assets/${assetId}/prices`, { query: { limit: 1000, adjusted: true } }),
  });

export const useIndicators = (assetId: string, indicators: string) =>
  useQuery({
    queryKey: keys.indicators(assetId, indicators),
    queryFn: () =>
      request<IndicatorsOut>(`/analysis/${assetId}/indicators`, {
        query: { indicators, limit: 500 },
      }),
  });

export const useOutlook = (assetId: string) =>
  useQuery({
    queryKey: keys.outlook(assetId),
    queryFn: () => request<Outlook>(`/analysis/${assetId}/outlook`),
  });

export const useAssetRisk = (assetId: string, window: number, baseCurrency: string) =>
  useQuery({
    queryKey: keys.assetRisk(assetId, window, baseCurrency),
    queryFn: () =>
      request<RiskMetrics>(`/risk/assets/${assetId}`, {
        query: { window, base_currency: baseCurrency || undefined },
      }),
    retry: false,
  });

export const usePortfolios = () =>
  useQuery({ queryKey: keys.portfolios, queryFn: () => request<Portfolio[]>("/portfolios") });

export const usePortfolio = (id: string) =>
  useQuery({ queryKey: keys.portfolio(id), queryFn: () => request<Portfolio>(`/portfolios/${id}`) });

export const useCreatePortfolio = () => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (data: { name: string; base_currency: string }) =>
      request<Portfolio>("/portfolios", { method: "POST", json: data }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.portfolios }),
  });
};

export const useDeletePortfolio = () => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => request<void>(`/portfolios/${id}`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.portfolios }),
  });
};

export const useTransactions = (id: string) =>
  useQuery({
    queryKey: keys.transactions(id),
    queryFn: () => request<Transaction[]>(`/portfolios/${id}/transactions`),
  });

export const useAddTransaction = (id: string) => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (data: NewTransaction) =>
      request<Transaction>(`/portfolios/${id}/transactions`, { method: "POST", json: data }),
    // Everything derived from the ledger is stale after a trade.
    onSuccess: () => client.invalidateQueries({ queryKey: keys.portfolio(id) }),
  });
};

export const usePositions = (id: string) =>
  useQuery({
    queryKey: keys.positions(id),
    queryFn: () => request<PortfolioSummary>(`/portfolios/${id}/positions`),
    retry: false,
  });

export const usePortfolioRisk = (id: string, window: number, enabled: boolean) =>
  useQuery({
    queryKey: keys.risk(id, window),
    queryFn: () => request<PortfolioRisk>(`/portfolios/${id}/risk`, { query: { window } }),
    enabled,
    retry: false,
  });

export const useOptimization = (
  id: string,
  objective: Objective,
  maxWeight: number,
  window: number,
  enabled: boolean,
) =>
  useQuery({
    queryKey: keys.optimization(id, objective, maxWeight, window),
    queryFn: () =>
      request<Optimization>(`/portfolios/${id}/optimization`, {
        query: { objective, max_weight: maxWeight, window },
      }),
    enabled,
    retry: false,
  });

export const useStress = (id: string, custom: Shock[], includeStandard: boolean) =>
  useQuery({
    queryKey: ["portfolio", id, "stress", custom, includeStandard] as const,
    // A POST because of the request body, but it only reads: nothing is stored.
    queryFn: () =>
      request<StressResult>(`/portfolios/${id}/stress`, {
        method: "POST",
        json: { scenarios: custom, include_standard: includeStandard },
      }),
    retry: false,
  });

export const useSimulation = (
  id: string,
  params: { horizon: number; paths: number; method: SimulationMethod; seed: number },
) =>
  useQuery({
    queryKey: ["portfolio", id, "simulation", params] as const,
    queryFn: () => request<SimulationResult>(`/portfolios/${id}/simulation`, { query: params }),
    retry: false,
  });

export const useBacktest = (
  id: string,
  params: { lookback: number; rebalance_every: number; cost_bps: number; max_weight: number },
) =>
  useQuery({
    queryKey: ["portfolio", id, "backtest", params] as const,
    queryFn: () => request<BacktestResult>(`/portfolios/${id}/backtest`, { query: params }),
    retry: false,
  });

export const usePerformance = (id: string) =>
  useQuery({
    queryKey: ["portfolio", id, "performance"] as const,
    queryFn: () => request<PerformanceResult>(`/portfolios/${id}/performance`),
    retry: false,
  });

export const usePatterns = (assetId: string, days: number) =>
  useQuery({
    queryKey: ["patterns", assetId, days] as const,
    queryFn: () => request<PatternsResult>(`/analysis/${assetId}/patterns`, { query: { days } }),
    retry: false,
  });

export const useForecast = (assetId: string, horizon: number, drift: string) =>
  useQuery({
    queryKey: ["forecast", assetId, horizon, drift] as const,
    queryFn: () => request<Forecast>(`/analysis/${assetId}/forecast`, { query: { horizon, drift } }),
    retry: false,
  });

export const useJobRuns = (name: string) =>
  useQuery({
    queryKey: ["jobs", name] as const,
    queryFn: () => request<JobRun[]>("/jobs", { query: { limit: 50, ...(name ? { name } : {}) } }),
    // Keep checking while something is still running.
    refetchInterval: (query) => (query.state.data?.some((r) => r.status === "running") ? 5000 : false),
  });

export interface RecommendationParams {
  amount: number;
  currency: string;
  horizon_years: number;
  risk: RiskProfile;
}

export const useRecommendation = (params: RecommendationParams | null) =>
  useQuery({
    queryKey: ["advisor", params] as const,
    queryFn: () => request<Recommendation>("/advisor/recommendation", { query: { ...params } }),
    enabled: params !== null,
    retry: false,
  });

export interface AssessmentParams {
  asset_ids: string[];
  capital: number;
  currency: string;
  horizon_years: number;
  risk: RiskProfile;
}

export const useAssessment = (params: AssessmentParams | null) =>
  useQuery({
    queryKey: ["advisor", "assessment", params] as const,
    queryFn: () =>
      request<Assessment>("/advisor/assessment", {
        query: { ...params },
      }),
    enabled: params !== null,
    retry: false,
  });
