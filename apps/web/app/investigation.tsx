"use client"
import {useEffect,useRef,useState} from "react"
import {ArrowDownToLine,ArrowLeft,ChevronRight,Plus} from "lucide-react"
import {amount,dateTime,stages,terminal,title} from "./client"
import type {Client,Rule,Run,Source} from "./client"
import {Blank,ErrorText,Loading,Panel,Status,useData} from "./ui"

export default function Investigation({client,id,open,back,canReview}:{client:Client;id:string;open:(id:string)=>void;back:()=>void;canReview:boolean}) {
  const {data:run,error,refresh}=useData<Run>(client,"/runs/"+id)
  const finished=!!run&&terminal.includes(run.state)
  const [tab,setTab]=useState("Evidence")
  const [expectedOutcome]=useState(()=>typeof window==="undefined"?null:sessionStorage.getItem("reconcile-sample:"+id))
  const [preview,setPreview]=useState("")
  const [previewError,setPreviewError]=useState("")
  const [source,setSource]=useState<Source>()
  const [actionError,setActionError]=useState("")
  const [busy,setBusy]=useState(false)
  const [notice,setNotice]=useState("")
  const revision=useRef<HTMLInputElement>(null)
  const documentId=run?.document
  useEffect(()=>{
    if(finished)return
    const controller=new AbortController()
    let cursor=0
    async function listen() {
      while(!controller.signal.aborted) {
        try {
          const response=await client.response("/runs/"+id+"/events?after="+cursor,{signal:controller.signal})
          const reader=response.body?.getReader()
          const decoder=new TextDecoder()
          let buffer=""
          if(reader) {
            while(!controller.signal.aborted) {
              const {done,value}=await reader.read()
              if(done)break
              buffer+=decoder.decode(value,{stream:true})
              let boundary=buffer.indexOf("\n\n")
              while(boundary>=0) {
                const event=buffer.slice(0,boundary)
                buffer=buffer.slice(boundary+2)
                const seq=/^id: (\d+)/m.exec(event)
                if(seq){cursor=Number(seq[1]);void refresh()}
                boundary=buffer.indexOf("\n\n")
              }
            }
          }
        } catch {
          if(controller.signal.aborted)return
        }
        if(!controller.signal.aborted) {
          await refresh()
          await new Promise(resolve=>setTimeout(resolve,1200))
        }
      }
    }
    void listen()
    return ()=>controller.abort()
  },[client,id,refresh,finished])
  useEffect(()=>{
    if(!documentId)return
    const controller=new AbortController()
    let url=""
    void client.response("/documents/"+documentId+"/content",{signal:controller.signal})
      .then(res=>res.blob()).then(blob=>{
        if(!controller.signal.aborted){url=URL.createObjectURL(blob);setPreview(url)}
      }).catch(err=>{if(!controller.signal.aborted)setPreviewError(err.message)})
    return ()=>{controller.abort();if(url)URL.revokeObjectURL(url)}
  },[client,documentId])
  async function act(path:string,data:unknown,file?:File) {
    setBusy(true);setActionError("");setNotice("")
    try {
      const result=file?await client.upload(path,file):await client.post<{run_id?:string}>(path,data)
      if(result.run_id)open(result.run_id)
      else {setNotice("Case marked as waiting for evidence.");await refresh()}
    } catch(err){setActionError((err as Error).message)}finally{setBusy(false)}
  }
  async function download() {
    if(!run?.decision)return
    try {
      const result=await client.response("/decisions/"+run.decision.id+"/export")
      const url=URL.createObjectURL(await result.blob())
      const link=document.createElement("a")
      link.href=url;link.download="decision-"+run.decision.id+".json";link.click()
      setTimeout(()=>URL.revokeObjectURL(url),1000)
    } catch(err){setActionError((err as Error).message)}
  }
  if(!run)return error?<ErrorText value={error}/>:<Loading/>
  const caseItem=run.case
  const actionable=canReview&&caseItem&&!["READY_TO_REVALIDATE","RESOLVED","SUPERSEDED"].includes(caseItem.status)
  const actionsPath=caseItem?"/cases/"+caseItem.id+"/actions":""
  const latest=run.events.at(-1)
  const phases=new Set(run.events.map(item=>item.stage))
  return <>
    <div className="run-toolbar"><button className="text-button" onClick={back}><ArrowLeft size={15}/>All runs</button>
      <strong>{run.file.name}</strong><Status value={run.decision?.outcome||run.state}/>
      {run.parent&&<button className="secondary" onClick={()=>open(run.parent!)}>Previous run</button>}
      {run.decision&&<button className="secondary" onClick={()=>void download()}><ArrowDownToLine size={15}/>Export decision</button>}</div>
    <ErrorText value={error||actionError||run.error||""}/>{notice&&<p role="status">{notice}</p>}
    <div className="pipeline" aria-label="Workflow stages">{stages.map((stage,index)=><div key={stage} className={phases.has(stage)?"reached":""}>
      <span>{String(index+1).padStart(2,"0")}</span><strong>{title(stage)}</strong>{index<stages.length-1&&<ChevronRight size={14}/>}</div>)}</div>
    {run.state==="FAILED_FINAL"&&canReview&&<button className="secondary" disabled={busy} onClick={()=>void act("/runs",{run_id:id})}>Retry processing</button>}
    <div className="investigation-grid">
      <Panel label="Source document" action={source&&<small>Page {source.page} · {title(source.method)}</small>}>
        {previewError?<ErrorText value={previewError}/>:preview?<iframe className="pdf" title="Invoice PDF" src={preview+"#page="+(source?.page||1)}/>:<Loading/>}
        {source&&<div className="source-text"><strong>Source evidence</strong><p>{source.text}</p>
          {source.box&&<small>PDF coordinates {source.box.map(value=>value.toFixed(1)).join(", ")}</small>}</div>}
      </Panel>
      <Panel label="Investigation" action={latest&&<small>{dateTime(latest.at)}</small>}>
        <div className="tabs" aria-label="Investigation views">{["Evidence","Purchase orders","Decision","Events",...(caseItem?["Resolution"]:[])].map(item=>
          <button key={item} aria-pressed={tab===item} onClick={()=>setTab(item)}>{item}</button>)}</div>
        {tab==="Evidence"&&(run.extraction?<div className="evidence-list">
          {Object.entries(run.extraction.evidence).length?Object.entries(run.extraction.evidence).map(([field,evidence])=>
            <button key={field} onClick={()=>setSource(evidence)}><div><strong>{title(field.replaceAll("."," "))}</strong>
              <small>{evidence.text}</small></div><span>p. {evidence.page}</span><ChevronRight size={14}/></button>):<Blank text="No verified fields were extracted."/>}
        </div>:<Blank text="Evidence will appear after extraction."/>)}
        {tab==="Purchase orders"&&(run.candidates?.length?<div className="candidate-list">{run.candidates.map(item=>
          <article key={item.id}><header><strong>{item.reference}</strong><span>{item.score} / 100 match score</span></header>
            <p>{amount(item.remaining_net)} remaining net</p><div className="score-basis">{Object.entries(item.basis).map(([label,value])=>
              <span key={label}>{label} <b>+{value}</b></span>)}</div>
            {actionable&&run.decision?.reason_codes.includes("PO_REFERENCE")&&<button className="secondary" disabled={busy}
              onClick={()=>void act(actionsPath,{action:"confirm_po",po:item.id})}>Confirm {item.reference}</button>}</article>)}</div>:<Blank text="No open purchase order candidates were ranked."/>)}
        {tab==="Decision"&&(run.decision?<><div className="decision-meta"><Status value={run.decision.outcome}/>
          {expectedOutcome && <><span>Expected {title(expectedOutcome)}</span><span>{expectedOutcome===run.decision.outcome?"Matched":"Differs from sample expectation"}</span></>}
          <span>Policy {run.decision.policy_version.slice(0,8)}</span><span>{run.decision.allocation_ids.length} allocations</span>
          {run.decision.reviewer&&<span>Reviewed by {run.decision.reviewer}</span>}</div><RuleTable rows={run.decision.rules}/></>:<Blank text="The financial decision is pending."/>)}
        {tab==="Events"&&<div className="events">{run.events.map(event=><div key={event.seq}><span className="event-dot"/>
          <div><strong>{title(event.stage)}</strong><small>{event.detail.message||dateTime(event.at)}</small>
            {event.detail.provider&&<small>{title(event.detail.provider)} ({event.detail.model_verified_fields??0} model-verified fields)</small>}</div>
          <span>{event.detail.previous_stage_ms===undefined?"":event.detail.previous_stage_ms+" ms since previous"}</span></div>)}</div>}
        {tab==="Resolution"&&caseItem&&<div className="resolution"><div className="decision-meta"><Status value={caseItem.status}/><span>{caseItem.data.owner}</span></div>
          <h3>{title(caseItem.data.root_cause)}</h3><ul>{caseItem.data.actions.map(action=><li key={action}>{action}</li>)}</ul>
          <label htmlFor="draft-message">Communication draft</label><textarea id="draft-message" readOnly value={caseItem.data.draft} rows={7}/>
          <div className="actions"><button className="secondary" onClick={()=>void navigator.clipboard.writeText(caseItem.data.draft)
            .then(()=>setNotice("Draft copied.")).catch(()=>setActionError("Copy the draft from the text field."))}>Copy draft</button>
            {actionable&&<>
              <button className="secondary" disabled={busy} onClick={()=>void act(actionsPath,{action:"request_evidence"})}>Mark awaiting evidence</button>
              <button className="secondary" disabled={busy} onClick={()=>void act(actionsPath,{action:"revalidate"})}>Revalidate</button>
              <button className="primary" disabled={busy} onClick={()=>revision.current?.click()}><Plus size={15}/>Upload correction</button>
              <input hidden ref={revision} type="file" aria-label="Corrected invoice PDF" accept=".pdf,application/pdf"
                onChange={e=>{const file=e.target.files?.[0];if(file)void act("/cases/"+caseItem.id+"/revisions",null,file);e.target.value=""}}/>
            </>}</div></div>}
      </Panel>
    </div>
  </>
}

function RuleTable({rows}:{rows:Rule[]}) {
  const ordered=[...rows].sort((a,b)=>a.status===b.status?0:a.status==="FAIL"?-1:1)
  return <div className="table-wrap rules"><table><thead><tr><th>Rule</th><th>Result</th><th>Expected</th><th>Actual</th><th>Variance</th></tr></thead>
    <tbody>{ordered.map((rule,index)=><tr key={index}><td><strong>{title(rule.code)}</strong>
      {rule.line&&<small className="cell-detail">{rule.line}</small>}
      {rule.explanation&&<small className="cell-detail">{rule.explanation}</small>}
      {rule.action&&<small className="cell-detail">{rule.action}</small>}</td>
      <td><Status value={rule.status}/></td><td>{rule.expected||"—"}</td><td>{rule.actual??(rule.field?"Missing":"—")}
        {rule.source&&<small className="cell-detail">Page {rule.source.page}, {title(rule.source.method)}. {rule.source.text}</small>}
        {!rule.source&&rule.method&&<small className="cell-detail">Verification: {title(rule.method)}</small>}
      </td><td>{rule.variance||"—"}</td></tr>)}</tbody></table></div>
}

