"use client"
import {useState} from "react"
import {Activity,ChevronRight,CircleAlert,Clock3,PanelTop,Settings2} from "lucide-react"
import {amount,dateTime,title} from "./client"
import type {Audit,Client,Master,Metrics,Policy} from "./client"
import {Blank,ErrorText,GenericTable,Loading,Metric,Panel,Status,useData} from "./ui"

export function Procurement({client,admin}:{client:Client;admin:boolean}) {
  const kinds={vendors:"Vendors",pos:"Purchase orders",receipts:"Goods receipts"}
  const [kind,setKind]=useState<keyof typeof kinds>("pos")
  const {data,error,refresh}=useData<Master[]>(client,"/"+kind)
  const [csv,setCsv]=useState("")
  const [errors,setErrors]=useState("")
  const [preview,setPreview]=useState<Record<string,string>[]>()
  const [notice,setNotice]=useState("")
  const [busy,setBusy]=useState(false)
  const [expanded,setExpanded]=useState("")
  async function importData(commit:boolean) {
    setBusy(true);setErrors("");setNotice("")
    try {
      const result=await client.post<{rows:Record<string,string>[];errors:{row:number;message:string}[];committed:number}>(
        "/master-data/import",{kind,csv,commit})
      if(result.errors.length){setErrors(result.errors.map(item=>"Row "+item.row+": "+item.message).join(" "));setPreview(undefined)}
      else if(commit){setNotice("Imported "+result.committed+" records.");setPreview(undefined);setCsv("");await refresh()}
      else setPreview(result.rows)
    }catch(err){setErrors((err as Error).message);setPreview(undefined)}finally{setBusy(false)}
  }
  return <>
    <Panel label="Procurement records"><div className="tabs">{Object.entries(kinds).map(([id,label])=><button key={id}
      aria-pressed={kind===id} onClick={()=>{setKind(id as keyof typeof kinds);setPreview(undefined);setCsv("");setNotice("");setErrors("")}}>{label}</button>)}</div>
      <ErrorText value={error}/>{data?.length?<div className="master-records">{data.map(item=><article key={item.id}>
        <button className="master-summary" onClick={()=>setExpanded(expanded===item.id?"":item.id)} aria-expanded={expanded===item.id}>
          <strong>{String(item.data.reference||item.data.name)}</strong><span>{String(item.data.currency||item.data.tax_id||item.data.sku)}</span>
          <Status value={String(item.data.status)}/><ChevronRight size={16}/></button>
        {expanded===item.id&&<div className="master-detail">
          <dl>{Object.entries(item.data).filter(([,value])=>typeof value==="string").map(([key,value])=><div key={key}><dt>{title(key)}</dt><dd>{String(value)}</dd></div>)}</dl>
          {Array.isArray(item.data.lines)&&<GenericTable rows={item.data.lines}/>}
          {!!item.allocations?.length&&<><h3>Approved allocations</h3><GenericTable rows={item.allocations.map(({run,line,quantity,net})=>({run,line,quantity,net}))}/></>}
        </div>}
      </article>)}</div>:data?<Blank text="No records available."/>:!error&&<Loading/>}
    </Panel>
    {admin&&<Panel label={"Import "+kinds[kind].toLowerCase()}><form className="panel-body actions" onSubmit={e=>{e.preventDefault();void importData(false)}}>
      <label>CSV file<input key={kind} type="file" accept=".csv,text/csv" onChange={e=>{const file=e.target.files?.[0];setPreview(undefined);setCsv("");
        if(file)void file.text().then(setCsv).catch(()=>setErrors("Could not read CSV."))}}/></label>
      <button className="secondary" disabled={!csv||busy}>Preview import</button>
      {preview&&<button className="primary" type="button" disabled={busy} onClick={()=>void importData(true)}>Commit import</button>}
    </form><ErrorText value={errors}/>{notice&&<p className="notice" role="status">{notice}</p>}{preview&&<GenericTable rows={preview}/>}</Panel>}
  </>
}

export function PolicyStudio({client,admin}:{client:Client;admin:boolean}) {
  const {data,error,refresh}=useData<Policy[]>(client,"/policies")
  const [problem,setProblem]=useState("")
  const [busy,setBusy]=useState(false)
  const fields={approval_cap:"Automatic approval cap",tolerance:"Rounding tolerance",price_percent:"Price tolerance (%)",price_cap:"Price tolerance cap"}
  const active=data?.find(item=>item.status==="ACTIVE")
  async function save(path:string,body:unknown) {
    setBusy(true);setProblem("")
    try{await client.post(path,body);await refresh()}catch(err){setProblem((err as Error).message)}finally{setBusy(false)}
  }
  return <>
    {active&&<div className="metric-grid">{Object.entries(fields).map(([key,label])=><Metric key={key} label={label}
      value={key==="price_percent"?active.data[key]+"%":amount(active.data[key])} icon={<Settings2/>} hint="Active policy"/>)}</div>}
    <ErrorText value={error||problem}/>
    {admin&&active&&<Panel label="Create policy draft"><form key={active.id} className="panel-body policy-form" onSubmit={event=>{
      event.preventDefault()
      const form=new FormData(event.currentTarget)
      void save("/policies",{...Object.fromEntries(form),allow_omitted_zero_charges:form.has("allow_omitted_zero_charges")})
    }}>{Object.entries(fields).map(([key,label])=><label key={key}>{label}<input name={key} type="number" min="0" step=".01"
      defaultValue={active.data[key]} required/></label>)}
      <label><input name="allow_omitted_zero_charges" type="checkbox" defaultChecked={String(active.data.allow_omitted_zero_charges)==="true"}/>Allow omitted zero charges when totals reconcile exactly</label>
      <button className="primary" disabled={busy}>Save draft</button></form></Panel>}
    <Panel label="Policy versions">{data?<div className="master-records">{data.map(item=><article className="policy-row" key={item.id}>
      <strong>{item.id.slice(0,8)}</strong><Status value={item.status}/><span>{dateTime(item.created)}</span>
      <span>{amount(item.data.approval_cap)} approval cap</span>
      {admin&&item.status==="DRAFT"&&<button className="secondary" disabled={busy} onClick={()=>void save("/policies/"+item.id+"/activate",{})}>Activate</button>}
    </article>)}</div>:!error&&<Loading/>}</Panel>
  </>
}

export function AuditTrail({client}:{client:Client}) {
  const {data,error}=useData<Audit[]>(client,"/audit")
  return <Panel label="Recent audit events"><ErrorText value={error}/>{data?<GenericTable rows={data.map(item=>
    ({action:title(item.action),actor:item.actor,record:item.target,recorded:dateTime(item.at)}))}/>:!error&&<Loading/>}</Panel>
}

export function Analytics({client}:{client:Client}) {
  const {data,error}=useData<Metrics>(client,"/metrics")
  const [values,setValues]=useState({Volume:500,"Manual minutes":8,"Human-touch minutes":3,"Hourly labor cost":600})
  const rate=data?.touchless_rate||0
  const value=values.Volume*rate*Math.max(0,values["Manual minutes"]-values["Human-touch minutes"])/60*values["Hourly labor cost"]
  return <>
    <ErrorText value={error}/>
    {data&&<div className="metric-grid">
      <Metric label="Completed runs" value={data.completed} icon={<Activity/>} hint="Measured workflow volume"/>
      <Metric label="Exception rate" value={data.completed?Math.round(100*(data.completed-(data.outcomes.APPROVED||0))/data.completed)+"%":"—"}
        icon={<CircleAlert/>} hint="Completed runs with a nonapproval outcome"/>
      <Metric label="Average processing" value={data.average_ms===null?"—":(data.average_ms/1000).toFixed(2)+" s"} icon={<Clock3/>} hint="Upload to decision"/>
      <Metric label="Median resolution" value={data.median_resolution_seconds===null?"—":data.median_resolution_seconds.toFixed(1)+" s"}
        icon={<PanelTop/>} hint="Resolved exception cases"/>
    </div>}
    {data&&<Panel label="Exception trends"><GenericTable rows={Object.entries(data.exception_trend).map(([day,count])=>({date:day,exceptions:String(count)}))}/></Panel>}
    <Panel label="Estimated monthly labor value"><div className="panel-body">
      <div className="policy-form">{Object.entries(values).map(([key,item])=><label key={key}>{key}<input type="number" min="0" value={item}
        onChange={e=>setValues({...values,[key]:Math.max(0,Number(e.target.value))})}/></label>)}</div>
      <div className="roi"><strong>{amount(value)}</strong><p>Uses the workspace’s measured touchless approval rate of {Math.round(rate*100)}% and the estimates above.</p></div>
    </div></Panel>
  </>
}

