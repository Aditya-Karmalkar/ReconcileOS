"use client"
import {useEffect,useRef,useState} from "react"
import {ArrowRight,BookOpen,ChevronRight,CircleAlert,FileText,Search,UploadCloud} from "lucide-react"
import {amount,dateTime,title} from "./client"
import type {Case,Client,InvoiceRow,Master,Metrics,Sample} from "./client"
import {Blank,ErrorText,GenericTable,InvoiceTable,Loading,Panel,Status,useData} from "./ui"

async function sampleBlob(client:Client,item:Sample) {
  return (await client.response("/samples/"+encodeURIComponent(item.file))).blob()
}

async function runSample(client:Client,item:Sample) {
  const blob=await sampleBlob(client,item)
  const {run_id}=await client.upload("/documents",new File([blob],item.file,{type:"application/pdf"}))
  sessionStorage.setItem("reconcile-sample:"+run_id,item.outcome)
  return run_id
}

export function DemoLab({client,canUpload,open,reset,resetting,sessionError}:{client:Client;canUpload:boolean;
  open:(id:string)=>void;reset?:()=>Promise<void>;resetting:boolean;sessionError:string}) {
  const samples=useData<Sample[]>(client,"/samples")
  const orders=useData<Master[]>(client,"/pos")
  const vendors=useData<Master[]>(client,"/vendors")
  const receipts=useData<Master[]>(client,"/receipts")
  const [selected,setSelected]=useState("13-northwind-verified.pdf")
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState("")
  const item=samples.data?.find(sample=>sample.file===selected)??samples.data?.[0]
  const matchingOrders=orders.data?.filter(order=>item?.po_references?.includes(String(order.data.reference)))??[]
  const lines=matchingOrders.flatMap(order=>(Array.isArray(order.data.lines)?order.data.lines:[]).map(line=>({
    purchase_order:String(order.data.reference),vendor:String(vendors.data?.find(vendor=>vendor.id===order.vendor)?.data.name??"—"),
    sku:line.sku,ordered:line.quantity,received:line.received,unit_price:line.unit_price,
    authorized_tax:line.authorized_tax??"—",remaining:line.remaining_quantity,
  })))
  const goods=receipts.data?.filter(row=>matchingOrders.some(order=>order.id===row.po)).map(row=>({
    receipt:String(row.data.reference),purchase_order:String(row.data.po_reference),sku:String(row.data.sku),
    quantity:String(row.data.quantity),status:String(row.data.status),
  }))??[]
  async function act(download:boolean) {
    if(!item)return
    setBusy(true);setError("")
    try {
      if(download) {
        const url=URL.createObjectURL(await sampleBlob(client,item))
        const link=document.createElement("a")
        link.href=url;link.download=item.file;link.click()
        setTimeout(()=>URL.revokeObjectURL(url),1000)
      } else {
        open(await runSample(client,item))
      }
    } catch(err){setError((err as Error).message)}finally{setBusy(false)}
  }
  return <>
    <ErrorText value={error||sessionError||samples.error||orders.error||vendors.error||receipts.error}/>
    <Panel label="Scenario" action={reset&&<button className="secondary" disabled={resetting||busy} onClick={()=>void reset()}>
      {resetting?"Preparing demo…":"Start fresh demo"}</button>}>
      {item?<div className="panel-body lab-options">
        <label>Sample invoice<select value={item.file} onChange={event=>{setSelected(event.target.value);setError("")}}>
          {samples.data?.map(sample=><option key={sample.file} value={sample.file}>{sample.label}</option>)}
        </select></label>
        <div className="actions"><span>Expected decision</span><Status value={item.outcome}/></div>
        {item.fixture_setup&&<p>{item.fixture_setup}</p>}
        <div className="actions"><button className="secondary" disabled={busy||resetting} onClick={()=>void act(true)}>Download PDF</button>
          <button className="primary" disabled={busy||resetting||!canUpload} onClick={()=>void act(false)}>Run invoice</button></div>
      </div>:samples.data?<Blank text="Sample invoices are unavailable in this workspace."/>:!samples.error&&<Loading/>}
    </Panel>
    {item&&<>
      <Panel label="Purchase orders and supplier">{orders.data&&vendors.data?<GenericTable rows={lines}/>:<Loading/>}</Panel>
      <Panel label="Goods receipts">{receipts.data&&orders.data?<GenericTable rows={goods}/>:<Loading/>}</Panel>
    </>}
  </>
}

export function Dashboard({client,open,history,exceptions}:{client:Client;open:(id:string)=>void;history:()=>void;exceptions:()=>void}) {
  const metrics=useData<Metrics>(client,"/metrics")
  const invoices=useData<{items:InvoiceRow[]}>(client,"/invoices?limit=6")
  const cases=useData<Case[]>(client,"/cases")
  const m=metrics.data
  return <>
    <ErrorText value={metrics.error||invoices.error||cases.error}/>
    <div className="overview-layout">
    <div className="overview-main">
      {m?<section className="overview-summary" aria-labelledby="processing-heading">
        <h2 id="processing-heading">Processing summary</h2>
        <dl className="overview-figures">
          <div><dt>Completed runs</dt><dd>{m.completed}<small>of {m.runs} workflow runs</small></dd></div>
          <div><dt>Touchless approval</dt><dd>{Math.round(m.touchless_rate*100)}%<small>{m.outcomes.APPROVED||0} approved</small></dd></div>
          <div><dt>Open exceptions</dt><dd>{m.open_cases}<small>awaiting resolution</small></dd></div>
          <div><dt>Median processing</dt><dd>{m.median_ms===null?"—":(m.median_ms/1000).toFixed(2)+" s"}<small>upload to decision</small></dd></div>
        </dl>
      </section>:!metrics.error&&<Loading/>}
      <Panel label="Recent invoices" action={<button className="text-button" onClick={history}>View history</button>}>
        {invoices.data?<InvoiceTable rows={invoices.data.items} open={open}/>:!invoices.error&&<Loading/>}
      </Panel>
      <Panel label="Resolution queue" action={<button className="text-button" onClick={exceptions}>View cases</button>}>
        {cases.data?<CaseTable rows={cases.data.filter(item=>!["RESOLVED","SUPERSEDED"].includes(item.status)).slice(0,4)} open={open}/>:!cases.error&&<Loading/>}
      </Panel>
    </div>
    {m&&<aside className="overview-insights" aria-label="Invoice outcomes">
      <Panel label="Decision distribution"><div className="distribution">
        {["APPROVED","REVIEW_REQUIRED","ON_HOLD","BLOCKED"].map(outcome=>{
          const count=m.outcomes[outcome]||0
          return <div key={outcome} className="distribution-row"><Status value={outcome}/>
            <div className="bar-track"><span className={outcome.toLowerCase()} style={{width:(m.completed?100*count/m.completed:0)+"%"}}/></div><strong>{count}</strong></div>
        })}
      </div></Panel>
      <Panel label="Blocked exposure"><div className="exposure">
        <strong>{amount(m.blocked_exposure)}</strong><p>Gross exposure across identified blocked invoices</p>
        <div><span>Confirmed duplicate attempts</span><b>{m.duplicate_attempts}</b></div></div></Panel>
    </aside>}
    </div>
  </>
}

export function HistoryView({client,open,workflow=false}:{client:Client;open:(id:string)=>void;workflow?:boolean}) {
  const [query,setQuery]=useState("")
  const [outcome,setOutcome]=useState("")
  const [offset,setOffset]=useState(0)
  const [sort,setSort]=useState("latest")
  const {data,error,refresh}=useData<{items:InvoiceRow[];total:number}>(client,
    "/invoices?"+new URLSearchParams({q:query,outcome,offset:String(offset),limit:"25",sort}))
  useEffect(()=>{
    if(!workflow)return
    const handle=setInterval(()=>void refresh(),2500)
    return ()=>clearInterval(handle)
  },[refresh,workflow])
  return <Panel label={workflow?"Workflow runs":"Invoice records"} action={<small>{data?.total??0} records</small>}>
    <div className="filters"><label className="search"><Search size={16}/><input aria-label="Search invoices" placeholder="Search invoice or vendor…"
      value={query} onChange={e=>{setOffset(0);setQuery(e.target.value)}}/></label>
      <select aria-label="Decision outcome" value={outcome} onChange={e=>{setOffset(0);setOutcome(e.target.value)}}>
        <option value="">All outcomes</option>{["APPROVED","REVIEW_REQUIRED","ON_HOLD","BLOCKED"].map(status=><option key={status} value={status}>{title(status)}</option>)}</select>
      <select aria-label="Sort invoices" value={sort} onChange={e=>{setOffset(0);setSort(e.target.value)}}>
        <option value="latest">Newest first</option><option value="earliest">Oldest first</option></select></div>
    <ErrorText value={error}/>{data?<InvoiceTable rows={data.items} open={open}/>:!error&&<Loading/>}
    {!!data&&data.total>25&&<div className="pagination"><button className="secondary" disabled={offset===0} onClick={()=>setOffset(offset-25)}>Previous</button>
      <span>{offset+1}–{Math.min(offset+25,data.total)} of {data.total}</span>
      <button className="secondary" disabled={offset+25>=data.total} onClick={()=>setOffset(offset+25)}>Next</button></div>}
  </Panel>
}

export function Intake({client,open,canUpload}:{client:Client;open:(id:string)=>void;canUpload:boolean}) {
  const samples=useData<Sample[]>(client,"/samples")
  const picker=useRef<HTMLInputElement>(null)
  const [queue,setQueue]=useState<{file:string;run?:string;error?:string}[]>([])
  const [busy,setBusy]=useState(false)
  const [drag,setDrag]=useState(false)
  const [error,setError]=useState("")
  async function submit(files:File[]) {
    if(busy||!canUpload||!files.length)return
    setBusy(true);setError("");setQueue([])
    const results:typeof queue=[]
    try {
      for(const file of files) {
        try {
          if(!file.name.toLowerCase().endsWith(".pdf")||file.size>20*1024*1024)throw new Error("Use a PDF up to 20 MB.")
          const result=await client.upload("/documents",file)
          results.push({file:file.name,run:result.run_id})
        } catch(err) {results.push({file:file.name,error:(err as Error).message})}
        setQueue([...results])
      }
      if(results.length===1&&results[0].run)open(results[0].run)
    } finally {setBusy(false)}
  }
  async function sample(item:Sample) {
    setBusy(true);setError("")
    try {
      open(await runSample(client,item))
    } catch(err) {setError((err as Error).message)} finally {setBusy(false)}
  }
  return <div className="intake-grid">
    <Panel label="Upload PDFs"><div className="panel-body">
      <input ref={picker} hidden type="file" accept=".pdf,application/pdf" multiple aria-label="Invoice PDFs"
        onChange={e=>{void submit(Array.from(e.target.files||[]));e.target.value=""}}/>
      <div className={"dropzone"+(drag?" dragging":"")} onDragOver={e=>{e.preventDefault();setDrag(true)}}
        onDragLeave={()=>setDrag(false)} onDrop={e=>{e.preventDefault();setDrag(false);void submit(Array.from(e.dataTransfer.files))}}>
        <div className="upload-icon"><UploadCloud size={26}/></div><h3>Drop invoice PDFs here</h3>
        <p>Digital or scanned · 20 MB per file · up to 50 pages</p>
        <button className="primary" disabled={busy||!canUpload} onClick={()=>picker.current?.click()}>{busy?"Uploading…":"Browse files"}</button>
        {!canUpload&&<small>Your role has read-only access.</small>}
      </div><ErrorText value={error}/>
      {queue.map((row,index)=><div className="upload-result" key={index}><FileText size={16}/><span>{row.file}</span>
        {row.error?<ErrorText value={row.error}/>:row.run&&<button className="text-button" onClick={()=>open(row.run!)}>View run <ArrowRight size={15}/></button>}</div>)}
    </div></Panel>
    <Panel label="Sample invoices" action={<BookOpen size={17}/>}>{samples.data?.length?<div className="sample-list">
      {samples.data.map(item=><div key={item.file}><FileText size={17}/><div><strong>{item.label}</strong>
        <small>{item.fixture_setup||item.file}</small></div><button className="icon-button" disabled={busy||!canUpload}
          aria-label={"Run sample: "+item.label} onClick={()=>void sample(item)}><ArrowRight size={16}/></button></div>)}
    </div>:samples.error?<ErrorText value={samples.error}/>:samples.data?<Blank text="Sample invoices are unavailable in this workspace."/>:<Loading/>}</Panel>
  </div>
}

function CaseTable({rows,open}:{rows:Case[];open:(id:string)=>void}) {
  if(!rows.length)return <Blank text="No exception cases in this view."/>
  return <div className="table-wrap"><table><thead><tr><th>Root cause</th><th>Responsible party</th><th>State</th><th>Opened</th><th/></tr></thead>
    <tbody>{rows.map(item=><tr key={item.id}><td><button className="table-link" onClick={()=>open(item.run)}>
      <CircleAlert size={16}/>{title(item.data.root_cause)}</button><small className="cell-detail">{item.data.actions[0]}</small></td>
      <td>{item.data.owner}</td><td><Status value={item.status}/></td><td>{dateTime(item.created)}</td>
      <td><button className="icon-button" aria-label="Open case" onClick={()=>open(item.run)}><ChevronRight size={16}/></button></td></tr>)}</tbody></table></div>
}

export function ExceptionCenter({client,open}:{client:Client;open:(id:string)=>void}) {
  const {data,error}=useData<Case[]>(client,"/cases")
  const [state,setState]=useState("unresolved")
  return <Panel label="Exception cases" action={<select aria-label="Filter cases" value={state} onChange={e=>setState(e.target.value)}>
    <option value="unresolved">Unresolved</option><option value="resolved">Resolved</option><option value="all">All cases</option></select>}>
    <ErrorText value={error}/>{data?<CaseTable open={open} rows={data.filter(item=>state==="all"||(state==="resolved"?item.status==="RESOLVED":
      !["RESOLVED","SUPERSEDED"].includes(item.status)))}/>:!error&&<Loading/>}
  </Panel>
}

