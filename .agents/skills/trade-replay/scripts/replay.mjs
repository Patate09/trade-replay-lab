// Trade Replay Lab. Browser/Node module. Local calculation only, no storage or network.
import feeBook from '../assets/fee-book.json' with {type:'json'}

const fail = message => { throw new Error(message) }
function keysOnly(obj, required, optional=[]) {
  if (!obj || typeof obj!=='object' || Array.isArray(obj)) fail("Objet de paramètres attendu.")
  for (const key of required) if (!Object.hasOwn(obj,key)) fail("Champ manquant : "+key)
  for (const key of Object.keys(obj))
    if (!required.includes(key) && !optional.includes(key)) fail("Champ inconnu : "+key)
}
const feeFields=['commission_bps','minimum_quote','maximum_quote','per_share_quote','maximum_bps','fixed_quote']
const feeKey=c=>JSON.stringify([...feeFields.map(k=>c[k]??0),c.sell_bps??c.commission_bps,c.brackets??[]])
const namedTerms=new Map(feeBook.equity.map(row=>[row.id,[row.quote,feeKey(row.fee)]]))
const mandatory=['base','quote','per_base','commission_bps','minimum_quote','tax_bps','tax_cap_base','fx_bps','slippage_bps']
const optional=['exit_per_base','spread_bps','tariff','maximum_quote','per_share_quote','maximum_bps',
  'fixed_quote','sell_bps','buy_levy_bps','sell_levy_bps','brackets']
const num = (x, min = 0, max = 1e11, field = 'Nombre') => {
  if (!Number.isFinite(x) || x < min || x > max) fail(field+" hors limites.")
  return x
}
const int = (x, a, b, field='Entier') => Number.isSafeInteger(x) ? num(x,a,b,field) : fail(field+" doit être un entier.")
function date(s) {
  if (typeof s !== "string" || !/^\d{4}-\d\d-\d\d$/.test(s) ||
      !Number.isFinite(Date.parse(s)) || new Date(s).toISOString().slice(0, 10) !== s) fail("Date invalide.")
  return s
}
function minute(s) {
  if (typeof s !== "string" || !/^([01]\d|2[0-3]):[0-5]\d$/.test(s)) fail("Heure locale invalide.")
  return Number(s.slice(0, 2)) * 60 + Number(s.slice(3))
}
const NET_EPSILON = 1e-10
const money = x => {
  const rounded = Math.round(x * 1e6) / 1e6
  return rounded === 0 ? 0 : rounded
}
const emptySigns = () => ({positive_net:0,negative_net:0,zero_net:0})
const signTolerance = debit => NET_EPSILON + 8 * Number.EPSILON * Math.abs(debit)
function countSign(stats, value, tolerance) {
  if (value > tolerance) stats.positive_net++
  else if (value < -tolerance) stats.negative_net++
  else stats.zero_net++
}
const grid = x => Math.round(x * 1e8) / 1e8
const nearest = (x, tick) => grid(Math.floor(x / tick + .50000001) * tick)
function checkFees(c, quote) {
  keysOnly(c,mandatory,optional)
  if (typeof c.base!=='string' || !/^[A-Z]{3}$/.test(c.base) || c.quote !== quote ||
      typeof quote!=='string' || !/^[A-Z]{3}$/.test(quote) ||
      [quote,c.base].some(unit=>['GBX','ZAC','ILA'].includes(unit)))
    fail("Devise du barème invalide.")
  num(c.per_base, 1e-9, 1e9, 'per_base')
  if ("exit_per_base" in c && c.exit_per_base!==null) num(c.exit_per_base, 1e-9, 1e9, 'exit_per_base')
  for (const k of ["minimum_quote","tax_cap_base","maximum_quote","per_share_quote","fixed_quote"])
    if (k in c) num(c[k],0,1e9,k)
  for (const k of ["tax_bps","commission_bps","fx_bps","slippage_bps","spread_bps",
                  "maximum_bps","sell_bps","buy_levy_bps","sell_levy_bps"])
    if (k in c && (k!=="sell_bps" || c[k]!==null)) num(c[k],0,1000,k)
  if (c.maximum_quote && c.maximum_quote < c.minimum_quote) fail("Plafond sous le minimum.")
  if ("tariff" in c && (typeof c.tariff!=="string"|| !/^[A-Z0-9][A-Z0-9_:.&-]{0,47}$/.test(c.tariff)||c.tariff.includes("..")))
    fail("Référence tarifaire invalide.")
  if ("brackets" in c) {
    if (!Array.isArray(c.brackets) || c.brackets.length>100) fail("Grille de courtage invalide.")
    if (c.brackets.length && [c.minimum_quote,c.commission_bps,c.maximum_quote,c.maximum_bps,c.per_share_quote,c.sell_bps].some(Boolean))
      fail("Double barème de courtage.")
    let previous=0,fee=0
    for (const row of c.brackets) {
      if (!Array.isArray(row)||row.length!==3) fail("Tranche de courtage invalide.")
      const through=num(row[0],1e-8,1e12),flat=num(row[1],0,1e10),rate=num(row[2],0,1000)
      if (through<=previous || Math.max(flat,previous*rate/10000)+1e-9<fee) fail("Tranches incohérentes.")
      previous=through
      fee=Math.max(flat,through*rate/10000)
    }
  }
  if (quote === c.base && (c.per_base !== 1 || (c.exit_per_base ?? 1) !== 1 || c.fx_bps !== 0))
    fail("Conversion incohérente.")
  if (c.tariff && c.tariff!=='CUSTOM') {
    const ref=namedTerms.get(c.tariff)
    if (!ref || ref[0]!==quote || ref[1]!==feeKey(c))
      fail("Courtage incompatible avec "+c.tariff+". Recharger le barème ou utiliser CUSTOM.")
  }
}
function checkBars(buf, n) {
  if (!Array.isArray(buf) || buf.length !== n * 4) fail("Bougies manquantes.")
  for (let i = 0; i < buf.length; i += 4) {
    const o = num(buf[i], 1e-12, 1e10), h = num(buf[i+1], 1e-12, 1e10)
    const l = num(buf[i+2], 1e-12, 1e10), c = num(buf[i+3], 1e-12, 1e10)
    if (l > Math.min(o,c) || h < Math.max(o,c)) fail("Bougie incohérente.")
  }
}
function checkLevels(v, close, tick) {
  if (!Array.isArray(v) || v.length !== 3 || !(v[1] < v[0] && v[0] < v[2]) ||
      Math.abs(v[0] - close) > .500001 * tick) fail("Entrée, objectif ou stop incohérent.")
  for (const x of v) if (Math.abs(nearest(num(x, 1e-8, 1e10), tick) - x) > tick * 1e-6)
    fail("Niveau hors pas de cotation.")
}

const publicBlocks=new Set(['funding_limit','loss_limit','liquidity','stress_budget','stress_unpriced',
  'costs_exceed_target','entry_volume','negative_net','halt','other_veto'])
const tapeFields=['schema','basis_status','price_unit','adjustment','synthetic','provenance','last_closed',
  'timing','symbol','date','at','until','clock','quote','tick','timezone','current','current_volume',
  'prior','prior_volume','levels','costs','block','opening_bars','reward','skipped']

export function validateTape(x) {
  if (!x || !['trade-bars/3','trade-bars/4'].includes(x.schema))
    fail("Version du rejeu incompatible. Régénérer le fichier.")
  const current=x.schema==='trade-bars/4'
  keysOnly(x,current?[...tapeFields,'source_decision']:tapeFields,['inferred'])
  keysOnly(x.provenance,['prices','assumptions'])
  if ('inferred' in x && typeof x.inferred!=='boolean') fail("Origine des horaires inconnue.")
  if (current && x.source_decision!==null) {
    const source=x.source_decision
    keysOnly(source,['blocks','seed','paths'])
    if (!Array.isArray(source.blocks) || source.blocks.length>publicBlocks.size ||
        new Set(source.blocks).size!==source.blocks.length || source.blocks.some(key=>!publicBlocks.has(key)))
      fail("Motifs de la décision source invalides.")
    int(source.seed,0,4294967295,'seed')
    int(source.paths,100,200000,'paths')
  }
  if (x.basis_status!=='conditional' || (x.price_unit!==null && x.price_unit!==x.quote) ||
      !['unknown','raw','split_adjusted','total_return'].includes(x.adjustment))
    fail("Unité, statut ou ajustement du rejeu incompatible.")
  if (typeof x.synthetic !== "boolean" ||
      typeof x.symbol !== "string" || !/^[A-Z0-9][A-Z0-9_:.&-]{0,47}$/.test(x.symbol) ||
      x.symbol.includes("..") || typeof x.quote !== "string" || !/^[A-Z]{3}$/.test(x.quote) ||
      typeof x.timezone !== "string" || !/^[A-Za-z0-9_+/-]{1,90}$/.test(x.timezone)) fail("Série incompatible.")
  date(x.date)
  if (!['synthetic','historical','unknown'].includes(x.provenance?.prices) ||
      !['synthetic','declared','unknown'].includes(x.provenance?.assumptions) ||
      x.synthetic!==(x.provenance.prices==='synthetic'||x.provenance.assumptions==='synthetic'))
    fail("Origine du rejeu incohérente.")
  int(x.skipped, 0, 1000000)
  checkFees(x.costs, x.quote)
  if (!Array.isArray(x.clock) || x.clock.length < 6 || x.clock.length > 240) fail("Séance invalide.")
  let previous = -1
  for (const t of x.clock) {
    const value = minute(t)
    if (value - previous < 5) fail("Heures de séance incohérentes.")
    previous = value
  }
  const k = x.clock.indexOf(x.at), end = x.clock.indexOf(x.until)
  if (k < 0 || end <= k || minute(x.clock[k + 1]) - minute(x.at) !== 5) fail("Heure de simulation incohérente.")
  if (!['historical','at_cut','stale'].includes(x.timing) || x.clock.indexOf(x.last_closed)<k ||
      (x.last_closed!==x.at && x.timing!=='stale')) fail("Fraîcheur du signal incohérente.")
  function checkVolumes(volumes, length) {
    if (!Array.isArray(volumes) || volumes.length!==length) fail("Volumes incohérents.")
    for (const v of volumes) if (v!==null) num(v,0,1e19)
  }
  checkVolumes(x.current_volume,k+1)
  checkBars(x.current, k + 1)
  if (!Array.isArray(x.prior) || x.prior.length < 15 || x.prior.length > 500) fail("Historique insuffisant ou trop long.")
  if (!Array.isArray(x.prior_volume) || x.prior_volume.length!==x.prior.length) fail("Historique des volumes incohérent.")
  for (const volumes of x.prior_volume) checkVolumes(volumes,x.clock.length)
  let prev = ""
  for (const pair of x.prior) {
    if (!Array.isArray(pair) || pair.length !== 2 || date(pair[0]) >= x.date || pair[0] <= prev)
      fail("Historique dupliqué, non trié ou postérieur à la date.")
    checkBars(pair[1], x.clock.length)
    prev = pair[0]
  }
  num(x.tick, 1e-8, 1e5)
  int(x.block, 1, 150)
  int(x.opening_bars, 1, x.clock.length - 2)
  num(x.reward, .01, 100)
  if (x.levels !== null) checkLevels(x.levels, x.current.at(-1), x.tick)
  return x
}

function breakout(buf, n, max) {
  if (max <= n) return null
  let hi = 0, lo = Infinity
  for (let i = 0; i < n * 4; i += 4) {
    hi = Math.max(hi, buf[i + 1])
    lo = Math.min(lo, buf[i + 2])
  }
  for (let i = n; i < max; i++) if (buf[i * 4 + 3] > hi) return {i, hi, lo}
  return null
}

function levels(signal, price, tick, r) {
  const entry = nearest(price, tick), stop = grid(Math.floor((signal.hi + signal.lo) / (2 * tick) + 1e-8) * tick)
  if (stop <= 0 || entry <= stop) return null
  const target = grid(Math.ceil((entry + (entry - stop) * r) / tick - 1e-8) * tick)
  return target > entry ? [entry, stop, target] : null
}

function brokerage(c, nominal, qty, side) {
  const extra=c.fixed_quote || 0
  if (c.brackets?.length) {
    for(const [through,flat,pct] of c.brackets) {
      if(nominal<=through+1e-9) return Math.max(flat,nominal*pct*.0001)+extra
    }
    fail("Montant au-delà du dernier palier documenté.")
  }
  const rate=side===1 ? c.commission_bps : c.sell_bps ?? c.commission_bps
  let fee=Math.max(c.minimum_quote,nominal*rate*.0001+qty*(c.per_share_quote||0))
  if (c.maximum_quote) fee=Math.min(fee,c.maximum_quote)
  if (c.maximum_bps) fee=Math.min(fee, nominal*c.maximum_bps*.0001)
  return fee+extra
}

const saleRate = c => c.exit_per_base ?? c.per_base
const grossProfit = (c,e,x,q) => saleRate(c) === c.per_base
  ? (x-e)*q/c.per_base : q*x/saleRate(c) - q*e/c.per_base
const executionDrag = c => (c.slippage_bps + (c.spread_bps ?? 0)/2)/10000

function components(c, price, q, side, limit = false) {
  const conversion = side === 1 ? c.per_base : saleRate(c)
  const raw = q * price / conversion
  const slippage = limit ? 0 : raw * c.slippage_bps * .0001
  const spread = limit ? 0 : raw * (c.spread_bps ?? 0) / 20000
  const notional = raw + side * (slippage+spread)
  const commission = brokerage(c, notional*conversion, q, side)/conversion
  const levies = (side===1 ? c.buy_levy_bps : c.sell_levy_bps) || 0
  const tax = Math.min(c.tax_cap_base || Infinity, notional*c.tax_bps*.0001) + notional*levies*.0001
  const fx = notional*c.fx_bps*.0001
  return {commission,tax,slippage,spread,fx,total:notional+side*(commission+tax+fx)}
}
const amount=(...args)=>components(...args).total

function breakEven(c,e,q,tick,buy,limit,after=null,before=null) {
  if(c.brackets?.length){
    let lo=after===null?1:Math.round(after/tick)+1
    const last=before===null?Infinity:Math.round(before/tick)-1
    for (const [through] of c.brackets) {
      let hi=Math.floor((through+1e-9)/(q*tick*(limit ? 1 : 1-executionDrag(c))))
      hi=Math.min(hi,last)
      if (hi<lo) continue
      if (!Number.isSafeInteger(hi)) fail("Trop de pas de cotation.")
      if (amount(c,grid(hi*tick),q,-1,limit)>=buy-NET_EPSILON) {
        while(lo<hi){
          const mid=Math.floor((lo+hi)/2)
          if(amount(c,grid(mid*tick),q,-1,limit)>=buy-NET_EPSILON) hi=mid
          else lo=mid+1
        }
        return grid(lo*tick)
      }
      lo=hi+1
    }
    if (before!==null) return null
    fail("Aucun seuil dans les tranches documentées.")
  }
  let a = 0, b = e
  for (let i = 0; i < 90 && amount(c,b,q,-1,limit)<buy; i++) b*=2
  if (amount(c,b,q,-1,limit)<buy) fail("Seuil de rentabilité hors limites.")
  for (let i = 0; i < 65; i++) {
    const m=(a+b)/2
    if (amount(c,m,q,-1,limit)>=buy) b=m
    else a=m
  }
  return grid(Math.ceil(b/tick-1e-8)*tick)
}

function winRate(gain, loss) {
  if (gain < -NET_EPSILON) return null
  if (loss <= NET_EPSILON) return 0
  return Math.round(1e9 * loss / (loss + Math.max(0,gain))) / 1e9
}

// Optional local limits never travel in a tape. An absent budget is not a successful check.
function budgetCheck(c, [e,s,t], q, gain, limits, tickGap, tick) {
  keysOnly(limits,['cash','reserve','max_investment','risk','daily_remaining'],
    ['committed_risk','max_fill_quantity','quantity','capital_base'])
  if ('quantity' in limits) int(limits.quantity,1,1e7,'quantity')
  const budget=k=>num(limits[k],0,1e11,k)
  const available=Math.max(0,budget('cash')-budget('reserve'))
  const cash=limits.capital_base==null ? available : Math.min(available,budget('capital_base'))
  const exposure = budget('max_investment'), risk = budget('risk')
  const daily = Math.max(0,budget('daily_remaining')-('committed_risk' in limits ? budget('committed_risk') : 0))
  const fill = !('max_fill_quantity' in limits) || limits.max_fill_quantity===null ?
    1e7 : int(limits.max_fill_quantity,0,1e7,'max_fill_quantity')
  const cashScale=cash<available ? cash : cash ? limits.cash : 0
  const dailyScale=debit=>Math.max(debit,daily ? limits.daily_remaining : 0)
  function excess(actual,limit,scale=0){
    const delta=actual-limit
    if (delta<=8*Number.EPSILON*Math.max(scale,Math.abs(actual),Math.abs(limit))) return 0
    return delta>=1e-6 ? money(delta) : Number(delta.toPrecision(7))
  }
  function fits(debit,credit) {
    const loss=debit-credit
    return !excess(Math.max(debit,loss),cash,cashScale) && !excess(debit,exposure) &&
      !excess(loss,risk,debit) && !excess(loss,daily,dailyScale(debit))
  }
  function credit(guard,x,qty) {
    return x>0 ? amount(guard,x,qty,-1) : 0
  }
  function lowest(sales,x,qty) {
    return Math.min(...sales.map(g=>credit(g,x,qty)))
  }
  function worstSale(sales,qty,interval=true,ceiling=t) {
    // All FX variants share the same commission boundaries in quote units.
    let price=s, proceeds=Infinity, rate
    function consider(x) {
      for (const g of sales) {
        const received=credit(g,x,qty)
        if(received<proceeds || (received===proceeds && x<price)) {
          price=x
          proceeds=received
          rate=saleRate(g)
        }
      }
    }
    consider(s)
    if (interval) {
      consider(tickGap)
      consider(s*.95)
      if (tickGap===0) consider(tick)
      const guard=sales[0]
      // A time close may fall anywhere above the stop and below the limit.
      if (guard.brackets?.length>1) {
        if (ceiling/tick>2**52) fail("Pas de cotation trop fin pour contrôler les paliers.")
        const step=qty*tick*(1-executionDrag(guard))
        for (let j=0;j<guard.brackets.length-1;j++){
          const boundary=(guard.brackets[j][0]+1e-9)/step
          if (boundary>ceiling/tick+2) break
          const k=Math.floor(boundary)
          for(let i=Math.max(1,k-1);i<=k+2;i++){
            const x=grid(i*tick)
            if (x>tickGap && x<ceiling) consider(x)
          }
        }
      }
    }
    return {proceeds,price,rate}
  }
  function feeSegment(g,x,qty,buy) {
    if (!x) return null
    const nominal=qty*x*(1+(buy?1:-1)*executionDrag(g))
    if (g.brackets?.length) {
      for (const [i,[end,floor,pct]] of g.brackets.entries()) {
        if (nominal<=end+1e-9) return 2*i+Number(nominal*pct*.0001<=floor)
      }
      fail("Montant au-delà du dernier palier documenté.")
    }
    const pct=buy ? g.commission_bps : g.sell_bps ?? g.commission_bps
    return nominal*pct*.0001+qty*(g.per_share_quote||0)<=g.minimum_quote
  }
  function jointCap(cap,pairs,interval=true) {
    // FX and expiry bands can create holes in the set of allowable sizes.
    // At a fixed price within both fee segments loss is concave.
    function search(lo,hi) {
      if (hi<lo) return 0
      for (const [entry,sale] of pairs) {
        const {proceeds,price}=worstSale([sale],hi,interval)
        if (fits(amount(entry,e,hi,1),proceeds)) continue
        if (lo===hi) return 0
        if (feeSegment(entry,e,lo,true)===feeSegment(entry,e,hi,true) &&
            feeSegment(sale,price,lo,false)===feeSegment(sale,price,hi,false) &&
            !fits(amount(entry,e,lo,1),credit(sale,price,lo))) return 0
        const mid=Math.floor((lo+hi)/2)
        return search(mid+1,hi-1) || search(lo,mid)
      }
      return hi
    }
    return pairs.length ? search(1,cap) : cap
  }
  const combined=[]
  function evaluate(entry,sale,base=false){
    const rates=[...new Set([entry.per_base,saleRate(entry),saleRate(sale)])].sort((a,b)=>b-a)
    const sales=rates.map(rate=>rate===saleRate(sale)?sale:{...sale,exit_per_base:rate})
    const regular=sales.filter(g=>saleRate(g)>=g.per_base)
    const lower=sales.filter(g=>saleRate(g)<g.per_base).map(g=>[entry,g])
    const pairs=c.brackets?.length>1 ? sales.map(g=>[entry,g]) : lower
    combined.push(...pairs)
    function capacity(interval) {
      const ceiling = Math.min(cash,exposure)
      let lo = 0, hi = 1+Math.min(fill,Math.ceil(ceiling*c.per_base/e))
      if (c.brackets?.length)
        hi = Math.min(hi,1+Math.floor((c.brackets.at(-1)[0]+1e-9)/Math.max(t,e*(1+executionDrag(entry)))))
      while (lo+1<hi) {
        const mid = Math.floor((lo+hi)/2), debit = amount(entry,e,mid,1)
        // Only exits at or below the stop give a monotone upper bound.
        if (fits(debit,worstSale(regular,mid,interval,s).proceeds)) lo=mid
        else hi=mid
      }
      return jointCap(lo,interval?pairs:lower,interval)
    }
    const sizing={affordable_with_risk:capacity(true)}
    if (base) sizing.affordable_at_stop=capacity(false)
    else Object.assign(sizing,{entry_slip_bps:entry.slippage_bps,exit_slip_bps:sale.slippage_bps,
                              exit_per_base:saleRate(sale)})
    if (entry.brackets?.length && e*q*(1+executionDrag(entry))>entry.brackets.at(-1)[0]+1e-9)
      return {...sizing,priced:false,blocks:['stress_unpriced'],entry_cost:null,guard_loss:null,
              cash_required:null,exit_debit:null,budget_exit_per_base:null}
    const buy=amount(entry,e,q,1),worst=worstSale(sales,q)
    const stop=Math.max(0,buy-lowest(sales,s,q)),loss=Math.max(0,buy-worst.proceeds)
    const expiry=worst.price>s
    const gap=expiry ? Math.max(0,buy-worstSale(sales,q,true,s).proceeds) : loss
    const debit=Math.max(0,-worst.proceeds)
    const row={...sizing,priced:true,entry_cost:money(buy),target_net:money(amount(sale,t,q,-1,true)-buy),
      stop_net:money(amount(sale,s,q,-1)-buy),gap_5_net:money(amount(sale,s*.95,q,-1)-buy),
      gap_5_tick_net:money(credit(sale,tickGap,q)-buy),
      stop_loss:money(stop),gap_5_loss:money(Math.max(0,buy-Math.min(lowest(sales,tickGap,q),lowest(sales,s*.95,q)))),
      gap_guard_loss:money(gap),guard_exit:expiry?'time':worst.price===s?'stop':'gap',
      guard_price:grid(worst.price),guard_loss:money(loss),budget_exit_per_base:worst.rate,
      cash_required:money(buy+debit),exit_debit:excess(debit,0),
      cash_shortfall:excess(buy+debit,cash,cashScale),exposure_overshoot:excess(buy,exposure),
      stop_overshoot:excess(stop,risk,buy),daily_stop_overshoot:excess(stop,daily,dailyScale(buy)),
      gap_overshoot:excess(gap,risk,buy),daily_gap_overshoot:excess(gap,daily,dailyScale(buy)),
      guard_overshoot:excess(loss,risk,buy),daily_guard_overshoot:excess(loss,daily,dailyScale(buy)),blocks:[]}
    if (row.cash_shortfall) row.blocks.push('cash')
    if (row.exposure_overshoot) row.blocks.push('exposure')
    if (base && q>fill) row.blocks.push('liquidity')
    if (row.stop_overshoot) row.blocks.push('stop_budget')
    if (row.daily_stop_overshoot) row.blocks.push('daily_budget')
    if (row.gap_overshoot) row.blocks.push('gap_budget')
    if (row.daily_gap_overshoot) row.blocks.push('daily_gap_budget')
    if (expiry && row.guard_overshoot) row.blocks.push('time_budget')
    if (expiry && row.daily_guard_overshoot) row.blocks.push('daily_time_budget')
    if (base && gain<=NET_EPSILON) row.blocks.push('costs_exceed_target')
    return row
  }
  const base=evaluate(c,c,true), slip={...c,slippage_bps:c.slippage_bps+25}
  const matrix={entry_slip:evaluate(slip,c),round_trip_slip:evaluate(slip,slip)}
  if(c.base!==c.quote){
    const fx={...c,exit_per_base:saleRate(c)*1.0025}
    matrix.fx=evaluate(c,fx)
    matrix.entry_slip_fx=evaluate(slip,fx)
    matrix.round_trip_slip_fx=evaluate(slip,{...fx,slippage_bps:slip.slippage_bps})
  }
  const blocks=new Set(base.blocks)
  let cap=base.affordable_with_risk
  for (const row of Object.values(matrix)){
    cap=Math.min(cap,row.affordable_with_risk)
    if (row.blocks.length) blocks.add(row.priced?'stress_budget':'stress_unpriced')
  }
  return {...base,risk_budget:risk,daily_available:money(daily),affordable_under_stress:jointCap(cap,combined),
    budget_stress:matrix,base_blocks:base.blocks,blocks:[...blocks]}
}

export function pricePlan(c, prices, q, tick, limits) {
  checkFees(c, c?.quote)
  int(q, 1, 1e7)
  num(tick, 1e-8, 1e5)
  checkLevels(prices, prices[0], tick)
  const [e,s,t] = prices, buy = amount(c, e, q, 1)
  const profit = amount(c, t, q, -1, true) - buy
  const gross = grossProfit(c,e,t,q)
  const first=components(c,e,q,1), last=components(c,t,q,-1,true)
  const target_fees=Object.fromEntries(["commission","tax","slippage","spread","fx"].map(k=>[k,money(first[k]+last[k])]))
  const stop = amount(c,s,q,-1)-buy, gap = amount(c,s*.95,q,-1)-buy
  const tickGap = grid(Math.floor(s*.95/tick + 1e-8)*tick)
  const fx = {...c,exit_per_base:saleRate(c)*1.0025}
  const slip = {...c,slippage_bps:c.slippage_bps+25}
  const tooLarge = c.brackets?.length && e*q*(1+executionDrag(slip))>c.brackets.at(-1)[0]+1e-9
  const worseDebit = tooLarge ? null : amount(slip,e,q,1)
  const worseCredit = c.base===c.quote ? null : amount(fx,t,q,-1,true)
  const marketBE=breakEven(c,e,q,tick,buy,false)
  const budget=limits===undefined?{}:budgetCheck(c,prices,q,profit,limits,tickGap,tick)
  if (budget.guard_exit==='time' && budget.guard_price>marketBE &&
      amount(c,budget.guard_price,q,-1)-buy < -NET_EPSILON) {
    budget.break_even_after_time=breakEven(c,e,q,tick,buy,false,budget.guard_price,t)
  }
  return {quantity: q, entry_cost: money(buy), target_net: money(profit), stop_net: money(stop),
    gross_target: money(gross), target_friction: money(gross-profit),
    target_fees,break_even_limit:breakEven(c,e,q,tick,buy,true),break_even_market:marketBE,
    gap_1_net: money(amount(c,s*.99,q,-1)-buy), gap_5_net: money(gap), gap_10_net: money(amount(c,s*.9,q,-1)-buy),
    gap_5_price:Number((s*.95).toFixed(10)),gap_5_tick_price:tickGap, gap_5_tick_net:money((tickGap>0 ? amount(c,tickGap,q,-1) : 0)-buy),
    break_even_win_rate:winRate(profit,-stop),gap_break_even_win_rate:winRate(profit,-gap),
    target_fx_stress_net:worseCredit===null ? null : money(worseCredit-buy),
    target_slip_stress_net:worseDebit===null ? null : money(last.total-worseDebit),
    target_combined_stress_net:worseCredit===null || worseDebit===null ? null : money(worseCredit-worseDebit),
    ...budget}
}

function contactEdges(s,t,tick) {
  const tol=Math.min(tick/8,(t-s)/4)
  const ds=Math.min(tol,s*(8*Number.EPSILON))
  const dt=Number.isFinite(t) ? Math.min(tol,t*(8*Number.EPSILON)) : 0
  return [s-ds,s+ds,t-dt]
}
function touch(open, high, low, s, t, edges) {
  if (open <= edges[1]) return [1,open<edges[0] ? open : s]
  if (open >= edges[2]) return [0,t]
  if (low <= edges[1]) return [1,s]
  if (high >= edges[2]) return [0,t]
  return null
}

function pathStats(pool, x, prices, k, end, paths, seed, intact, c, q) {
  const [e,s,t] = prices, n = pool.length
  const edges=contactEdges(s,t,x.tick)
  const size = intact ? n : paths
  const counts = [0,0,0]
  const buy = amount(c,e,q,1)
  const tolerance = signTolerance(buy)
  const pl = new Float64Array(size)
  let state = seed % 2147483646 + 1
  const signs = emptySigns()
  let pos = 0, gaps = 0, sum = 0, gross = 0
  for (let a = 0; a < size; ++a) {
    let p = e, out = 2, anchor = e, scale = 1
    outer: for (let z = k + 1; z <= end; z += x.block) {
      state = (state * 48271) % 2147483647
      const b = pool[intact ? a : Math.floor(state * n / 2147483647)][1]
      const prev = b[4 * z - 1]
      const last = intact ? end : Math.min(z + x.block - 1, end)
      // Reusing the scale avoids drifting over successive blocks of the same session.
      if (anchor!==prev) scale = p / prev
      for (let j = z * 4; j <= last * 4; j += 4) {
        const res = touch(scale*b[j],scale*b[j+1],scale*b[j+2],s,t,edges)
        if (res) {
          out = res[0]
          p = res[1]
          break outer
        }
      }
      anchor = b[4 * last + 3]
      p = scale*anchor
      if (intact) break
    }
    if (t===Infinity && c.brackets?.length && p*q*(1-executionDrag(c))>c.brackets.at(-1)[0]+1e-9)
      return null
    const profit = amount(c,p,q,-1,out===0) - buy
    countSign(signs, profit, tolerance)
    if (out === 1 && p < s) gaps++
    const diff = grossProfit(c,e,p,q)
    if (diff > NET_EPSILON) pos++
    gross += diff
    sum += profit
    counts[out]++
    pl[a] = profit
  }
  pl.sort()
  return {n:size, ...signs, positive_gross:pos, mean_net:money(sum/size), mean_gross:money(gross/size),
    p05:money(pl[Math.ceil(.05*size)-1]), p50:money(pl[Math.ceil(.50*size)-1]),
    p95:money(pl[Math.ceil(.95*size)-1]), gaps, counts:{target:counts[0], stop:counts[1], time:counts[2]}}
}

function volumeState(volume,q) {
  if (volume==null) return 'missing'
  if (volume===0) return 'zero'
  return volume<q ? 'insufficient' : 'sufficient'
}

// Keep conditional price replays apart from the volume check on intact days.
function executionSample(x,[e,s,t],k,end,c,q,cap) {
  const entry=volumeState(x.current_volume[k],q)
  const capacity=cap==null ? 'unknown' : q>cap ? 'insufficient' : 'sufficient'
  const eligible=entry==='sufficient'
  const edges=contactEdges(s,t,x.tick), stopEdges=contactEdges(s,Infinity,x.tick)
  const debit=amount(c,e,q,1), sessions=x.prior.length
  const tolerance=signTolerance(debit)
  const stats=basis=>({basis,sessions,assumed:0,counts:{target:0,stop:0,time:0},unconfirmed:sessions,
                       unpriced:0,...emptySigns(),mean_net:null})
  const volume=stats('volume_only'), supported=stats('paper_supported')
  const labels=['target','stop','time']
  let missed=0, volumeSum=0, paperSum=0
  function count(row,mode,pnl){
    row.assumed++
    row.unconfirmed--
    row.counts[labels[mode]]++
    countSign(row, pnl, tolerance)
  }
  for (let d=0;eligible && d<x.prior.length;d++){
    const b=x.prior[d][1], volumes=x.prior_volume[d], scale=e/b[4*k+3]
    let out=2, price=scale*b[end*4+3], at=end, noLimit=false
    for(let i=k+1;i<=end;i++){
      const j=4*i, o=scale*b[j], h=scale*b[j+1], l=scale*b[j+2]
      let hit=noLimit ? null : touch(o,h,l,s,t,edges)
      if(hit?.[0]===0 && volumeState(volumes[i],q)!=='sufficient'){
        missed++
        noLimit=true
      }
      if(noLimit) hit=touch(o,h,l,s,Infinity,stopEdges)
      if(hit){out=hit[0];price=hit[1];at=i;break}
    }
    if(volumeState(volumes[at],q)!=='sufficient') continue
    const backed=capacity==='sufficient' && !noLimit
    if(c.brackets?.length && price*q*(out===0 ? 1 : 1-executionDrag(c))>c.brackets.at(-1)[0]+1e-9){
      volume.unpriced++
      if(backed) supported.unpriced++
      continue
    }
    const pnl=amount(c,price,q,-1,out===0)-debit
    count(volume,out,pnl)
    volumeSum+=pnl
    if(backed){
      count(supported,out,pnl)
      paperSum+=pnl
    }
  }
  if(volume.assumed) volume.mean_net=money(volumeSum/volume.assumed)
  if(supported.assumed) supported.mean_net=money(paperSum/supported.assumed)
  return {entry_volume_state:entry, capacity, missed_target:missed, ...supported, volume_only:volume}
}

function history(x, end, c, q, r) {
  const signs = emptySigns()
  let n = 0, sum = 0
  const counts = [0,0,0]
  for (const [,b] of x.prior) {
    const sig = breakout(b, x.opening_bars, end)
    if (!sig || minute(x.clock[sig.i+1]) - minute(x.clock[sig.i]) !== 5) continue
    const plan = levels(sig, b[4*sig.i+4], x.tick, r)
    if (!plan) continue
    const [e,s,t] = plan
    const edges=contactEdges(s,t,x.tick)
    let out = 2, price = b[4*end+3]
    for (let j = 4*sig.i+4; j <= end*4; j += 4) {
      const res = touch(b[j], b[j+1], b[j+2], s, t,edges)
      if (res) {
        out = res[0]
        price = res[1]
        break
      }
    }
    const debit = amount(c,e,q,1), tolerance = signTolerance(debit)
    const pnl = amount(c,price,q,-1,out===0)-debit
    countSign(signs, pnl, tolerance)
    if (Math.abs(pnl) > tolerance) sum += pnl
    counts[out]++
    n++
  }
  return {n, ...signs, mean_net:n ? money(sum/n) : null,
    counts:{target:counts[0],stop:counts[1],time:counts[2]}}
}

/** A local scenario, never an eligibility verdict or a broker order. */
export function replay(tape, settings = {}) {
  const x = validateTape(tape)
  keysOnly(settings,[],['quantity','seed','paths','reward','costs','levels','limits'])
  const q = int('quantity' in settings ? settings.quantity : settings.limits?.quantity ?? 1, 1, 1e7,'quantity')
  const source=x.source_decision ?? null
  const seed=int('seed' in settings ? settings.seed : source?.seed ?? 19,0,4294967295,'seed')
  const paths=int('paths' in settings ? settings.paths : source?.paths ?? 10000,100,200000,'paths')
  const r = num('reward' in settings ? settings.reward : x.reward, .01, 100,'reward')
  const c = 'costs' in settings ? settings.costs : x.costs
  checkFees(c, x.quote)
  const k = x.clock.indexOf(x.at), end = x.clock.indexOf(x.until), last = x.current.at(-1)
  let plan = 'levels' in settings ? settings.levels : x.levels
  const manual = plan!==null || 'levels' in settings
  if (manual) checkLevels(plan, last, x.tick)
  else {
    const sig = breakout(x.current, x.opening_bars, k+1)
    if (!sig || sig.i !== k) fail("Pas de première cassure à cette heure.")
    plan = levels(sig, last, x.tick, r)
    if (!plan) fail("Plan caduc après écart de cours.")
  }
  const sizing = pricePlan(c, plan, q, x.tick, settings.limits)
  const execution=executionSample(x,plan,k,end,c,q,settings.limits?.max_fill_quantity)
  const sim=pathStats(x.prior,x,plan,k,end,paths,seed,false,c,q)
  const local=new Set(sizing.blocks ?? [])
  if (amount(c,plan[2],q,-1,true)-amount(c,plan[0],q,1)<=NET_EPSILON) local.add('costs_exceed_target')
  if (['zero','insufficient'].includes(execution.entry_volume_state)) local.add('entry_volume')
  if (sim.mean_net<=0) local.add('negative_net')
  // Quantities, budgets and source evidence are private. Equality to the source
  // cannot be certified. New settings never release a known source veto.
  const sourceBlocks=source ? [...source.blocks] : null
  const blocks=[...new Set([...(sourceBlocks ?? []),...local])]
  const changed=['quantity','levels','costs','reward','limits'].some(key=>key in settings) ||
    (source && (paths!==source.paths || seed!==source.seed))
  const mode=!source ? 'standalone' : changed ? 'variant' : 'unverified'
  const note=mode==='variant' ? 'Variante locale. ' : !source ? 'Aucune décision source. ' :
    'Identité avec le scénario initial non vérifiable. '
  return {schema:"trade-scenario/6", paper_only:true, symbol:x.symbol, date:x.date, at:x.at, until:x.until,
    state:blocks.length?'BLOCK':'REVIEW',scope:'portable_only',mode,eligible:false,full_verdict_available:false,
    notice:note+'Verdict incomplet. Les blocages connus restent actifs. Aucune admissibilité sur papier.',
    blocks,local_blocks:[...local],source_blocks:sourceBlocks,budget_checked:settings.limits!==undefined,
    basis_status:'conditional',coverage:weekdayCoverage(x),
    provenance:x.provenance, last_closed:x.last_closed, timing:x.timing, price_model_only:true,
    execution, synthetic:x.synthetic, manual, levels:plan, costs:c, sizing, seed, block:x.block, sim,
    intact:pathStats(x.prior,x,plan,k,end,paths,seed,true,c,q),
    intact_no_fill:pathStats(x.prior,x,[plan[0],plan[1],Infinity],k,end,paths,seed,true,c,q),
    history:manual ? null : history(x,end,c,q,r)}
}

/** Prepare an opening-range replay from a saved 5m Yahoo response.
 * Bars are grouped in exchange time, never in the browser's system zone.
 * This is a retrospective signal. Loading a new close does not make it executable.
 */
export function fromChart(json, symbol, policy, nowSeconds = Math.floor(Date.now()/1000)) {
  const x = json?.chart?.result?.[0], m = x?.meta
  if (m?.symbol !== symbol || m?.instrumentType !== "EQUITY" || m?.dataGranularity !== "5m" ||
      !m?.exchangeTimezoneName || !m?.currency) fail("Identité, devise ou intervalle non confirmé.")
  const q = x.indicators?.quote?.[0]
  keysOnly(policy,['tick','costs'],['synthetic','price_origin','assumption_origin','until','early'])
  if ('currentTradingPeriod' in m &&
      (!m.currentTradingPeriod || typeof m.currentTradingPeriod!=='object' || Array.isArray(m.currentTradingPeriod)))
    fail("Horaires de marché illisibles.")
  if (m.currentTradingPeriod && 'regular' in m.currentTradingPeriod && !m.currentTradingPeriod.regular)
    fail("Horaires de séance illisibles.")
  const marks=[json,json.chart,x,m].filter(v=>Object.hasOwn(v,'synthetic')).map(v=>v.synthetic)
  if(marks.some(v=>typeof v!=='boolean') || new Set(marks).size>1 ||
     ('synthetic' in policy && typeof policy.synthetic!=='boolean')) fail("Origine des cours incohérente.")
  const declared=policy.price_origin ?? (policy.synthetic ? 'synthetic' : undefined)
  const observed=marks.length ? (marks[0] ? 'synthetic' : 'historical') : undefined
  if (declared && observed && declared!==observed) fail("Déclaration des cours contradictoire.")
  const provenance={prices:observed??declared??'unknown',
    assumptions:policy.synthetic ? 'synthetic' : policy.assumption_origin??'declared'}
  if (!Array.isArray(x.timestamp) || x.timestamp.length > 20000 ||
       ["open","high","low","close"].some(k => !Array.isArray(q?.[k]) || q[k].length !== x.timestamp.length))
    fail("Colonnes de prix incohérentes.")
  if (q.volume!=null && (!Array.isArray(q.volume) || q.volume.length!==x.timestamp.length))
    fail("Colonnes de volumes incohérentes.")
  const tz = m.exchangeTimezoneName
  const label = new Intl.DateTimeFormat("sv-SE", {timeZone:tz, year:"numeric",month:"2-digit",
         day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"})
  const local = sec => {
    const parts = Object.fromEntries(label.formatToParts(new Date(sec*1000)).map(p=>[p.type,p.value]))
    return [parts.year+"-"+parts.month+"-"+parts.day,parts.hour+":"+parts.minute]
  }
  const time = z => String(Math.floor(z/60)).padStart(2,"0")+":"+String(z%60).padStart(2,"0")
  const known = {
    "America/New_York":[[570,960]], "America/Toronto":[[570,960]],
    "Europe/Amsterdam":[[540,1050]], "Europe/Paris":[[540,1050]], "Europe/Brussels":[[540,1050]],
    "Europe/Berlin":[[540,1050]], "Europe/London":[[480,990]],
    "Asia/Tokyo":[[540,690],[750,930]], "Asia/Hong_Kong":[[570,720],[780,960]],
    "Asia/Shanghai":[[570,690],[780,900]], "Asia/Kolkata":[[555,930]],
    "Asia/Taipei":[[540,810]], "Asia/Seoul":[[540,930]], "Australia/Sydney":[[600,960]],
    "Asia/Singapore":[[540,720],[780,1020]]
  }
  let ranges = Object.hasOwn(known,tz) ? known[tz] : null
  let inferred = false
  if (!ranges) {
    const regular = m.currentTradingPeriod?.regular
    if (!regular || !Number.isInteger(regular.start) || !Number.isInteger(regular.end))
      fail("Horaires introuvables. Importer le calendrier de la place.")
    const [day,first] = local(regular.start), [other,last] = local(regular.end)
    if (day !== other || minute(last)<=minute(first) || (minute(last)-minute(first))%5)
      fail("Séance atypique. Importer des données préparées.")
    ranges = [[minute(first),minute(last)]]
    inferred = true
  }
  const starts = [], times = []
  for (const [a,b] of ranges) for (let i=a; i<b; i+=5) {starts.push(time(i));times.push(time(i+5))}
  if ('early' in policy) {
    if (!policy.early || typeof policy.early!=='object' || Array.isArray(policy.early))
      fail("Clôtures anticipées invalides.")
    for (const [day,close] of Object.entries(policy.early)) {
      date(day)
      if (!times.includes(close)) fail("Clôture anticipée hors séance.")
    }
  }
  const cutoff = Math.min(num(m.regularMarketTime,1),num(nowSeconds,1))
  const sessions = new Map(), volumes=new Map(), bad = new Set()
  for (let i=0;i<x.timestamp.length;i++) {
    const t = x.timestamp[i]
    if (!Number.isInteger(t) || t%300 || t+300>cutoff) continue
    const [d,at] = local(t)
    const j = starts.indexOf(at)
    if (j<0) continue
    if (!sessions.has(d)) {
      sessions.set(d,new Map())
      volumes.set(d,Array(times.length).fill(null))
    }
    const session = sessions.get(d)
    if (session.has(j)) bad.add(d)
    session.set(j,[q.open[i],q.high[i],q.low[i],q.close[i]])
    volumes.get(d)[j]=q.volume?.[i]??null
  }
  const days = [...sessions.keys()].sort(), day = days.pop()
  if (!day || bad.has(day)) fail("Dernière séance absente ou dupliquée.")
  const history = []
  for (const d of days) {
    const s = sessions.get(d)
    if (s.size !== times.length || bad.has(d) || (policy.early?.[d] && policy.early[d]!==times.at(-1))) continue
    const buf = starts.flatMap((_,i)=>s.get(i))
    try {checkBars(buf,times.length)} catch {continue}
    history.push([d,buf])
  }
  if (history.length<15) fail("Moins de 15 séances complètes. Aucune extrapolation.")
  const present = sessions.get(day)
  const buf = []
  let signal = null
  const end=policy.until==null ? times.length-2 : times.indexOf(policy.until)
  if (end<1) fail("Heure de sortie hors séance.")
  let close=times.length-1
  if (policy.early?.[day]!=null) close=times.indexOf(policy.early[day])
  const regular=m.currentTradingPeriod?.regular
  if(regular){
    if(!Number.isInteger(regular.end)||regular.end%300) fail("Clôture annoncée invalide.")
    const [dayEnd,last]=local(regular.end)
    if('start' in regular){
      if(!Number.isInteger(regular.start)||regular.start%300) fail("Ouverture annoncée invalide.")
      const [dayStart,first]=local(regular.start)
      if(dayStart!==dayEnd || first>=last || (dayEnd===day && first!==starts[0]))
        fail("Ouverture annoncée incompatible avec le marché.")
    }
    if(dayEnd===day) close=Math.min(close,times.indexOf(last))
  }
  if(close<end) fail("Séance raccourcie. La sortie ne peut pas être vérifiée.")
  for (let i=0; i<=Math.min(end-1,Math.max(...present.keys())); i++) {
    const row = present.get(i)
    if (!row) fail("Bougie absente avant le signal.")
    checkBars(row,1)
    buf.push(...row)
    signal = breakout(buf,3,i+1)
    if (signal) break
  }
  if (!signal) fail("Aucune première cassure à la hausse sur la dernière séance disponible.")
  const unit = m.currency === "GBp" ? "GBX" : m.currency === "ZAc" ? "ZAC" : m.currency
  if (unit !== policy.costs.quote) fail("Barème incompatible avec la cotation.")
  const [nowDay,nowAt]=local(nowSeconds)
  const latest=Math.max(...[...present.keys()].filter(j=>j<=close))
  const stale=latest>signal.i || nowDay!==day || minute(nowAt)>=minute(times[signal.i])+5
  const prior=history.slice(-60)
  return validateTape({schema:"trade-bars/4",source_decision:null,synthetic:Object.values(provenance).includes('synthetic'),
    basis_status:'conditional',price_unit:unit,adjustment:'unknown',
    provenance, last_closed:times[latest], timing:stale?'stale':'at_cut', quote:unit,symbol,date:day,timezone:tz,
    current_volume:volumes.get(day).slice(0,signal.i+1),prior_volume:prior.map(([d])=>volumes.get(d)),
    at:times[signal.i],until:times[end],tick:policy.tick,current:buf,prior,
    skipped:days.length-history.length,clock:times,levels:null,block:6,opening_bars:3,reward:1.5,
    costs:policy.costs, inferred})
}

// The private calendar and its sources are deliberately absent from a portable tape.
function weekdayCoverage(x) {
  const days=[...x.prior.map(([d])=>d),x.date]
  const first=new Date(days[0]).getUTCDay()
  const length=1+(Date.parse(x.date)-Date.parse(days[0]))/86400000
  const isWeekday=d=>d>0 && d<6
  let expected=Math.floor(length/7)*5
  for(let i=0;i<length%7;i++) if(isWeekday((first+i)%7)) expected++
  const observed=days.filter(d=>isWeekday(new Date(d).getUTCDay())).length
  return {calendar_status:'unknown',from:days[0],through:x.date,price_unit:x.price_unit,
    adjustment:x.adjustment,sessions_used:days.length,expected_sessions:expected,
    missing_sessions:expected-observed,unexpected_sessions:days.length-observed}
}

/** Unstopped underlying paths, not a confidence interval for P&L. */
export function priceBands(tape,seed=19) {
  const x = validateTape(tape)
  const k = x.clock.indexOf(x.at), end = x.clock.indexOf(x.until), n = x.prior.length
  const bins = Array.from({length:end-k+1},()=>new Float64Array(512))
  let state = (int(seed,0,4294967295)+151)%2147483646 + 1
  const start = x.levels?.[0] ?? nearest(x.current.at(-1),x.tick)
  for (let j=0;j<512;j++) {
    let price = start, anchor = start, scale = 1
    bins[0][j] = price
    for (let a=k+1;a<=end;a+=x.block) {
      state = (state * 48271) % 2147483647
      const buf = x.prior[Math.floor(state*n/2147483647)][1]
      if (buf[4*a-1]!==anchor) scale = price/buf[4*a-1]
      for(let i=a;i<=Math.min(a+x.block-1,end);i++) {
        anchor = buf[4*i+3]
        price = anchor*scale
        bins[i-k][j] = price
      }
    }
  }
  return bins.map(b=>{
    b.sort()
    return [b[51],b[255],b[460]].map(v=>Math.round(v*1e7)/1e7)
  })
}

// Binding the same terms to a saved tape keeps the market and resident tax choices separate.
export function withTariff(costs,row,fxBps) {
  checkFees(costs,costs.quote)
  if (!row || row.quote!==costs.quote || !row.fee) fail("Devise ou barème incompatible.")
  keysOnly(row.fee,['commission_bps','minimum_quote'],[...feeFields,'sell_bps','brackets'])
  if (!namedTerms.has(row.id)) fail("Référence tarifaire inconnue.")
  const {base,quote,per_base,tax_bps,tax_cap_base,slippage_bps,buy_levy_bps,sell_levy_bps}=costs
  const next={base,quote,per_base,tax_bps,tax_cap_base,slippage_bps,tariff:row.id,
    exit_per_base:costs.exit_per_base ?? null,spread_bps:costs.spread_bps ?? 0,
    buy_levy_bps:buy_levy_bps??0,sell_levy_bps:sell_levy_bps??0,
    fx_bps:base===quote?0:fxBps,...row.fee}
  checkFees(next,quote)
  return next
}

// Independent cash-only spot path. Monetary inputs and rates in basis points use 18 decimal places.
const spotScale = 10n**18n, spotBasis = 10000n*spotScale, spotLimit = 10n**14n*spotScale
function spotUnits(raw, low, high) {
  if(typeof raw!=='number' && typeof raw!=='string')fail("Décimal attendu.")
  const str = String(raw)
  if(str.length>44 || str!==str.trim())fail("Nombre décimal invalide.")
  const match = /^(-?)([0-9]*)(?:\.([0-9]{0,18}))?(?:[eE]([+-]?[0-9]{1,2}))?$/.exec(str)
  if(!match || (!match[2] && !match[3]))fail("Nombre décimal invalide.")
  const exp = Number(match[4]||0)+18-(match[3]||'').length
  let value = BigInt((match[2]||"0")+(match[3]||""))*(match[1]?-1n:1n)
  if(exp<0){
    const divisor = 10n**BigInt(-exp)
    if(value%divisor)fail("Précision insuffisante.")
    value /= divisor
  }else value *= 10n**BigInt(exp)
  if(value<low || value>high)fail("Décimal hors limites.")
  return value
}
function spotText(x, scale) {
  const sign = x<0n ? '-' : '', a = x<0n ? -x : x
  const rest = String(a%scale).padStart(String(scale).length-1,'0').replace(/0+$/,'')
  return sign+String(a/scale)+(rest ? '.'+rest : '')
}

/** Exact decimal strings. Positive fees in the base asset reduce sellable inventory.
 * Missing role preserves the earlier signed direct-rate interface. Explicit taker rates cannot be negative.
 */
export function spotExact(spec) {
  keysOnly(spec,['quantity','entry','exit','tick','buyBps','sellBps'],
    ['slipBps','extra','buyFeeAsset','sellFeeAsset','buyRole','sellRole','quantityStep','minQuantity','minNotional'])
  const {quantity,entry,exit,tick,buyBps,sellBps,slipBps=0,extra=0,buyFeeAsset='quote',sellFeeAsset='quote',
    buyRole,sellRole,quantityStep,minQuantity=0,minNotional=0} = spec
  if(![buyFeeAsset,sellFeeAsset].every(a=>a==='base'||a==='quote') ||
      ![buyRole,sellRole].every(a=>a===undefined||a==='maker'||a==='taker'))
    fail("Actif de frais ou rôle invalide.")
  const inBase = buyFeeAsset==='base', outBase = sellFeeAsset==='base'
  if((inBase||outBase) && quantityStep===undefined)fail("Pas de quantité requis.")
  const S = spotScale, B = spotBasis, M = S*S*B*B
  const input = (v,low=1n)=>spotUnits(v,low,spotLimit)
  const rate = (v,role)=>spotUnits(v,role==='taker'?0n:-100n*S,1000n*S)
  const q = input(quantity), e = input(entry), t = input(exit), g = input(tick)
  const step = quantityStep===undefined ? null : input(quantityStep)
  const s = rate(slipBps,'taker'), m = rate(buyBps,buyRole), n = rate(sellBps,sellRole)
  const other = input(extra,0n), minimum = input(minQuantity,0n), notional = input(minNotional,0n)
  if(e%g || t%g || (step && q%step))fail("Prix ou quantité hors pas.")
  // Inventory in units of S*B. Never sell more than the original amount using an assumed rebate.
  const available = q*(inBase?B-m:B), reserve = outBase && n>0n ? n : 0n
  const stock = available<q*B ? available : q*B
  const sold = step===null ? q : stock/(step*(B+reserve))*step
  const remaining = available-sold*(outBase?B+n:B)
  if(sold<=0n || sold*B>available || remaining<0n)fail("Quantité disponible insuffisante.")
  const debit = q*e*(B+s), credit = sold*t*(B-s)
  if(q<minimum || sold<minimum || debit<notional*S*B || credit<notional*S*B)
    fail("Minimum de quantité ou de montant non atteint.")
  // Cash in units of M. Ceiling uses the first tick satisfying both net and notional.
  const paid = debit*(inBase?B:B+m), received = credit*(outBase?B:B-n), addon = other*M/S
  const perTick = sold*g*(B-s), cashTick = perTick*(outBase?B:B-n)
  const first = (paid+addon+cashTick-1n)/cashTick, floor = (notional*S*B+perTick-1n)/perTick
  const be = (first>floor?first:floor)*g
  if(be>spotLimit)fail("Point mort hors limites.")
  const gross = (t-e)*q*B*B, net = received-paid-addon
  const amount = v=>spotText(v,S), inventory = v=>spotText(v,S*B), cash = v=>spotText(v,M)
  return {entry:amount(e), exit:amount(t), tick:amount(g), quantity:amount(q),
    ...(step===null?{}:{quantity_step:amount(step)}), min_quantity:amount(minimum), min_notional:amount(notional),
    available_quantity:inventory(available), sell_quantity:amount(sold), remaining_quantity:inventory(remaining),
    remaining_value:cash(remaining*t*B), buy_bps:amount(m), sell_bps:amount(n), slippage_bps:amount(s),
    buy_fee:inBase?inventory(q*m):cash(debit*m), sell_fee:outBase?inventory(sold*n):cash(credit*n),
    buy_fee_quote:cash(inBase?q*m*t*B:debit*m), sell_fee_quote:cash(outBase?sold*n*t*B:credit*n),
    other_quote:amount(other), gross:cash(gross), slippage:cash((q*e+sold*t)*s*B),
    costs_excluding_residual:cash(gross-net-remaining*t*B), net_with_marked_residual:cash(net+remaining*t*B),
    friction:cash(gross-net), net:cash(net), break_even:amount(be), entry_cost:cash(paid), exit_credit:cash(received)}
}

/** Approximate numeric projection for existing displays. Use spotExact for decisions on the tick grid. */
export function spotPlan(spec) {
  return Object.fromEntries(Object.entries(spotExact(spec)).map(([key,v])=>[key,Number(v)]))
}
