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
run('sample','--out',folder)
run('demo','--out',folder,'--tape')
const tape=data('bars.json'), reference=data('report.json')
test.after(()=>rmSync(folder,{recursive:true,force:true}))

function compare(x,doc) {
  const result=replay(x,{quantity:doc.sizing.quantity,paths:doc.sim.n,seed:doc.model.seed})
  assert.deepEqual(result.levels,[doc.levels.entry,doc.levels.stop,doc.levels.target])
  for (const section of ['sim','intact','sizing','history']) {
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

test('reference portable calculation matches Python',()=>compare(tape,reference))
test('parity for custom plans and altered fees',()=>{
  for (const [i,block] of [1,3,7,78].entries()) {
    const plan=data('plan.json')
    plan.profile.block=block
    plan.profile.limits.quantity=i+2
    plan.profile.costs.slippage_bps=i*2
    plan.profile.costs.tax_cap_base=i+1
    if(i===2) plan.levels={entry:101.5,stop:99.5,target:103}
    writeFileSync(join(folder,'changed.json'),JSON.stringify(plan))
    run('test','--plan','changed.json','--bars','bars.csv','--tape','--out','changed'+i,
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
test('public quote adapter respects closed bars and New York clock',()=>{
  const q = {open:[],high:[],low:[],close:[]}, timestamps=[]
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
  compare(fromChart(doc,'FICT',settings,m.regularMarketTime),reference)
  assert.throws(()=>fromChart(doc,'FICT',settings,m.regularMarketTime-1))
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
