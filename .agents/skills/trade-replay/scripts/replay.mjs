// Trade Replay Lab. Browser/Node module. Local calculation only, no storage or network.
const fail = message => { throw new Error(message) }
const num = (x, min = 0, max = 1e11) => {
  if (!Number.isFinite(x) || x < min || x > max) fail("Nombre hors limites.")
  return x
}
const int = (x, a, b) => Number.isSafeInteger(x) ? num(x, a, b) : fail("Entier requis.")
function date(s) {
  if (typeof s !== "string" || !/^\d{4}-\d\d-\d\d$/.test(s) ||
      !Number.isFinite(Date.parse(s)) || new Date(s).toISOString().slice(0, 10) !== s) fail("Date invalide.")
  return s
}
function minute(s) {
  if (typeof s !== "string" || !/^([01]\d|2[0-3]):[0-5]\d$/.test(s)) fail("Heure locale invalide.")
  return Number(s.slice(0, 2)) * 60 + Number(s.slice(3))
}
const money = x => Math.round(x * 1e6) / 1e6
const grid = x => Math.round(x * 1e8) / 1e8
const nearest = (x, tick) => grid(Math.floor(x / tick + .50000001) * tick)
function checkFees(c, quote) {
  if (!c || !/^[A-Z]{3}$/.test(c.base) || typeof c.base !== "string" || c.quote !== quote)
    fail("Devise du barème invalide.")
  num(c.per_base, 1e-9, 1e9)
  for (const k of ["tax_bps", "commission_bps", "fx_bps", "slippage_bps"]) num(c[k], 0, 1000)
  for (const k of ["minimum_quote", "tax_cap_base"]) num(c[k], 0, 1e9)
  for (const k of ["maximum_quote","per_share_quote","fixed_quote"]) if (k in c) num(c[k],0,1e9)
  for (const k of ["maximum_bps","sell_bps","buy_levy_bps","sell_levy_bps"]) if (k in c && (k!=="sell_bps" || c[k]!==null)) num(c[k],0,1000)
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
  if (quote === c.base && (c.per_base !== 1 || c.fx_bps !== 0)) fail("Conversion incohérente.")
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

export function validateTape(x) {
  if (!x || x.schema !== "trade-bars/1" || typeof x.synthetic !== "boolean" ||
      typeof x.symbol !== "string" || !/^[A-Z0-9][A-Z0-9_:.&-]{0,47}$/.test(x.symbol) ||
      x.symbol.includes("..") || typeof x.quote !== "string" || !/^[A-Z]{3}$/.test(x.quote) ||
      typeof x.timezone !== "string" || !/^[A-Za-z0-9_+/-]{1,90}$/.test(x.timezone)) fail("Série incompatible.")
  date(x.date)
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
  checkBars(x.current, k + 1)
  if (!Array.isArray(x.prior) || x.prior.length < 15 || x.prior.length > 500) fail("Historique insuffisant ou trop long.")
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

function components(c, price, q, side, limit = false) {
  const raw = q * price / c.per_base
  const slippage = limit ? 0 : raw * c.slippage_bps * .0001
  const notional = raw + side * slippage
  const commission = brokerage(c, notional*c.per_base, q, side)/c.per_base
  const levies = (side===1 ? c.buy_levy_bps : c.sell_levy_bps) || 0
  const tax = Math.min(c.tax_cap_base || Infinity, notional*c.tax_bps*.0001) + notional*levies*.0001
  const fx = notional*c.fx_bps*.0001
  return {commission,tax,slippage,fx,total:notional+side*(commission+tax+fx)}
}
const amount=(...args)=>components(...args).total

function limitBreakEven(c,e,q,tick,buy) {
  if(c.brackets?.length){
    let lo=1
    for (const [through] of c.brackets) {
      let hi=Math.floor((through+1e-9)/(q*tick))
      if (hi<lo) continue
      if (!Number.isSafeInteger(hi)) fail("Trop de pas de cotation.")
      if (amount(c,grid(hi*tick),q,-1,true)>=buy-1e-10) {
        while(lo<hi){
          const mid=Math.floor((lo+hi)/2)
          if(amount(c,grid(mid*tick),q,-1,true)>=buy-1e-10) hi=mid
          else lo=mid+1
        }
        return grid(lo*tick)
      }
      lo=hi+1
    }
    fail("Aucun seuil dans les tranches documentées.")
  }
  let a = 0, b = e
  for (let i = 0; i < 90 && amount(c,b,q,-1,true)<buy; i++) b*=2
  for (let i = 0; i < 65; i++) {
    const m=(a+b)/2
    if (amount(c,m,q,-1,true)>=buy) b=m
    else a=m
  }
  return grid(Math.ceil(b/tick-1e-8)*tick)
}

export function pricePlan(c, prices, q, tick) {
  checkFees(c, c.quote)
  int(q, 1, 1e7)
  num(tick, 1e-8, 1e5)
  checkLevels(prices, prices[0], tick)
  const [e,s,t] = prices, buy = amount(c, e, q, 1)
  const profit = amount(c, t, q, -1, true) - buy
  const gross = (t - e) * q / c.per_base
  const first=components(c,e,q,1), last=components(c,t,q,-1,true)
  const target_fees=Object.fromEntries(["commission","tax","slippage","fx"].map(k=>[k,money(first[k]+last[k])]))
  return {quantity: q, entry_cost: money(buy), target_net: money(profit), stop_net: money(amount(c,s,q,-1)-buy),
    gross_target: money(gross), target_friction: money(gross-profit),
    target_fees,break_even_limit: limitBreakEven(c,e,q,tick,buy), gap_5_net: money(amount(c,s*.95,q,-1)-buy)}
}

function touch(open, high, low, s, t) {
  if (open <= s) return [1,open]
  if (open >= t) return [0,t]
  if (low <= s) return [1,s]
  if (high >= t) return [0,t]
  return null
}

function pathStats(pool, x, prices, k, end, paths, seed, intact, c, q) {
  const [e,s,t] = prices, n = pool.length
  const size = intact ? n : paths
  const counts = [0,0,0]
  const buy = amount(c,e,q,1)
  const pl = new Float64Array(size)
  let state = seed % 2147483646 + 1
  let wins = 0, pos = 0, gaps = 0, sum = 0, gross = 0
  for (let a = 0; a < size; ++a) {
    let p = e, out = 2
    outer: for (let z = k + 1; z <= end; z += x.block) {
      state = (state * 48271) % 2147483647
      const b = pool[intact ? a : Math.floor(state * n / 2147483647)][1]
      const prev = b[4 * z - 1]
      const last = intact ? end : Math.min(z + x.block - 1, end)
      for (let j = z * 4; j <= last * 4; j += 4) {
        const res = touch(p * (b[j]/prev), p * (b[j+1]/prev), p * (b[j+2]/prev), s, t)
        if (res) {
          out = res[0]
          p = res[1]
          break outer
        }
      }
      p *= b[4 * last + 3] / prev
      if (intact) break
    }
    const profit = amount(c,p,q,-1,out===0) - buy
    if (profit > 1e-10) wins++
    if (out === 1 && p < s) gaps++
    const diff = (p-e) * q / c.per_base
    if (diff > 1e-10) pos++
    gross += diff
    sum += profit
    counts[out]++
    pl[a] = profit
  }
  pl.sort()
  return {n:size, positive_net:wins, positive_gross:pos, mean_net:money(sum/size), mean_gross:money(gross/size),
    p05:money(pl[Math.ceil(.05*size)-1]), p50:money(pl[Math.ceil(.50*size)-1]),
    p95:money(pl[Math.ceil(.95*size)-1]), gaps, counts:{target:counts[0], stop:counts[1], time:counts[2]}}
}

function history(x, end, c, q, r) {
  let n = 0, good = 0, sum = 0
  const counts = [0,0,0]
  for (const [,b] of x.prior) {
    const sig = breakout(b, x.opening_bars, end)
    if (!sig || minute(x.clock[sig.i+1]) - minute(x.clock[sig.i]) !== 5) continue
    const plan = levels(sig, b[4*sig.i+4], x.tick, r)
    if (!plan) continue
    const [e,s,t] = plan
    let out = 2, price = b[4*end+3]
    for (let j = 4*sig.i+4; j <= end*4; j += 4) {
      const res = touch(b[j], b[j+1], b[j+2], s, t)
      if (res) {
        out = res[0]
        price = res[1]
        break
      }
    }
    const pnl = money(amount(c,price,q,-1,out===0)-amount(c,e,q,1))
    sum += pnl
    if (pnl > 0) good++
    counts[out]++
    n++
  }
  return {n, positive_net:good, mean_net:n ? money(sum/n) : null,
    counts:{target:counts[0],stop:counts[1],time:counts[2]}}
}

/** A local scenario, never an eligibility verdict or a broker order. */
export function replay(tape, settings = {}) {
  const x = validateTape(tape)
  const q = int(settings.quantity ?? 1, 1, 1e7), seed = int(settings.seed ?? 19, 0, 4294967295)
  const paths = int(settings.paths ?? 10000, 100, 200000), r = num(settings.reward ?? x.reward, .01, 100)
  const c = settings.costs ?? x.costs
  checkFees(c, x.quote)
  const k = x.clock.indexOf(x.at), end = x.clock.indexOf(x.until), last = x.current.at(-1)
  let plan = settings.levels ?? x.levels
  const manual = Boolean(plan)
  if (manual) checkLevels(plan, last, x.tick)
  else {
    const sig = breakout(x.current, x.opening_bars, k+1)
    if (!sig || sig.i !== k) fail("Pas de première cassure à cette heure.")
    plan = levels(sig, last, x.tick, r)
    if (!plan) fail("Plan caduc après écart de cours.")
  }
  const sizing = pricePlan(c, plan, q, x.tick)
  return {schema:"trade-scenario/1", paper_only:true, symbol:x.symbol, date:x.date, at:x.at, until:x.until,
    synthetic:x.synthetic, manual, levels:plan, costs:c, sizing, seed, block:x.block,
    sim:pathStats(x.prior,x,plan,k,end,paths,seed,false,c,q),
    intact:pathStats(x.prior,x,plan,k,end,paths,seed,true,c,q),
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
  if (!Array.isArray(x.timestamp) || x.timestamp.length > 20000 ||
       ["open","high","low","close"].some(k => !Array.isArray(q?.[k]) || q[k].length !== x.timestamp.length))
    fail("Colonnes de prix incohérentes.")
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
  const cutoff = Math.min(num(m.regularMarketTime,1),num(nowSeconds,1))
  const sessions = new Map(), bad = new Set()
  for (let i=0;i<x.timestamp.length;i++) {
    const t = x.timestamp[i]
    if (!Number.isInteger(t) || t%300 || t+300>cutoff) continue
    const [d,at] = local(t)
    const j = starts.indexOf(at)
    if (j<0) continue
    if (!sessions.has(d)) sessions.set(d,new Map())
    const session = sessions.get(d)
    if (session.has(j)) bad.add(d)
    session.set(j,[q.open[i],q.high[i],q.low[i],q.close[i]])
  }
  const days = [...sessions.keys()].sort(), day = days.pop()
  if (!day || bad.has(day)) fail("Dernière séance absente ou dupliquée.")
  const history = []
  for (const d of days) {
    const s = sessions.get(d)
    if (s.size !== times.length || bad.has(d)) continue
    const buf = starts.flatMap((_,i)=>s.get(i))
    try {checkBars(buf,times.length)} catch {continue}
    history.push([d,buf])
  }
  if (history.length<15) fail("Moins de 15 séances complètes. Aucune extrapolation.")
  const present = sessions.get(day)
  const buf = []
  let signal = null
  const end = times.length - 2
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
  const regular = m.currentTradingPeriod?.regular
  if (regular?.end && local(regular.end)[0]===day && minute(local(regular.end)[1])<minute(times[end]))
    fail("Séance raccourcie. La sortie ne peut pas être vérifiée.")
  return validateTape({schema:"trade-bars/1",synthetic:false,quote:unit,symbol,date:day,timezone:tz,
    at:times[signal.i],until:times[end],tick:policy.tick,current:buf,prior:history.slice(-60),
    skipped:days.length-history.length,clock:times,levels:null,block:6,opening_bars:3,reward:1.5,
    costs:policy.costs, inferred})
}

/** Unstopped underlying paths, not a confidence interval for P&L. */
export function priceBands(tape,seed=19) {
  const x = validateTape(tape)
  const k = x.clock.indexOf(x.at), end = x.clock.indexOf(x.until), n = x.prior.length
  const bins = Array.from({length:end-k+1},()=>new Float64Array(512))
  let state = (int(seed,0,4294967295)+151)%2147483646 + 1
  const start = x.levels?.[0] ?? nearest(x.current.at(-1),x.tick)
  for (let j=0;j<512;j++) {
    let price = start
    bins[0][j] = price
    for (let a=k+1;a<=end;a+=x.block) {
      state = (state * 48271) % 2147483647
      const buf = x.prior[Math.floor(state*n/2147483647)][1]
      const scale = price/buf[4*a-1]
      for(let i=a;i<=Math.min(a+x.block-1,end);i++) {
        price = buf[4*i+3]*scale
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
  const {base,quote,per_base,tax_bps,tax_cap_base,slippage_bps,buy_levy_bps,sell_levy_bps}=costs
  const next={base,quote,per_base,tax_bps,tax_cap_base,slippage_bps,tariff:row.id,
    buy_levy_bps:buy_levy_bps??0,sell_levy_bps:sell_levy_bps??0,
    fx_bps:base===quote?0:fxBps,...row.fee}
  checkFees(next,quote)
  return next
}

// Spot is a cash-flow estimate only. Values in the pair's quote unit, no leverage.
// Compute the first tradable exit tick with integer arithmetic to avoid binary rounding.
export function spotPlan({quantity,entry,exit,tick,buyBps,sellBps,slipBps=0,extra=0}) {
  const scale=10n**18n
  function dec(raw,low,high) {
    const s=String(raw).trim()
    const match=/^(-?)(\d*)(?:\.(\d{0,18}))?(?:[eE]([+-]?\d{1,2}))?$/.exec(s)
    if(!match||!match[2]&&!match[3]||s.length>44)fail("Nombre décimal invalide.")
    num(Number(s),low,high)
    const exp=Number(match[4]||0)+18-(match[3]||'').length
    const n=BigInt((match[2]||"0")+(match[3]||""))*(match[1]?-1n:1n)
    if(exp<0){
      const f=10n**BigInt(-exp)
      if(n%f)fail("Précision insuffisante.")
      return n/f
    }
    return n*10n**BigInt(exp)
  }
  const q=dec(quantity,1e-18,1e14),e=dec(entry,1e-18,1e14),t=dec(exit,1e-18,1e14)
  const g=dec(tick,1e-18,1e14),s=dec(slipBps,0,1000),m=dec(buyBps,-100,1000),n=dec(sellBps,-100,1000),other=dec(extra,0,1e14)
  if (e%g||t%g)fail("Prix hors pas de cotation.")
  const b=10000n*scale, divisor=scale*scale*b*b
  const buy=q*e*(b+s),sell=q*t*(b-s),paid=buy*(b+m),received=sell*(b-n),addon=other*divisor/scale
  const costPerTick=q*g*(b-s)*(b-n)
  const first=(paid+addon+costPerTick-1n)/costPerTick
  const convert=x=>Number(x)/Number(divisor)
  const nominal=(t-e)*q*b*b,pnl=received-paid-addon
  return {gross:convert(nominal),entry_cost:convert(paid),net:convert(pnl),break_even:Number(first*g)/Number(scale),
      buy_fee:convert(buy*m),sell_fee:convert(sell*n),slippage:convert((t+e)*q*b*s),friction:convert(nominal-pnl)}
}
