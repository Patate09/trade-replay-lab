// Reuse the local arithmetic on fictional inputs. This cannot authorize a paper decision.
import {pricePlan} from '../.agents/skills/trade-replay/scripts/replay.mjs'
import example from '../.agents/skills/trade-replay/assets/example.json' with {type: 'json'}

const {costs, limits, market} = example.profile
const levels = [101.50, 100.20, 103.45]  // entry, stop, limit target in USD
const plan = pricePlan(costs, levels, limits.quantity, market.tick, limits)
const fields = ['gross_target', 'target_friction', 'target_net', 'break_even_limit',
                'stop_net', 'gap_5_net', 'risk_budget', 'blocks']
console.log(JSON.stringify(Object.fromEntries(fields.map(key => [key, plan[key]])), null, 2))
