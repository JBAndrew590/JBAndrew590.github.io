'use strict'
const byId = id => document.getElementById(id)
const fmt = n => n.toLocaleString('en-US')
const set = (id,text) => { byId(id).textContent = text }
function tag(name,text,css) {
  const node = document.createElement(name)
  if(text !== undefined) node.textContent = text
  if(css) node.className = css
  return node
}
function row(fields) {
  const tr=tag('tr')
  fields.forEach(f=>tr.append(tag('td',f)))
  return tr
}

const menu=byId('menu'),nav=byId('nav')
function toggleMenu(open){
  menu.setAttribute('aria-expanded',String(open))
  nav.classList.toggle('open',open)
}
menu.onclick=()=>{
  const open=menu.getAttribute('aria-expanded')!=='true'
  toggleMenu(open)
  if(open)nav.querySelector('a').focus({preventScroll:true})
}
nav.onclick=()=>toggleMenu(false)
document.addEventListener('keydown',e=>{
  if(e.key==='Escape' && nav.classList.contains('open')){toggleMenu(false);menu.focus()}
})

// Keep deep links and in-page navigation in sync, including keyboard navigation.
nav.addEventListener('focusout', e=>{
  if(!nav.contains(e.relatedTarget) && e.relatedTarget!==menu) toggleMenu(false)
})
document.addEventListener('click',e=>{
  if(!e.target.closest('header'))toggleMenu(false)
})
const navLinks = Array.from(nav.querySelectorAll('a'))
function markSection(){
  const current=navLinks.filter(link=>document.querySelector(link.hash).getBoundingClientRect().top<=150).pop()
  const last=window.scrollY+window.innerHeight>=document.documentElement.scrollHeight-3
  navLinks.forEach(link=>{
    if(last?link.hash==='#about':link===current)link.setAttribute('aria-current','location')
    else link.removeAttribute('aria-current')
  })
}
let framePending=false
window.addEventListener('scroll',()=>{
  if(!framePending){
    framePending=true
    requestAnimationFrame(()=>{markSection();framePending=false})
  }
},{passive:true})
window.addEventListener('load',markSection)
window.addEventListener('resize',markSection)

// Closed fixture set only. The Python ledger is the transactional implementation.
const [payment,refund]=window.fixture
const sibling={...payment,event_id:'P-2',order_id:'O-2',amount_idr:6299000,product:'Lumen'}
const failed={...payment,event_id:'P-3',order_id:'O-3',amount_idr:4899000,product:'Nova'}
let ledger,deliveries,replays,dead,batchRan,net,paymentCopies,refundCopies
function record(event) {
  let delta=0
  let status
  if(ledger.has(event.event_id) && ledger.get(event.event_id).amount_idr!==event.amount_idr){
    status='Conflict isolated'
  } else if(ledger.has(event.event_id)){
    replays++
    if(event.event_type==='payment') paymentCopies++
    else refundCopies++
    status='Replay ignored'
  } else if(event.event_type==='refund' && event.amount_idr>net){
    status='Over-refund rejected'
  } else {
    ledger.set(event.event_id,event)
    delta=event.event_type==='payment'?event.amount_idr:-event.amount_idr
    net+=delta
    status=event.event_type==='payment'?'Payment posted':'Refund posted'
  }
  const id='D-'+String(++deliveries).padStart(3,'0')
  byId('log').prepend(row([id,event.event_id,status,(delta>0?'+':'')+fmt(delta)]))
  if(byId('log').childElementCount>100) byId('log').lastChild.remove()
}
function render(note){
  set('arrivals',fmt(deliveries))
  set('accepted',fmt(ledger.size))
  set('replays',fmt(replays))
  set('pending',dead?1:0)
  set('total','Rp '+fmt(net))
  const naive=net+paymentCopies*payment.amount_idr-refundCopies*refund.amount_idr
  set('naive','Rp '+fmt(naive))
  const gap=naive-net
  set('difference',gap===0?'':(gap>0?'Overstated':'Understated')+' by Rp '+fmt(Math.abs(gap)))
  byId('naive').parentElement.classList.toggle('different',naive!==net)
  const refunded=ledger.has(refund.event_id)
  const replayed=paymentCopies>=2
  set('stepCopy',paymentCopies===0?'Replay twice':fmt(paymentCopies)+(paymentCopies===1?' replay':' replays'))
  set('stepRefund',refunded?'Refunded':'Refund')
  byId('stepCopy').classList.toggle('reached',replayed)
  byId('stepRefund').classList.toggle('reached',refunded)
  const done=refunded&&replayed
  const example=byId('example')
  example.firstChild.nodeValue=done?'Example complete':replayed||refunded||paymentCopies?'Finish example ':'Run full example '
  example.querySelector('svg').style.display=done?'none':''
  example.disabled=done
  set('logCount',deliveries>100?'Latest 100':String(deliveries))
  set('explain',note)
  set('refund',ledger.has(refund.event_id)?'Replay refund':'Send late refund')
  byId('recover').disabled=!dead
  byId('fail').disabled=batchRan
}
function reset(){
  ledger=new Map()
  byId('batchLog').replaceChildren()
  set('batchResult','')
  deliveries=replays=net=paymentCopies=refundCopies=0
  dead=batchRan=false
  byId('log').replaceChildren()
  byId('trail').open=false
  record(payment)
  render('P-1 was recorded once. Try sending the same payment again.')
}
// Complete just the missing steps. Never clear a visitor's existing audit trail.
byId('example').onclick=()=>{
  while(paymentCopies<2) record(payment)
  if(!ledger.has(refund.event_id)) record(refund)
  render('Duplicate payments added Rp 0. One refund removed Rp 500,000. The ledger now shows Rp '+fmt(net)+'.')
  byId('trail').open=true
  const outcome=byId('total')
  outcome.focus({preventScroll:true})
  if(outcome.getBoundingClientRect().bottom>window.innerHeight-125){
    outcome.scrollIntoView({block:'center'})
  }
}
byId('pay').onclick=()=>{
  record(payment)
  render('The delivery ID changed, but payment P-1 was already recorded. This replay added Rp 0.')
}
byId('refund').onclick=()=>{
  const seen=ledger.has(refund.event_id)
  record(refund)
  render(seen?'Refund R-1 was already applied. No second deduction.':'Refund R-1 reduced revenue by Rp 500,000. The July 1 sale remains in the ledger.')
}
byId('conflict').onclick=()=>{
  record({...payment,amount_idr:payment.amount_idr+1000})
  render('Conflict isolated. P-1 arrived with a different amount. The original sale stands.')
  byId('trail').open=true
}
byId('over').onclick=()=>{
  record({...refund,event_id:'R-2',amount_idr:payment.amount_idr+1})
  render('R-2 exceeds the remaining refundable amount. The ledger rejected it without changing net sales.')
  byId('trail').open=true
}
function traceBatch(event,mid,outcome){
  const log=byId('batchLog')
  log.append(tag('li','B-'+(log.childElementCount+1)+' · '+mid+' · '+event.event_id+' · '+outcome))
}
function batchSummary(note){
  render(note)
  const total=sibling.amount_idr+(dead?0:failed.amount_idr)
  set('batchResult','Batch net Rp '+fmt(total)+' · '+byId('batchLog').childElementCount+' attempts · '+(dead?1:2)+' accepted · '+(dead?1:0)+' pending. '+note)
}
byId('fail').onclick=()=>{
  if(batchRan)return
  batchRan=dead=true
  traceBatch(sibling,'msg-A','Posted')
  traceBatch(failed,'msg-B','Timeout')
  traceBatch(failed,'msg-B','Timeout')
  traceBatch(failed,'msg-B','Third timeout → dead-letter queue')
  batchSummary('Only msg-B failed. After three attempts it moved to the dead-letter queue. The shopper’s balance is separate.')
  byId('recover').focus({preventScroll:true})
}
byId('recover').onclick=()=>{
  if(!dead)return
  dead=false
  traceBatch(failed,'msg-C','Redriven and posted')
  batchSummary('After repair, P-3 posted once under a fresh message ID. P-2 was never retried.')
  byId('batchResult').focus({preventScroll:true})
}
byId('resetDemo').onclick=reset
reset()

const run=window.evidence, counts=run.statuses
for(const [id,n] of Object.entries({fastPayments:run.payments,fastReplays:counts.duplicate,fastRecovered:run.recovered,
    attemptCount:run.arrivals,factCount:counts.accepted,
    dupCount:counts.duplicate,rejectCount:counts.invalid+counts.conflict,
    gross:run.gross_idr,returned:run.refunds_idr,net:run.net_idr})){
  set(id,n==null?'Unavailable':fmt(n))
}
set('check',fmt(run.payments)+' paid orders and '+fmt(run.refunds)+' refunds. The generator, ledger balances, daily reports and purchase cohorts agree. Repeating the export added '+fmt(run.unchanged_export)+' rows.')
set('failures',fmt(run.failures.schema)+' missing currency fields, '+fmt(run.failures.amount_range)+' invalid amounts and '+fmt(run.failures.conflict)+' changed amounts under existing IDs were isolated. '+fmt(run.out_of_order)+' refunds arrived before their payment. The retry accepted '+fmt(run.recovered)+' after the payment arrived. Pending at the end: '+fmt(run.pending)+'.')
set('settings','Seed '+run.seed+' · '+fmt(run.config.batch)+' attempts per write batch · '+run.check_count+' validation rules · Python '+run.environment.python+' · SQLite '+run.environment.sqlite+' · PyArrow '+run.environment.pyarrow)
for(const d of run.daily){
  const cohort=run.cohorts.find(c=>c.day===d.day)
  byId('comparison').append(row([d.day,fmt(d.orders),fmt(d.gross_idr),fmt(d.refunds_idr),
    d.aov_idr==null?'N/A':fmt(d.aov_idr),fmt(d.net_idr),cohort?fmt(cohort.net_idr):'N/A']))
}
const scrubber=byId('day'), plot=byId('chart')
let dailyPoints=[]
function inspectDay(position){
  const [day,d]=dailyPoints[position]
  scrubber.value=String(position+1)
  const label='Jul '+Number(day.slice(-2))+' · '+fmt(d.paid)+' orders'
  set('dateLabel',label)
  set('dayValue','Gross Rp '+fmt(d.gross))
  scrubber.setAttribute('aria-valuetext',label+' · gross Rp '+fmt(d.gross))
  const old=plot.querySelector('.selected')
  if(old) old.classList.remove('selected')
  plot.children[position].classList.add('selected')
}
scrubber.oninput=()=>inspectDay(Number(scrubber.value)-1)
plot.addEventListener('pointermove',event=>{
  if(event.pointerType==='mouse')readPosition(event)
})
plot.addEventListener('click',readPosition)
function readPosition(event){
  const rect=plot.getBoundingClientRect()
  const n=Math.floor((event.clientX-rect.left)/rect.width*dailyPoints.length)
  inspectDay(Math.max(0,Math.min(dailyPoints.length-1,n)))
}
function chart(){
  const model=byId('product').value
  const days=new Map()
  for(const r of window.evidence.daily_product){
    if(model && r.product!==model || !r.orders) continue
    const d=days.get(r.day)||{paid:0,gross:0}
    d.paid+=r.orders
    d.gross+=r.gross_idr
    days.set(r.day,d)
  }
  const total=Array.from(days.values()).reduce((a,b)=>a+b.paid,0)
  const max=Math.max(...Array.from(days.values()).map(x=>x.paid))
  const graph=byId('chart')
  graph.replaceChildren()
  byId('daily').replaceChildren()
  for(const [day,d] of days){
    const bar=tag('div')
    bar.title=day+' · '+fmt(d.paid)+' paid orders'
    bar.style.height=d.paid*100/max+'%'
    graph.append(bar)
    byId('daily').append(row([day,fmt(d.paid),fmt(d.gross)]))
  }
  dailyPoints=Array.from(days.entries())
  scrubber.max=String(dailyPoints.length)
  inspectDay(Number(scrubber.value)-1)
  const text=fmt(total)+' orders · peak '+fmt(max)+' in a day'
  set('chartSub',text)
  graph.setAttribute('aria-label','Daily paid orders for '+(model||'all models')+' in July 2026. '+text+'. Daily totals follow.')
}
byId('product').onchange=chart
chart()
const bench=window.evidence.benchmark
const reduction=100*(1-bench.parquet.median_ms/bench.csv.median_ms)
set('advantage','Parquet took '+reduction.toFixed(1)+'% less time for the same Orbit sales total in this local test. Both queries read three columns.')
set('timings','CSV (ms) '+bench.csv.ms.join(' / ')+'. Parquet (ms) '+bench.parquet.ms.join(' / ')+'. Both sums were Rp '+fmt(bench.orbit_payment_sum_idr)+'.')
for (const key of ['csv','parquet']){
  const r=bench[key]
  const label=tag('div',key==='csv'?'CSV':'Parquet','row')
  label.append(tag('span',r.median_ms.toFixed(1)+' ms  ·  '+(r.bytes/1e6).toFixed(1)+' MB'))
  const bar=tag('div',undefined,'bar'),fill=tag('div')
  fill.style.width=100*r.median_ms/Math.max(bench.csv.median_ms,bench.parquet.median_ms)+'%'
  bar.append(fill)
  byId('formats').append(label,bar)
}

// Each entry specifies a boundary, its failure behavior and supporting evidence.
const localStages=[
 ['Checkout','Synthetic checkout','A deterministic generator creates one order per payment. Refunds keep the original payment reference. Delivery IDs stay separate from event IDs.','Replaying a transport message changes its arrival metadata. The fixture keeps the economic identity intact.','example.json','Inspect two events'],
 ['Validation','Validate each delivery','The consumer checks schema, timestamps, currency, known products and amounts before changing a balance. The ledger enforces the remaining business rules.','Invalid inputs go to a rejection table. A missing payment can be retried. The separate queue model isolates a persistent failure after three attempts.','source.html#ledger','Inspect the consumer'],
 ['SQLite','Commit the sale once','The database locks the write transaction before reading the event ID. It commits the unique event, the balance and the receipt together.','A crash before commit rolls back the event. A crash after commit can cause another delivery. The existing key prevents another balance change.','source.html#tests','Read the race tests'],
 ['Parquet','Export by ingestion sequence','The exporter reads accepted facts after the last committed sequence. It verifies each compressed file before committing its manifest entry.','An interrupted export leaves the previous checkpoint intact. A retry can replace an uncommitted file. Readers must use the committed manifest.','source.html#export','Inspect the exporter'],
 ['SQL reports','Reconcile the two views','SQLite groups the ledger by Jakarta posting date and product. A second query assigns refunds to the original purchase day. PyArrow independently sums Orbit payments from the exports.','The run stops if totals disagree with the generator, stored balances, or the other report. The dashboard reads the resulting snapshot.','source.html#sql','Read both queries']
]
const awsStages=[
 ['API Gateway','Accept a checkout event','An authenticated API would accept an event with a stable business ID and send it to Amazon SQS. A successful enqueue would confirm receipt only.','On an ambiguous timeout the caller should retry with the original event ID. Never mint a new payment on transport retry.','reference.html#intake','Review the design'],
 ['SQS + Lambda','Retry only the failed deliveries','A Lambda event source mapping would consume a Standard queue with ReportBatchItemFailures enabled. The response would identify failed SQS message IDs.','The source queue would own the dead-letter policy. An unhandled exception fails the entire invocation. Every economic operation needs replay protection.','https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html','AWS error handling'],
 ['DynamoDB','Guard the financial write','A conditional transaction would persist the business key, update the remaining refundable balance and add an outbox item describing the committed event.','On a condition failure the consumer would compare the stored event to the input. A conflict needs investigation. Publishing to S3 needs its own retry boundary.','https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html','AWS transaction guide'],
 ['S3 + Glue','Materialize accepted events','A publisher would drain the durable outbox into private S3 storage. AWS Glue would compact accepted events into Parquet and register the tables in the Data Catalog.','Retry-safe object keys and a reconciliation scan would cover a failed publish. Resetting a source bookmark does not clear previously written data.','https://docs.aws.amazon.com/glue/latest/dg/monitor-continuations.html','AWS bookmark guide'],
 ['Athena','Query and observe','Amazon Athena would query the curated files. A scoped workgroup would help isolate reporting usage. Redshift would be a later option if concurrency measurements justify it.','Monitor queue age, DLQ depth, export gaps and reconciliation errors in CloudWatch. Pause publication if totals drift.','reference.html#operations','Read the runbook']
]
const boundaries=[
  [
    ['Committed operation','Versioned JSON','Checkout adapter caller'],
    ['JSON delivery','Valid event or quarantine receipt','Queue adapter'],
    ['Validated operation','Event, balance and receipt','Consumer on redelivery'],
    ['Accepted sequence range','Verified Parquet manifest','Local export runner'],
    ['SQLite facts and control totals','Daily, product and cohort reports','Report owner after reconciliation']
  ],[
    ['Signed checkout request','Enqueued event and acceptance response','Checkout publisher'],
    ['SQS Standard batch','Per-message failure list','SQS source queue and Lambda mapping'],
    ['Validated event','Committed ledger, guard and outbox','Lambda consumer'],
    ['Pending outbox entries','Versioned partitions and catalog metadata','Outbox sweeper and Glue job operator'],
    ['Catalog partitions','SQL reports and operational signals','Analytics operator']
  ]
]
function flow(cloud){
  byId('local').setAttribute('aria-pressed',String(!cloud))
  byId('cloud').setAttribute('aria-pressed',String(cloud))
  set('context',cloud?'Proposed architecture. No AWS resources are running for this demo.':'Implemented and verified locally in Python and SQL. Select a stage to inspect its behavior and failure handling.')
  const group=byId('stages')
  group.replaceChildren()
  const stages=cloud?awsStages:localStages
  stages.forEach(([short,title,desc,retry,url,link],i)=>{
    const b=tag('button',short)
    b.prepend(tag('span','0'+(i+1)))
    group.append(b)
    b.setAttribute('aria-pressed','false')
    b.onclick=()=>{
      for(const node of group.children)node.setAttribute('aria-pressed',String(node===b))
      const left=tag('div'), right=tag('div')
      const [input,output,owner]=boundaries[Number(cloud)][i]
      left.append(tag('h3',title),tag('p',desc),tag('p',input+' → '+output,'io'))
      right.append(tag('div','Retry owner · '+owner,'owner'))
      const a=tag('a',link+' ↗','textlink')
      a.href=url
      right.append(tag('p',retry),a)
      byId('stage').replaceChildren(left,right)
    }
  })
  group.firstChild.click()
}
byId('local').onclick=()=>flow(false)
byId('cloud').onclick=()=>flow(true)
flow(false)
