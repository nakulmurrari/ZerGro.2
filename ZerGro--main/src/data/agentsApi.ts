export interface AgentRunInput {
  workspace_context: string;
  sales_data: string;
  holiday: string;
  weather: string;
  price: string;
  product: string;
  printed_expiry: string;
  fridge_temp_c: number;
  storage_hours: number;
  batch_age_hours: number;
  inventory_data: string;
  product_days_left: number;
  demand: string;
  sale_price_per_unit: number;
  from_store: string;
  to_store: string;
  distance_km: number;
  destination_demand: string;
  transfer_qty: number;
  transport_cost: number;
  benefit_per_unit: number;
}

export interface AgentRunResult {
  agents: {
    forecast: string;
    freshness: string;
    inventory: string;
    markdown: string;
    transfer: string;
  };
  final_decision: string;
}

const API_BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000';

export async function runAgents(input: AgentRunInput): Promise<AgentRunResult> {
  const response = await fetch(`${API_BASE_URL}/api/agents/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  });

  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail ?? `AI agents request failed (${response.status}).`);
  }

  return (await response.json()) as AgentRunResult;
}

// Intelligence Engine integration

import { engineApi } from './backendApi';

export interface EngineRecord {
  [key: string]: unknown;
}

export interface EngineAction extends EngineRecord {
  action_id: string;
  action_type: string;
  product_name: string;
  sku_id: string;
  store_id?: string;
  source_store?: string;
  destination_store?: string;
  quantity?: number;
  discount?: number;
  arrival_date?: string;
  expected_profit_change: number;
  expected_waste_reduction: number;
  expected_stockout_reduction: number;
  approval_status: string;
  execution_status: string;
  requires_inspection: boolean;
  reason: string;
}

export interface EnginePlan {
  date: string;
  evaluation_days: number;
  optimization_method: string;
  evaluated_scenarios: number;
  selected_action_count: number;
  selected_actions: EngineAction[];
  inspection_alert_count: number;
  inspection_quantity: number;
  total_expected_impact: EngineRecord;
  baseline_metrics: EngineRecord;
  optimized_metrics: EngineRecord;
  requires_approval: boolean;
}

export interface EngineAnalysis {
  forecasts: EngineRecord[];
  freshness: EngineRecord[];
  risks: EngineRecord[];
  replenishment: EngineRecord[];
  markdown: EngineRecord[];
  transfers: EngineRecord[];
  plan: EnginePlan;
  cached: boolean;
}

function readRecords(
  response: unknown,
  key: string
): EngineRecord[] {
  const data = response as Record<string, unknown>;

  if (!Array.isArray(data?.[key])) {
    throw new Error(`Invalid engine response: ${key}`);
  }

  return data[key] as EngineRecord[];
}

export async function runEngineAnalysis(): Promise<EngineAnalysis> {
  const [
    forecastResponse,
    freshnessResponse,
    riskResponse,
    replenishmentResponse,
    markdownResponse,
    transferResponse,
  ] = await Promise.all([
    engineApi.forecasts(),
    engineApi.freshness(),
    engineApi.risks(),
    engineApi.replenishment(),
    engineApi.markdown(),
    engineApi.transfers(),
  ]);

  const forecasts = readRecords(forecastResponse, 'forecasts');
  const freshness = readRecords(freshnessResponse, 'freshness');
  const risks = readRecords(riskResponse, 'risks');
  const replenishment = readRecords(
    replenishmentResponse,
    'recommendations'
  );
  const markdown = readRecords(markdownResponse, 'recommendations');
  const transfers = readRecords(transferResponse, 'recommendations');

  // Generate or retrieve registered optimization plan
  const optimized = (await engineApi.optimize()) as {
    status: string;
    cached: boolean;
    plan: EnginePlan;
  };

  if (
    optimized.status !== 'success' ||
    !Array.isArray(optimized.plan?.selected_actions)
  ) {
    throw new Error('Boss Agent returned an invalid plan.');
  }

  return {
    forecasts,
    freshness,
    risks,
    replenishment,
    markdown,
    transfers,
    plan: optimized.plan,
    cached: optimized.cached,
  };
}
