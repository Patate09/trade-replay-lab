import test from 'node:test'
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import {readFileSync, mkdtempSync, rmSync, writeFileSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join, dirname} from 'node:path'
import {fileURLToPath} from 'node:url'
import {pricePlan,withTariff,spotPlan,replay,priceBands,validateTape,fromChart} from '../.agents/skills/trade-replay/scripts/replay.mjs'

const root=dirname(dirname(fileURLToPath(import.meta.url)))
const folder=mkdtempSync(join(tmpdir(),'trade-replay-test-'))
const python=process.env.PYTHON || (process.platform==='win32'?'python':'python3')
const run=(...args)=>execFileSync(python,['-B',join(root,'replay.py'),...args],{cwd:folder})
const data=name=>JSON.parse(readFileSync(join(folder,name),'utf8'))
run('sample','--out','input')
run('demo','--out','demo','--tape')
const tape=data('demo/bars.json'), reference=data('demo/report.json')
test.after(()=>rmSync(folder,{recursive:true,force:true}))

function compare(x,doc) {
  const result=replay(x,{quantity:doc.sizing.quantity,paths:doc.sim.n,seed:doc.model.seed})
  assert.deepEqual(result.levels,[doc.levels.entry,doc.levels.stop,doc.levels.target])
  for (const section of ['sim','intact','intact_no_fill','execution','sizing','history']) {
    if (result[section]===null) { assert.equal(doc[section],null);continue }
    for (const [k,v] of Object.entries(result[section])) {
      const expected=doc[section][k]
      if (typeof v==='number') assert.ok(Math.abs(v-expected)<1.1e-6,section+'/'+k+' '+v+' vs '+expected)
      else assert.deepEqual(v,expected)
    }
  }
  const b=priceBands(x,doc.model.seed)
  assert.equal(b.length,doc.curve.bands.length)
  b.forEach((v,i)=>v.forEach((z,j)=>assert.ok(Math.abs(z-doc.curve.bands[i][j])<1.1e-7)))
}

test('FICT examples match the full card before replay and retain both vetoes', () => {
  const full = JSON.parse(run('example', '--json'))
  const sample = JSON.parse(execFileSync(process.execPath, [join(root, 'examples/costs.mjs')], {cwd: folder}))
  const local = JSON.parse(execFileSync(python, ['-B', join(root, 'examples/costs.py')], {cwd: folder}))
  assert.deepEqual(sample, local)
  assert.deepEqual(sample.blocks, ['gap_budget', 'stress_budget'])
  assert.deepEqual(Object.keys(sample).sort(), [
    'blocks', 'break_even_limit', 'gap_5_net', 'gross_target', 'risk_budget',
    'stop_net', 'target_friction', 'target_net'
  ])
  for (const [field, value] of Object.entries(sample)) assert.deepEqual(value, full.sizing[field], field)
  assert.equal(full.state, 'BLOCK')
  assert.equal(full.synthetic, true)
  assert.equal(full.paper_only, true)
  assert.ok(!('sim' in full))
})

test('a standalone worksheet accepts both FICT producers and keeps both vetoes', () => {
  const raw = execFileSync(process.execPath, [join(root, 'examples/costs.mjs')], {cwd: folder})
  const py = execFileSync(python, ['-B', join(root, 'examples/costs.py')], {cwd: folder})
  const script = join(folder, 'lesson.py')
  writeFileSync(script, readFileSync(join(root, 'examples/lesson.py')), {flag: 'wx'})
  const lesson = (input, lang) => execFileSync(python, ['-I', '-S', '-B', script, '--lang', lang, '--html'],
    {cwd: folder, input, encoding: 'utf8'})
  for (const lang of ['fr', 'en']) {
    const page = lesson(raw, lang)
    assert.equal(page, lesson(py, lang))
    assert.ok(page.includes('BLOCK · gap_budget + stress_budget'))
    assert.ok(page.includes(lang === 'fr' ? '1,13 EUR' : '1.13 EUR'))
  }
})

test('reference portable calculation matches Python',()=>compare(tape,reference))
test('parity for custom plans and altered fees',()=>{
  for (const [i,block] of [1,3,7,78].entries()) {
    const plan=data('input/plan.json')
    plan.profile.block=block
    plan.profile.limits.quantity=i+2
    plan.profile.costs.slippage_bps=i*2
    plan.profile.costs.tax_cap_base=i+1
    if(i===1) Object.assign(plan.profile.costs,{exit_per_base:1.123, spread_bps:12})
    if(i===2) plan.levels={entry:101.5,stop:99.5,target:103}
    writeFileSync(join(folder,'changed.json'),JSON.stringify(plan))
    run('test','--plan','changed.json','--bars','input/bars.csv','--tape','--out','changed'+i,
        '--seed',String(i*17),'--paths','301','--validation','0')
    compare(data('changed'+i+'/bars.json'),data('changed'+i+'/report.json'))
  }
})
test('input and freshness validation',()=>{
  const bad=[
    a=>a.prior[0][0]=a.date, a=>a.prior[0][0]=a.prior[1][0], a=>a.current.push(1,1,1,1),
    a=>a.costs.base='USD', a=>a.prior[2][1][5]=NaN, a=>a.prior.length=7, a=>a.block=0,
    a=>a.clock[5]=a.clock[4], a=>a.until=a.at, a=>a.symbol='<script>', a=>a.levels=[102,101,103]
  ]
  for (const change of bad) { const t=structuredClone(tape);change(t);assert.throws(()=>validateTape(t)) }
  for(const qty of [NaN, 0, 0.1, -2, Infinity,1e9]) assert.throws(()=>replay(tape,{quantity:qty}))
})
test('public quote adapter rejects wrong type and identity',()=>{
  const doc = {chart:{result:[{meta:{symbol:'FICT',instrumentType:'ETF',dataGranularity:'5m'}}]}}
  assert.throws(()=>fromChart(doc,'FICT',{}))
  assert.throws(()=>fromChart(doc,'DIFFERENT',{}))
})
test('T06 public quote adapter respects closed bars, short days and New York clock',()=>{
  const q = {open:[],high:[],low:[],close:[],volume:[...tape.prior_volume.flat(),...tape.current_volume]}, timestamps=[]
  const dates = [...tape.prior,[tape.date,tape.current]]
  const format = new Intl.DateTimeFormat("en-US",{timeZone:"America/New_York",hour:"numeric",hourCycle:'h23'})
  for(const [d,b] of dates) {
    const midday=Date.parse(d+'T12:00:00Z')
    const offset=12-Number(format.format(new Date(midday)))
    const first=Date.parse(d+'T09:30:00Z')/1000+offset*3600
    for(let i=0;i<b.length;i+=4) {
      timestamps.push(first+i*75)
      ;['open','high','low','close'].forEach((name,j)=>q[name].push(b[i+j]))
    }
  }
  const m={symbol:'FICT',currency:'USD',exchangeTimezoneName:'America/New_York',instrumentType:'EQUITY',
           dataGranularity:'5m',regularMarketTime:timestamps.at(-1)+300}
  const doc={chart:{result:[{meta:m,timestamp:timestamps,indicators:{quote:[q]}}]}}
  const settings={tick:tape.tick,costs:tape.costs}
  const atCut=fromChart(doc,'FICT',settings,m.regularMarketTime)
  assert.equal(atCut.timing,'at_cut')
  assert.equal(atCut.provenance.prices,'unknown')
  compare(atCut,reference)
  assert.throws(()=>fromChart(doc,'FICT',settings,m.regularMarketTime-1))
  assert.equal(fromChart(doc,'FICT',settings,m.regularMarketTime+300).timing,'stale')
  delete q.volume
  const absent=fromChart(doc,'FICT',{...settings,synthetic:true},m.regularMarketTime)
  assert.equal(absent.synthetic,true)
  assert.equal(absent.current_volume.at(-1),null)
  assert.equal(replay(absent,{paths:100}).execution.assumed,0)
  const start=timestamps.at(-9)
  m.currentTradingPeriod={regular:{start,end:start+210*60}}
  assert.throws(()=>fromChart(doc,'FICT',settings,m.regularMarketTime),/raccourcie/)
  const early={...settings,until:'12:55'}
  assert.equal(fromChart(doc,'FICT',early,m.regularMarketTime).until,'12:55')
  assert.throws(()=>fromChart(doc,'FICT',{...early,early:{[tape.date]:'12:30'}},m.regularMarketTime))
  m.currentTradingPeriod.regular.start+=300
  assert.throws(()=>fromChart(doc,'FICT',early,m.regularMarketTime),/Ouverture/)
})


const book=JSON.parse(readFileSync(join(root,'.agents/skills/trade-replay/assets/fee-book.json'),'utf8'))
const otherEngine=JSON.parse(execFileSync(python,['-B','-c',`
import sys,json
sys.path.insert(0,sys.argv[1])
from pricing import catalogue,apply_equity,spot
from economics import Costs,Limits
values={}
for row in catalogue()["equity"]:
    k=row["id"]
    q=row["quote"]
    costs=apply_equity(Costs(q,q,1,0,0,35,1600,0,2),k)
    values[k]=Limits(2e5,1000,1e4,1e4,1e4,10).check((123.5,120.1,130),costs,.01)
for row in catalogue()["spot"]:
    k=row["id"]
    values[k]=spot(k,(row["quotes"]or["USD"])[0],"0.0025","63000","64447",".01","maker","taker",extra=".02",slip=3)
print(json.dumps(values))
`,join(root,'.agents/skills/trade-replay/scripts')],{cwd:folder,maxBuffer:4000000}))
test('every broker commission matches the Python engine',()=>{
  for (const row of book.equity) {
    const base={quote:row.quote,base:row.quote,per_base:1,commission_bps:0,minimum_quote:0,
              tax_bps:35,tax_cap_base:1600,fx_bps:0,slippage_bps:2}
    const result=pricePlan(withTariff(base,row,0),[123.5,120.1,130],10,.01)
    const expected=otherEngine[row.id]
    for(const k of Object.keys(result)){
      if (k==="target_fees") {
        for(const [sub,v] of Object.entries(result[k]))assert.ok(Math.abs(v-expected[k][sub])<1.1e-6,row.id+"/"+sub)
      }else assert.ok(Math.abs(result[k]-expected[k])<1.1e-6,row.id+"/"+k)
    }
  }
})
test('budget and sensitivity parity on both sides of the gap cap',()=>{
  const plan=JSON.parse(readFileSync(join(root,'.agents/skills/trade-replay/assets/price-check.json'),'utf8'))
  for (const [spread,rate,capacity] of [[0,null,3],[8,1.12811325,2],[5,1.09,0]]) {
    const {costs,limits}=plan.profile
    costs.spread_bps=spread
    costs.exit_per_base=rate
    limits.committed_risk=10
    limits.max_fill_quantity=capacity
    writeFileSync(join(folder,'budget.json'),JSON.stringify(plan))
    const output=JSON.parse(run('cost','--plan','budget.json','--quantities','1','2','3'))
    for (const expected of output.cases) {
      const actual=pricePlan(costs,[364.18,358.32,370.04],expected.quantity,.01,limits)
      for (const [k,v] of Object.entries(actual)) assert.deepEqual(v,expected[k],k)
    }
  }
})

test('cash exactly on the last allowed unit is not rounded down',()=>{
  const c={quote:'EUR',base:'EUR',per_base:1,commission_bps:0,minimum_quote:0,
    tax_bps:0,tax_cap_base:0,fx_bps:0,slippage_bps:0}
  const limits={cash:.3,reserve:0,max_investment:.3,risk:1,daily_remaining:1}
  assert.equal(pricePlan(c,[.1,.09,.2],3,.01,limits).affordable_with_risk,3)
  assert.equal(pricePlan(c,[.1,.09,.2],3,.01,{...limits,cash:.299}).affordable_with_risk,2)
})

test('unverified liquidity is not a fill and budgets are not taken from a tape',()=>{
  const limits={cash:1000,reserve:100,max_investment:900,daily_remaining:50,risk:30,max_fill_quantity:0}
  assert.equal(replay(tape).sizing.blocks,undefined)
  const result=replay(tape,{limits})
  assert.ok(result.sizing.blocks.includes('liquidity'))
  assert.equal(result.sizing.affordable_with_risk,0)
  assert.throws(()=>replay(tape,{limits:{...limits,committed_risk:-1}}))
  for (const invalid of [{spread_bps:NaN},{spread_bps:-1},{exit_per_base:0},{exit_per_base:Infinity}])
    assert.throws(()=>pricePlan({...tape.costs,...invalid},[10,9,11],1,.01))
})

test('every cash spot fee and break-even matches decimal reference',()=>{
  for (const row of book.spot){
    const value=spotPlan({quantity:"0.0025",entry:63000,exit:64447,tick:".01",buyBps:row.maker,sellBps:row.taker,slipBps:3,extra:".02"})
    for(const [k,v] of Object.entries(value))assert.ok(Math.abs(v-Number(otherEngine[row.id][k]))<1e-8,row.id+'/'+k)
  }
})
test('tiny nominal amounts, grid validation and hostile tariffs',()=>{
  const plan={entry:1e-8,exit:2e-8,quantity:.1,tick:1e-8,buyBps:1,sellBps:2}
  assert.equal(spotPlan(plan).break_even,2e-8)
  for(const x of [{tick:.3},{entry:-4},{quantity:NaN},{slipBps:2000},{entry:'bad'}])assert.throws(()=>spotPlan({...plan,...x}))
  const c=tape.costs
  for(const x of [{brackets:null},{tariff:'<tag>'},{maximum_bps:2000},{sell_bps:-15},{brackets:[[50,1,0]]}]){
    assert.throws(()=>pricePlan({...c,...x},[9,8,11],5,.01))
  }
})

const euros={base:'EUR',quote:'EUR',per_base:1,commission_bps:0,minimum_quote:0,
  tax_bps:0,tax_cap_base:0,fx_bps:0,slippage_bps:0}
const budgets={cash:2200,reserve:0,max_investment:1200,risk:85,daily_remaining:170}

test('R08 portable results retain source vetoes and separate local budget checks',()=>{
  assert.equal(tape.schema,'trade-bars/4')
  assert.deepEqual(tape.source_decision.blocks,['loss_limit','stress_budget','negative_net'])
  const result=replay(tape,{paths:100,quantity:5})
  assert.equal(result.schema,'trade-scenario/6')
  assert.equal(result.scope,'portable_only')
  assert.equal(result.mode,'variant')
  assert.equal(result.eligible,false)
  assert.equal(result.full_verdict_available,false)
  assert.equal(result.state,'BLOCK')
  assert.equal(result.sizing.blocks,undefined)
  assert.ok(result.local_blocks.includes('negative_net'))
  assert.ok(result.source_blocks.includes('loss_limit'))
  assert.equal(result.budget_checked,false)
  assert.match(result.notice,/incomplet/i)
  assert.equal(replay(tape).mode,'unverified')
})

function upwardTape(){
  const x=structuredClone(tape), k=x.clock.indexOf(x.at)
  x.costs={...euros,base:'USD',quote:'USD'}
  x.source_decision=null
  x.levels=[101.5,100,103]
  for(const [,b] of x.prior)
    b.splice(4*k,8,101.5,101.5,101.5,101.5, 101.5,104,101,103)
  x.current_volume[k]=100
  return x
}

test('R08 check volume, simulation and target locally even without a source or budget',()=>{
  const x=upwardTape(), options={quantity:1,paths:100}
  let local=replay(x,options)
  assert.equal(local.state,'REVIEW')
  assert.equal(local.mode,'standalone')
  assert.equal(local.eligible,false)
  assert.equal(local.source_blocks,null)
  for(const [volume,state] of [[0,'BLOCK'],[.5,'BLOCK'],[null,'REVIEW']]){
    x.current_volume[x.clock.indexOf(x.at)]=volume
    local=replay(x,options)
    assert.equal(local.state,state)
    assert.equal(local.local_blocks.includes('entry_volume'),state==='BLOCK')
  }
  x.current_volume[x.clock.indexOf(x.at)]=10
  local=replay(x,{...options,costs:{...x.costs,minimum_quote:3}})
  assert.ok(local.local_blocks.includes('costs_exceed_target'))
  assert.ok(local.local_blocks.includes('negative_net'))
  assert.equal(local.eligible,false)
})

test('R08 private capital and source halt stay distinct even on a favorable variant',()=>{
  const x=upwardTape(), cfg={quantity:1,paths:100}
  const low=replay(x,{...cfg,limits:{...budgets,capital_base:50}})
  assert.equal(low.state,'BLOCK')
  assert.equal(low.sizing.cash_shortfall,51.5)
  assert.equal(low.sizing.affordable_under_stress,0)
  assert.ok(low.local_blocks.includes('cash'))
  assert.throws(()=>replay(x,{...cfg,limits:{...budgets,capital_base:-1}}))
  x.source_decision={blocks:['halt','funding_limit'],seed:19,paths:100}
  const checked=replay(x,{...cfg,limits:budgets})
  assert.deepEqual(checked.local_blocks,[])
  assert.deepEqual(checked.blocks,['halt','funding_limit'])
  assert.equal(checked.mode,'variant')
  assert.equal(checked.state,'BLOCK')
  assert.equal(checked.budget_checked,true)
  assert.equal(checked.full_verdict_available,false)
  assert.equal(checked.eligible,false)
})

test('R08 reject embedded balances and invented reasons, read legacy tapes as incomplete',()=>{
  for(const extra of [{limits:budgets},{cash:12},{state:'PAPER'},{source_decision:undefined},
      {source_decision:{...tape.source_decision,cash:10}},
      {source_decision:{...tape.source_decision,blocks:['PAPER']}},
      {source_decision:{...tape.source_decision,blocks:['halt','halt']}},
      {source_decision:{...tape.source_decision,blocks:['https://example.invalid']}}])
    assert.throws(()=>replay({...tape,...extra}))
  const legacy=upwardTape()
  legacy.schema='trade-bars/3'
  delete legacy.source_decision
  const x=replay(legacy,{paths:100})
  assert.equal(x.mode,'standalone')
  assert.equal(x.source_blocks,null)
  assert.equal(x.eligible,false)
  assert.equal(x.full_verdict_available,false)
})

test('R01 reserve a negative sale credit without changing the purchase ceiling',()=>{
  const fees={...euros,minimum_quote:2}, levels=[10,1,15]
  const limits={...budgets,cash:12.03,max_investment:12.025,risk:20}
  const x=pricePlan(fees,levels,1,.01,limits)
  assert.ok(x.blocks.includes('cash'))
  assert.equal(x.entry_cost,12)
  assert.equal(x.exit_debit,1.05)
  assert.equal(x.cash_required,13.05)
  assert.equal(x.cash_shortfall,1.02)
  assert.equal(x.budget_stress.round_trip_slip.cash_shortfall,1.047375)
  assert.equal(x.affordable_under_stress,0)
  const exact=pricePlan(fees,levels,1,.01,{...limits,cash:13.077375})
  assert.deepEqual(exact.blocks,[])
  assert.equal(exact.affordable_under_stress,1)
  const tiny=pricePlan({...fees,minimum_quote:.95000002},levels,1,.01,budgets)
  assert.ok(Math.abs(tiny.exit_debit-2e-8)<1e-14)
})

test('R02 compare credits at each exchange rate including negative amounts and tiers',()=>{
  const fees={...euros,quote:'USD',minimum_quote:2,exit_per_base:.95}
  const limits={...budgets,cash:100,risk:13.09}
  const x=pricePlan(fees,[10,1,15],1,.01,limits)
  assert.ok(x.blocks.includes('gap_budget'))
  assert.equal(x.guard_loss,13.105263)
  assert.equal(x.budget_exit_per_base,.95)
  assert.equal(x.budget_stress.round_trip_slip.guard_loss,13.132763)
  assert.equal(x.budget_stress.round_trip_slip.cash_required,13.132763)
  assert.equal(x.affordable_under_stress,0)
  const stepped={...fees,minimum_quote:0,brackets:[[.97,0,0],[100,2,0]]}
  const tier=pricePlan(stepped,[10,1,15],1,.01,limits)
  assert.equal(tier.guard_price,.98)
  assert.equal(tier.gap_5_loss,11.05)
  assert.equal(tier.guard_loss,13.073684)
  const edge=pricePlan({...fees,minimum_quote:19,exit_per_base:.1},[10,9,60],1,.01,
                        {...budgets,cash:50,max_investment:50,risk:50,daily_remaining:50})
  assert.ok(edge.blocks.includes('cash'))
  assert.equal(edge.affordable_under_stress,3)
})

test('R02 verify 210 independent debit, credit and stress boundaries',()=>{
  for (const rate of [.70,.80,.90,.95,.99,1,1.10]) {
    for (const fee of [0,1,2,3,5,8]) {
      for (const stop of [1,2,4,6,8]) {
        const fees={...euros,quote:'USD',minimum_quote:fee,exit_per_base:rate}
        const debit=10.025+fee, proceeds=.95*stop*.9975-fee
        const loss=debit-Math.min(proceeds,proceeds/rate,proceeds/(rate*1.0025))
        const x=pricePlan(fees,[10,stop,40],1,.01,{...budgets,risk:loss-.000001,max_fill_quantity:5})
        const rows=[x,...Object.values(x.budget_stress)]
        assert.ok(Math.abs(Math.max(...rows.map(r=>r.guard_loss))-loss)<.00000051)
        assert.ok(Math.abs(Math.max(...rows.map(r=>r.cash_required))-Math.max(debit,loss))<.00000051)
        assert.ok(x.blocks.length>0)
      }
    }
  }
})

test('T01 exact prices, one tick either side, intact and resampled',()=>{
  const flat=[130,130,130,130]
  for(const [low,high,t,expected] of [
      [127.54,130,133,-24.60],[127.55,130,133,30],
      [130,130.46,130.46,4.60],[130,130.45,130.46,-24.60]]) {
    const x=structuredClone(tape)
    x.costs=euros; x.quote='EUR'; x.price_unit='EUR'; x.timezone='Europe/Paris'
    x.clock=['09:35','09:40','09:45','09:50','09:55','10:00']
    x.at='09:40'; x.until='10:00'; x.current=[...flat,...flat]
    x.levels=[130,127.54,t]; x.opening_bars=1
    const next=t===133?[130,134,130,133]:[130,130,127,129]
    x.prior=x.prior.slice(0,15).map(([d])=>[d,[...x.current,130,high,low,130,...next,...flat,...flat]])
    x.current_volume=[100,100]; x.prior_volume=x.prior.map(()=>Array(6).fill(100))
    x.last_closed=x.at
    const r=replay(x,{quantity:10})
    assert.equal(r.sim.mean_net,expected); assert.equal(r.intact.mean_net,expected)
  }
})
test('T01 consecutive single-bar blocks preserve the original scale',()=>{
  const bar=[130,130,130,130], stop=[130,130,127.54,130], target=[130,133,130,130]
  for (const [seed,scale,first] of [[220,1,stop],[67,1.73,target],[117,1.73,stop]]){
    const x=structuredClone(tape)
    x.costs=euros; x.quote='EUR'; x.price_unit='EUR'; x.opening_bars=1
    x.at=x.last_closed=x.clock[1]; x.until=x.clock.at(-1); x.current=[...bar,...bar]
    x.levels=[130,127.54,133]; x.block=1
    x.current_volume=[100,100]
    const buf=[...x.current]
    let state=seed
    for(let i=0;i<74;i++){
      state=state*48271%2147483647
      const p=(12800+state%401)/100
      buf.push(p,p,p,p)
    }
    buf.push(...first,...(first===stop?target:stop))
    x.prior=x.prior.map(([d])=>[d,buf.map(p=>p/scale)])
    const r=replay(x,{paths:100,quantity:10})
    assert.equal(r.intact.mean_net,first===stop?-24.6:30)
    assert.equal(r.sim.mean_net,r.intact.mean_net)
  }
})
test('T02 unknown tax and risk fields must never quietly become zero',()=>{
  const calc=c=>pricePlan(c,[100,99,100.2],100,.01)
  assert.throws(()=>calc({...euros,sell_levy_bp:50}),/sell_levy_bp/)
  assert.equal(calc({...euros,sell_levy_bps:50}).target_net,-30.10)
  assert.equal(calc({...euros,sell_levy_bps:0}).target_net,20)
  for(const bad of [{quote:'usd'},{quote:'US'},{quote:undefined},{per_base:"1"},{tax_bps:NaN}])
    assert.throws(()=>calc({...euros,...bad}))
  assert.throws(()=>pricePlan(euros,[100,99,102],2,.01,{...budgets,commited_risk:10}),/commited_risk/)
  assert.throws(()=>replay(tape,{quantiy:20}),/quantiy/)
  assert.throws(()=>replay(tape,{quantity:null}),/quantity/)
  assert.throws(()=>calc({...euros,spread_bps:NaN}),/spread_bps/)
  assert.throws(()=>pricePlan(euros,[100,99,102],2,.01,{...budgets,committed_risk:'0'}),/committed_risk/)
})
test('T03 check named terms against trusted local catalogue, including portable input',()=>{
  const row=book.equity.find(x=>x.id==='SAXO-BE-NASDAQ-BRONZE')
  const good=withTariff(tape.costs,row,25)
  const reference=pricePlan({...good,per_base:1.1253,slippage_bps:0},[364.18,358.32,370.04],1,.01,budgets)
  assert.equal(reference.target_net,-.4846)
  assert.equal(reference.break_even_limit,370.59)
  assert.ok(reference.blocks.includes('costs_exceed_target'))
  const bad={...good,minimum_quote:0,commission_bps:0}
  assert.throws(()=>pricePlan(bad,[364.18,358.32,370.04],1,.01))
  assert.throws(()=>validateTape({...tape,costs:bad}))
  assert.throws(()=>withTariff(tape.costs,{...row,fee:{minimum_quote:0,commission_bps:0}},25))
  assert.throws(()=>pricePlan({...good,tariff:'UNLISTED'},[100,99,101],1,.01))
  assert.doesNotThrow(()=>pricePlan({...good,fx_bps:0,buy_levy_bps:20},[100,99,101],1,.01))
})
test('T1 an expiry above the stop can cross a worse fee band than a gap',()=>{
  const c={...euros,brackets:[[100,0,0],[300,25,0]]}
  const x=pricePlan(c,[99,98,130],1,.01,{...budgets,risk:10,daily_remaining:10})
  assert.equal(x.gap_5_net,-5.9)
  assert.equal(x.target_net,6)
  assert.equal(x.guard_exit,'time')
  assert.equal(x.break_even_market,99)
  assert.equal(x.break_even_after_time,124)
  assert.equal(x.guard_overshoot,13.99)
  assert.equal(x.gap_overshoot,0)
  assert.equal(x.gap_guard_loss,5.9)
  assert.equal(x.guard_price,100.01)
  assert.equal(x.guard_loss,23.99)
  assert.deepEqual(x.base_blocks,['time_budget','daily_time_budget'])
  assert.equal(x.budget_stress.round_trip_slip.guard_price,100.26)
  assert.equal(x.budget_stress.round_trip_slip.guard_loss,24.23815)
})
test('T1 a time band is excluded at the target, and independent size checks cover holes',()=>{
  const c={...euros,brackets:[[35,0,0],[200,36,0]]}
  const limits={...budgets,risk:11.2,daily_remaining:11.2,max_fill_quantity:5}
  for(const qty of [4,5]){
    const x=pricePlan(c,[3,2,20],qty,1,limits)
    assert.equal(x.blocks.length===0,qty===5)
    assert.equal(x.affordable_with_risk,5)
    assert.equal(x.affordable_under_stress,5)
  }
  const jump={...euros,brackets:[[100,0,0],[500,140,0]]}
  const atTarget=pricePlan(jump,[99,98,100.01],1,.01,limits)
  assert.equal(atTarget.guard_exit,'gap')
  assert.equal(atTarget.break_even_after_time,undefined)
  assert.equal(pricePlan(jump,[99,98,239],1,.01,limits).break_even_after_time,null)
  assert.deepEqual(atTarget.base_blocks,['costs_exceed_target'])
  const x=pricePlan(jump,[99,98,260],1,.01,{...limits,cash:120})
  assert.equal(x.guard_exit,'time')
  assert.equal(x.cash_required,138.99)
  assert.equal(x.cash_shortfall,18.99)
})
test('T04 interior break in commission schedule changes both budget and capacity',()=>{
  const row=book.equity.find(x=>x.id==='BOLERO-DE')
  const x=pricePlan(withTariff(euros,row,0),[1060,1052.63,1100],1,.01,budgets)
  assert.equal(x.guard_loss,89.99);assert.equal(x.guard_price,1000.01)
  assert.equal(x.affordable_with_risk,0);assert.deepEqual(x.base_blocks,['gap_budget'])
  assert.deepEqual(x.blocks,['gap_budget','stress_budget'])
  const capacity=pricePlan(withTariff(euros,row,0),[106,105.26,110],10,.01,budgets)
  assert.equal(capacity.affordable_with_risk,9)
  assert.equal(capacity.guard_loss,89.9)
  const c={...euros,brackets:[[95,0,0],[500,10,0]],slippage_bps:15,spread_bps:20}
  const y=pricePlan(c,[100,99,125],1,.01,{...budgets,risk:24})
  assert.equal(y.guard_loss,25.2481);assert.equal(y.guard_price,95.24)
})
test('T04 all internal commission steps match exhaustive decimal reference',()=>{
  const cases=JSON.parse(execFileSync(python,['-B','-c',`
import sys, json
sys.path.insert(0,sys.argv[1])
from test_p0 import fee_break_examples
print(json.dumps(list(fee_break_examples())))
`,join(root,'tests')],{cwd:folder}))
  assert.equal(cases.length,514)
  for (const [name,q,stop,slip,spread,loss,at] of cases){
    const row=book.equity.find(x=>x.id===name)
    const base={...euros,quote:row.quote,base:row.quote,slippage_bps:slip,spread_bps:spread}
    const limits={cash:500000,reserve:0,max_investment:500000,risk:loss-.00001,daily_remaining:loss+.01}
    const prices=[(stop*10+1)/10,stop,(stop*10+2)/10]
    const x=pricePlan(withTariff(base,row,0),prices,q,.1,limits)
    assert.ok(Math.abs(x.guard_loss-loss)<1e-6,name)
    assert.equal(x.guard_price,at,name)
    assert.ok(x.blocks.includes('gap_budget') && !x.blocks.includes('daily_gap_budget'),name)
    assert.ok(x.affordable_with_risk<q,name)
  }
})
test('T05 a fictional source is preserved or rejected on conflicting flags',()=>{
  const r=replay(tape,{paths:100})
  assert.deepEqual(r.provenance,{prices:'synthetic',assumptions:'synthetic'})
  assert.equal(r.synthetic,true)
  assert.throws(()=>validateTape({...tape,synthetic:false}))
})
test('R11 unknown volume capacity is kept out of supported paper results',()=>{
  const x = upwardTape(), params = {paths:100, quantity:1}
  const missing = replay(x,params)
  assert.equal(missing.intact.counts.target,60)
  assert.equal(missing.execution.capacity,'unknown')
  assert.equal(missing.execution.assumed,0)
  assert.equal(missing.execution.mean_net,null)
  assert.equal(missing.execution.unconfirmed,60)
  assert.equal(missing.execution.volume_only.assumed,60)
  assert.equal(missing.execution.volume_only.mean_net,1.5)
  for(const cap of [0,1,100]){
    const fixed=replay(x,{...params,limits:{...budgets,max_fill_quantity:cap}})
    assert.equal(fixed.execution.assumed,cap ? 60 : 0)
    assert.equal(fixed.execution.mean_net,cap ? 1.5 : null)
    assert.equal(fixed.eligible,false)
  }
})

test('T07 an unfilled limit leaves the stop active, even in the same bar',()=>{
  const x=structuredClone(tape), k=x.clock.indexOf(x.at)
  x.levels=[101.5,100,103]
  x.costs={...euros,base:'USD',quote:'USD'}
  x.prior.forEach(([,b],d)=>{
    b.splice(4*k,12,101.5,101.5,101.5,101.5, 101.5,104,101,103, 99,99.5,98,99)
    x.prior_volume[d].splice(k+1,2,0,100)
  })
  const runCase=opts=>replay(x,{paths:100,quantity:1,...opts})
  const r=runCase()
  assert.equal(r.price_model_only,true)
  assert.equal(r.intact.mean_net,1.5)
  assert.equal(r.execution.missed_target,60)
  assert.equal(r.execution.volume_only.counts.stop,60)
  assert.equal(r.execution.volume_only.mean_net,-2.5)
  assert.equal(r.execution.volume_only.positive_net,0)
  assert.equal(r.execution.mean_net,null)
  const confirmed=runCase({limits:{...budgets,max_fill_quantity:1}})
  assert.equal(confirmed.execution.assumed,0)
  assert.deepEqual(confirmed.execution.volume_only,r.execution.volume_only)
  assert.equal(runCase({limits:{...budgets,max_fill_quantity:0}}).execution.assumed,0)
  for(const [,b] of x.prior) b.splice(4*k+4,4,103,104,99,102)
  assert.equal(runCase().execution.unconfirmed,60)
  assert.equal(runCase().execution.mean_net,null)
  x.current_volume[k]=null
  assert.equal(runCase().execution.entry_volume_state,'missing')
  assert.equal(runCase().execution.assumed,0)
})
test('P0.08 incompatible or incomplete tapes require a new calculation',()=>{
  for(const change of [
    {schema:'trade-bars/1'}, {schema:'trade-bars/2'}, {provenance:null}, {current_volume:undefined},
    {prior_volume:[]}, {last_closed:'09:35'}, {timing:'live'}
  ]) assert.throws(()=>replay({...tape,...change}))
})

test('P1 T08 cash, FX, daily budget and entry or two-sided execution drag',()=>{
  const limits={cash:1001,reserve:0,max_investment:1100,risk:60,daily_remaining:60}
  const x=pricePlan({...euros,quote:'USD'},[100,99,102],10,.01,limits)
  assert.deepEqual(x.base_blocks,[])
  assert.deepEqual(x.blocks,['stress_budget'])
  assert.equal(x.affordable_under_stress,8)
  const rows=x.budget_stress
  assert.equal(rows.entry_slip.entry_cost,1002.5)
  assert.equal(rows.entry_slip.cash_shortfall,1.5)
  assert.equal(rows.entry_slip.guard_loss,62)
  assert.equal(rows.entry_slip.daily_gap_overshoot,2)
  assert.equal(rows.fx.guard_loss,61.845387)
  assert.equal(rows.round_trip_slip.guard_loss,64.35125)
  assert.equal(rows.round_trip_slip_fx.guard_loss,66.690773)
  assert.equal(rows.entry_slip_fx.guard_loss,64.345387)
  const unpriced=pricePlan({...euros,brackets:[[1001,0,0]]},[100,99,100.1],10,.01,limits)
  assert.ok(unpriced.blocks.includes('stress_unpriced'))
  assert.equal(unpriced.budget_stress.entry_slip.guard_loss,null)
})
test('P1 T09 daily excesses do not disappear behind rounding',()=>{
  const x=pricePlan(euros,[100,99,102],10,.01,{...budgets,risk:59.5,daily_remaining:59.4999998})
  assert.equal(x.gap_overshoot,0)
  assert.ok(x.daily_gap_overshoot>0)
  assert.deepEqual(x.base_blocks,['daily_gap_budget'])
  const eq=pricePlan(euros,[9.21,9.20,9.26],1,.01,{...budgets,risk:.47,daily_remaining:.47})
  assert.deepEqual(eq.base_blocks,[])
  assert.equal(eq.affordable_with_risk,1)
  const small=pricePlan(euros,[9.21,9.20,9.26],1,.01,{...budgets,risk:.47-2e-10,daily_remaining:.47})
  assert.deepEqual(small.base_blocks,['gap_budget'])
})

test('P1 portable replay keeps conditional assumptions and checks units and missing dates',()=>{
  assert.throws(()=>validateTape({...tape,price_unit:'GBp'}))
  assert.throws(()=>validateTape({...tape,basis_status:'documented'}))
  assert.throws(()=>pricePlan({...euros,quote:'GBX'},[100,99,102],1,.01))
  const x=structuredClone(tape)
  x.prior[0][0]='2018-01-02'
  const result=replay(x,{paths:100})
  assert.equal(result.coverage.calendar_status,'unknown')
  assert.ok(result.coverage.missing_sessions>1000)
  assert.equal(result.basis_status,'conditional')
  assert.equal(result.state,'BLOCK')
  assert.deepEqual(result.source_blocks,tape.source_decision.blocks)
  assert.ok(result.blocks.includes('negative_net'))
  assert.equal(result.eligible,false)
  assert.equal(replay(tape,{paths:100,limits:{...budgets,cash:0}}).state,'BLOCK')
})

test('P1 T09 paired equality and subcent overrun on 9,899 prices',()=>{
  for(let i=101;i<10000;i++){
    const loss=(i+1-Math.floor(i*95/100))/100
    const x=pricePlan(euros,[(i+1)/100,i/100,(i+6)/100],1,.01,
      {...budgets,risk:loss,daily_remaining:loss-2e-10})
    assert.deepEqual(x.base_blocks,['daily_gap_budget'],String(i))
    assert.ok(x.daily_gap_overshoot>=1.99e-10 && x.daily_gap_overshoot<=2.01e-10)
  }
})


// Cash only. Use exact strings for sub-cent residuals and first admissible prices.
const smallSpot = {quantity:1, entry:100, exit:110, tick:'.01', buyBps:100, sellBps:100,
  buyFeeAsset:'base', sellFeeAsset:'quote', buyRole:'taker', sellRole:'taker', quantityStep:'.1'}
test('fractional spot reserves inventory and reconciles cash exactly', async ()=>{
  const {spotExact} = await import('../.agents/skills/trade-replay/scripts/replay.mjs')
  const x = spotExact(smallSpot)
  for(const [k,v] of Object.entries({available_quantity:'0.99',sell_quantity:'0.9',remaining_quantity:'0.09',
    remaining_value:'9.9',buy_fee:'0.01',sell_fee:'0.99',gross:'10',friction:'11.99',net:'-1.99',break_even:'112.24'}))
    assert.equal(x[k],v,k)
  assert.equal(spotPlan(smallSpot).net,-1.99)
  assert.equal(spotExact({...smallSpot,sellFeeAsset:'base',quantityStep:'.001'}).sell_quantity,'0.98')
  assert.equal(spotExact({...smallSpot,quantityStep:'1e-18',tick:'1e-18',buyBps:'1e-18'}).remaining_quantity,
    '0.0000000000000000009999')
  assert.equal(spotExact({...smallSpot,buyFeeAsset:'quote',buyBps:-100,sellBps:-100,
    buyRole:'maker',sellRole:'maker',minNotional:'99.99'}).break_even,'99.99')
})
test('R15 preserves a one-step change in inventory across fee-review and spotExact', async ()=>{
  const {spotExact} = await import('../.agents/skills/trade-replay/scripts/replay.mjs')
  const book=JSON.parse(readFileSync(join(root,'.agents/skills/trade-replay/assets/fee-book.json'),'utf8'))
  const tariff=book.spot.find(row=>row.id==='BINANCE-1')
  const rate='10.0000000000000001'
  tariff.maker=rate
  writeFileSync(join(folder,'candidate.json'),JSON.stringify(book),{flag:'wx'})
  const scenario={tariff:tariff.id,quote:'USDT',quantity:1,entry:1000,exit:'1002.5',tick:'.01',
    buy:'maker',sell:'taker',buy_fee_asset:'base',quantity_step:'.001'}
  writeFileSync(join(folder,'checks.json'),JSON.stringify([scenario]),{flag:'wx'})
  const trial=JSON.parse(run('fee-review','--as-of','2026-12-21','--candidate','candidate.json','--cases','checks.json'))
  assert.equal(trial.activated,false)
  assert.deepEqual(trial.affected,[tariff.id])
  const [row]=trial.replays
  assert.equal(row.sign_changed,true)
  for(const [side,buyBps,sold] of [['before','10','0.999'],['after',rate,'0.998']]){
    const exact=spotExact({quantity:1,entry:1000,exit:'1002.5',tick:'.01',quantityStep:'.001',
      buyFeeAsset:'base',buyRole:'maker',sellRole:'taker',buyBps,sellBps:'10'})
    assert.equal(exact.sell_quantity,sold)
    for(const [name,value] of Object.entries(row[side]))assert.equal(value,exact[name],name)
  }
  assert.equal(row.after.net,'-0.505495')
  assert.equal(row.after.net_with_marked_residual,'0.497004999999999989975')
})
test('fractional spot refuses unsupported precision, role, fee asset and unfillable minimums', ()=>{
  for(const extra of ["1.0000000000000000001","1e-19",".1234567890123456789","NaN","Infinity",false,
    " 1","1_0","100000000000000.000000000000000001",[1]])assert.throws(()=>spotPlan({...smallSpot,extra}))
  for(const update of [{quantityStep:undefined},{quantityStep:'.3'},{quantityStep:1},{minQuantity:1},
    {minNotional:99.01},{minNotional:101,exit:200},{minNotional:99,slipBps:1},{buyBps:-1},
    {buyFeeAsset:'token'},{sellRole:'unknown'},{leverage:2}])assert.throws(()=>spotPlan({...smallSpot,...update}))
})

const signCases = () => JSON.parse(execFileSync(python,['-B','-c',`
import json, sys
sys.path.insert(0,sys.argv[1])
from test_lot5 import sign_cases
print(json.dumps(list(sign_cases())))
`,join(root,'tests')],{cwd:folder}))

test('R23 count tiny wins, ties and losses before rounding across both engines',()=>{
  const examples=signCases()
  assert.equal(examples.length,8)
  for(const {fee,tape,expected} of examples){
    const result=replay(tape,{paths:100,quantity:1})
    for(const [section,values] of Object.entries(expected)){
      for(const [key,value] of Object.entries(values))
        assert.deepEqual(result[section][key],value,section+'/'+key+' fee='+fee)
    }
    const h=result.history
    assert.equal(h.n,15)
    assert.equal(h.positive_net+h.negative_net+h.zero_net,15)
    assert.equal(h.mean_net,fee===.005 ? .000001 : 0)
    if(fee===0) assert.equal(h.positive_net,15)
    if(fee===.75) assert.equal(h.zero_net,15)
    if(fee===1.5) assert.equal(h.negative_net,15)
  }
})

test('R23 volume and execution sign counts are separately reconciled',()=>{
  for(const {tape} of signCases()){
    const doc=replay(tape,{paths:100,limits:{...budgets,quantity:1,max_fill_quantity:5}})
    for(const section of [doc.execution,doc.execution.volume_only]){
      assert.equal(section.assumed,15)
      assert.equal(section.positive_net+section.zero_net+section.negative_net,section.assumed)
      for(const key of ['positive_net','negative_net','zero_net'])
        assert.equal(section[key],doc.intact[key])
    }
  }
})

test('R23 decimal reference matches both engines around both edges of the tie interval',()=>{
  const rows=JSON.parse(execFileSync(python,['-B','-c',`
import json, sys
sys.path.insert(0,sys.argv[1])
from test_lot5 import sign_sweep
print(json.dumps(list(sign_sweep())))
`,join(root,'tests')],{cwd:folder}))
  assert.equal(rows.length,142)
  for(const {tape,expected,python_count} of rows){
    const doc=replay(tape,{paths:100, quantity:1})
    assert.equal(python_count,15)
    assert.equal(doc.history[expected],15)
    assert.equal(doc.sim[expected],100)
    assert.equal(doc.intact[expected],15)
    assert.equal(doc.execution.volume_only[expected],15)
  }
})
