export interface Costs {
  quote: string
  base: string
  per_base: number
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
export interface Tape {
  schema: 'trade-bars/1'
  symbol: string
  date: string
  at: string
  until: string
  clock: string[]
  quote: string
  tick: number
  timezone: string
  current: number[]
  prior: [string,number[]][]
  levels: Prices | null
  costs: Costs
  block: number
  reward: number
  opening_bars: number
  synthetic: boolean
  skipped: number
  inferred?: boolean
}
export interface Sizing {
  quantity: number
  entry_cost: number
  target_net: number
  stop_net: number
  gross_target: number
  target_friction: number
  target_fees: Record<'commission'|'tax'|'slippage'|'fx',number>
  break_even_limit: number
  gap_5_net: number
}
export interface History {
  n: number
  positive_net: number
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
export interface Scenario {
  schema: 'trade-scenario/1'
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
  history: History | null
}
export function validateTape(x: unknown): Tape
export function pricePlan(c: Costs, prices: Prices, quantity: number, tick: number): Sizing
export function replay(tape: Tape, settings?: {quantity?:number;reward?:number;costs?:Costs;levels?:Prices;seed?:number; paths?:number}): Scenario
export function fromChart(json: unknown, symbol: string, policy: {tick:number;costs:Costs}, nowSeconds?: number): Tape

export function priceBands(tape:Tape, seed?:number): [number,number,number][]

export function withTariff(c:Costs, row:{id:string;quote:string;fee:Partial<Costs>},fxBps:number): Costs
export function spotPlan(spec:{quantity:number|string; entry:number|string;exit:number|string;tick:number|string;
    buyBps:number|string; sellBps:number|string;slipBps?:number|string; extra?:number|string}):Record<string,number>
