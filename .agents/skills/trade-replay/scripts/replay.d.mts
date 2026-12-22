export interface Costs {
  quote: string
  base: string
  per_base: number
  exit_per_base?: number | null
  spread_bps?: number
  commission_bps: number
  minimum_quote: number
  tax_bps: number
  tax_cap_base: number
  fx_bps: number
  slippage_bps: number
  tariff?: string
  maximum_quote?: number
  per_share_quote?: number
  maximum_bps?: number
  fixed_quote?: number
  sell_bps?: number | null
  buy_levy_bps?: number
  sell_levy_bps?: number
  brackets?: number[][]
}
export type Prices = [number, number, number]
export interface Provenance {
  prices: 'synthetic' | 'historical' | 'unknown'
  assumptions: 'synthetic' | 'declared' | 'unknown'
}
export type Timing = 'historical' | 'at_cut' | 'stale'
export type Adjustment = 'unknown' | 'raw' | 'split_adjusted' | 'total_return'
export type PublicBlock = 'funding_limit' | 'loss_limit' | 'liquidity' | 'stress_budget' |
  'stress_unpriced' | 'costs_exceed_target' | 'entry_volume' | 'negative_net' | 'halt' | 'other_veto'
export interface SourceDecision {
  blocks: PublicBlock[]
  paths: number
  seed: number
}
interface TapeData {
  basis_status: 'conditional'
  price_unit: string | null
  adjustment: Adjustment
  provenance: Provenance
  timing: Timing
  last_closed: string
  symbol: string
  date: string
  at: string
  until: string
  clock: string[]
  quote: string
  tick: number
  timezone: string
  current: number[]
  current_volume: (number | null)[]
  prior: [string,number[]][]
  prior_volume: (number | null)[][]
  levels: Prices | null
  costs: Costs
  block: number
  reward: number
  opening_bars: number
  synthetic: boolean
  skipped: number
  inferred?: boolean
}
export type Tape = TapeData & (
  {schema:'trade-bars/3'; source_decision?:never} |
  {schema:'trade-bars/4'; source_decision:SourceDecision | null}
)
export interface Limits {
  capital_base?: number | null
  quantity?: number  // allowed on an imported profile. The explicit scenario quantity applies.
  cash: number
  reserve: number
  max_investment: number
  risk: number
  daily_remaining: number
  committed_risk?: number
  max_fill_quantity?: number | null
}
export interface BudgetCheck {
  priced: boolean
  exit_debit: number | null
  cash_required: number | null
  stop_loss?: number
  gap_5_loss?: number
  gap_guard_loss?: number
  guard_exit?: 'gap' | 'stop' | 'time'
  guard_loss: number | null
  guard_price?: number
  cash_shortfall?: number
  exposure_overshoot?: number
  stop_overshoot?: number
  daily_stop_overshoot?: number
  gap_overshoot?: number
  daily_gap_overshoot?: number
  guard_overshoot?: number
  daily_guard_overshoot?: number
  budget_exit_per_base: number | null
  affordable_with_risk: number
  blocks: string[]
}
export interface BudgetStress extends BudgetCheck {
  entry_slip_bps: number
  exit_slip_bps: number
  exit_per_base: number
  entry_cost: number | null
  target_net?: number
  stop_net?: number
  gap_5_net?: number
  gap_5_tick_net?: number
}
export interface Sizing extends Partial<BudgetCheck> {
  quantity: number
  entry_cost: number
  target_net: number
  stop_net: number
  gross_target: number
  target_friction: number
  target_fees: Record<'commission'|'tax'|'slippage'|'spread'|'fx',number>
  break_even_limit: number
  break_even_market: number
  break_even_after_time?: number | null
  break_even_win_rate: number | null
  gap_break_even_win_rate: number | null
  gap_1_net: number
  gap_5_net: number
  gap_5_price: number
  gap_5_tick_price: number
  gap_5_tick_net: number
  gap_10_net: number
  target_fx_stress_net: number | null
  target_slip_stress_net: number | null
  target_combined_stress_net: number | null
  budget_stress?: Record<'entry_slip'|'round_trip_slip',BudgetStress> &
    Partial<Record<'fx'|'entry_slip_fx'|'round_trip_slip_fx',BudgetStress>>
  base_blocks?: string[]
  affordable_under_stress?: number
  affordable_at_stop?: number
  risk_budget?: number
  daily_available?: number
}
/** Account-currency net before display rounding. Tie tolerance = 1e-10 + 8 × Number.EPSILON × entry debit. */
export interface NetSigns {
  positive_net: number
  negative_net: number
  zero_net: number
}
export interface History extends NetSigns {
  n: number
  mean_net: number | null
  counts: {target:number,stop:number,time:number}
}
export interface Metrics extends History {
  mean_net: number
  positive_gross: number
  mean_gross: number
  p05: number
  p50: number
  p95: number
  gaps: number
}
export interface ExecutionSummary extends NetSigns {
  sessions: number
  assumed: number
  counts: History['counts']
  unconfirmed: number
  unpriced: number
  mean_net: number | null
}
export interface Execution extends ExecutionSummary {
  basis: 'paper_supported'
  entry_volume_state: 'missing' | 'zero' | 'insufficient' | 'sufficient'
  capacity: 'unknown' | 'insufficient' | 'sufficient'
  missed_target: number
  volume_only: ExecutionSummary & {basis: 'volume_only'}
}
export interface Scenario {
  schema: 'trade-scenario/6'
  scope: 'portable_only'
  mode: 'standalone' | 'variant' | 'unverified'
  full_verdict_available: false
  eligible: false
  notice: string
  source_blocks: PublicBlock[] | null
  local_blocks: string[]
  blocks: string[]
  budget_checked: boolean
  state: 'BLOCK' | 'REVIEW'
  basis_status: 'conditional'
  coverage: {
    calendar_status: 'unknown'
    from: string
    through: string
    price_unit: string | null
    adjustment: Adjustment
    sessions_used: number
    expected_sessions: number
    missing_sessions: number
    unexpected_sessions: number
  }
  provenance: Provenance
  timing: Timing
  last_closed: string
  price_model_only: true
  execution: Execution
  paper_only: true
  symbol: string
  date: string
  at: string
  until: string
  synthetic: boolean
  manual: boolean
  levels: Prices
  costs: Costs
  sizing: Sizing
  seed: number
  block: number
  sim: Metrics
  intact: Metrics
  intact_no_fill: Metrics | null
  history: History | null
}
export function validateTape(x: unknown): Tape
export function pricePlan(c: Costs, prices: Prices, quantity: number, tick: number, limits?: Limits): Sizing
export function replay(tape: Tape, settings?: {quantity?:number;reward?:number;costs?:Costs;limits?:Limits;levels?:Prices;seed?:number; paths?:number}): Scenario
export function fromChart(json: unknown, symbol: string, policy: {
  tick:number; costs:Costs; synthetic?:boolean; price_origin?:Provenance['prices'];
  assumption_origin?:Provenance['assumptions']; until?:string; early?:Record<string,string>
}, nowSeconds?: number): Tape

export function priceBands(tape:Tape, seed?:number): [number,number,number][]

export function withTariff(c:Costs, row:{id:string;quote:string;fee:Partial<Costs>},fxBps:number): Costs
export interface SpotSpec {
  quantity:number|string; entry:number|string; exit:number|string; tick:number|string
  buyBps:number|string; sellBps:number|string; slipBps?:number|string; extra?:number|string
  buyRole?:'maker'|'taker'; sellRole?:'maker'|'taker'
  buyFeeAsset?:'base'|'quote'; sellFeeAsset?:'base'|'quote'
  quantityStep?:number|string; minQuantity?:number|string; minNotional?:number|string
}
/** Decimal strings preserve sub-unit inventory and the first admissible exit tick. */
export function spotExact(spec:SpotSpec):Record<string,string>
/** Numeric projection for display. */
export function spotPlan(spec:SpotSpec):Record<string,number>
