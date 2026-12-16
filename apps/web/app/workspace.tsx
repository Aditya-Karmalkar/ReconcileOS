"use client"
import {useCallback,useEffect,useMemo,useState} from "react"
import {Activity,ArrowRight,Boxes,ChevronRight,CircleAlert,FlaskConical,History,LayoutDashboard,LogOut,Plus,Settings2,Shield,UploadCloud,Workflow} from "lucide-react"
import {title,transport} from "./client"
import type {Session} from "./client"
import {Brand,ErrorText,Loading} from "./ui"
import {Dashboard,DemoLab,ExceptionCenter,HistoryView,Intake} from "./operations"
import Investigation from "./investigation"
import {Analytics,AuditTrail,PolicyStudio,Procurement} from "./administration"

type Page="overview"|"intake"|"workflow"|"exceptions"|"procurement"|"history"|"policy"|"audit"|"analytics"|"lab"
const nav=[
  {caption:"Operations",items:[["overview","Overview",LayoutDashboard],["intake","Invoice intake",UploadCloud],
    ["workflow","Live workflow",Workflow],["exceptions","Exceptions",CircleAlert],["history","Invoice history",History],
    ["lab","Demo Lab",FlaskConical]] as const},
  {caption:"Workspace settings",items:[["procurement","Procurement",Boxes],["policy","Policy studio",Settings2],
    ["audit","Audit trail",Shield],["analytics","Analytics",Activity]] as const},
]
const names={overview:"Operations overview",intake:"Invoice intake",workflow:"Live workflow",exceptions:"Exception center",
  procurement:"Procurement",history:"Invoice history",policy:"Policy studio",audit:"Audit trail",analytics:"Business analytics",lab:"Demo Lab"}
const descriptions={
  overview:"Track invoice decisions and resolve exceptions across your workspace.",
  intake:"Upload supplier invoices to start document extraction and reconciliation.",
  workflow:"Inspect execution events, invoice evidence and financial decisions.",
  exceptions:"Investigate discrepancies and collect the evidence needed to revalidate.",
  history:"Search invoice records and revisit previous processing runs.",
  procurement:"Manage approved vendors, purchase orders and posted goods receipts.",
  audit:"Review recorded decisions, policy changes and reviewer actions.",
  policy:"Manage versioned approval limits and reconciliation tolerances.",
  analytics:"Measure processing performance and estimate labor impact.",
  lab:"Download fictional invoices, inspect their purchase orders, and compare expected and actual decisions.",
}

export default function Workspace() {
  const [token,setToken]=useState("")
  const [session,setSession]=useState<Session>()
  const [ready,setReady]=useState(false)
  const [error,setError]=useState("")
  const [draft,setDraft]=useState("")
  const [checking,setChecking]=useState(false)
  const [demoAvailable,setDemoAvailable]=useState<boolean|null>(null)
  const [showAccessForm,setShowAccessForm]=useState(false)
  const [page,setPage]=useState<Page>("overview")
  const [active,setActive]=useState("")
  const client=useMemo(()=>transport(token),[token])
  const connect=useCallback(async(value:string)=>{
    setChecking(true)
    try {
      const profile=await transport(value).get<Session>("/session")
      sessionStorage.setItem("reconcile-session",value)
      setSession(profile);setToken(value);setError("")
    } catch(err) {sessionStorage.removeItem("reconcile-session");setError((err as Error).message)}
    finally {setReady(true);setChecking(false)}
  },[])
  useEffect(()=>{
    let cancelled=false
    void transport("").get<{available:boolean}>("/demo").then(({available})=>{
      if(!cancelled)setDemoAvailable(available)
    }).catch(()=>{if(!cancelled)setDemoAvailable(false)})
    const saved=sessionStorage.getItem("reconcile-session")
    const sync=()=>{
      const [route,id]=location.hash.replace(/^#/,"").split("/")
      setPage(Object.hasOwn(names,route)?route as Page:"overview");setActive(id||"")
    }
    const timer=setTimeout(()=>{
      if(saved)void connect(saved)
      else setReady(true)
      sync()
    },0)
    window.addEventListener("hashchange",sync)
    return ()=>{cancelled=true;clearTimeout(timer);window.removeEventListener("hashchange",sync)}
  },[connect])
  async function launchDemo() {
    setChecking(true);setError("")
    try {
      const {token:demoToken}=await transport("").post<{token:string}>("/demo",{})
      await connect(demoToken)
    } catch(err) {
      setError((err as Error).message);setChecking(false)
    }
  }
  function go(next:Page,id="") {location.hash=next+(id?"/"+id:"");setPage(next);setActive(id)}
  const open=(id:string)=>go("workflow",id)
  function logout() {sessionStorage.removeItem("reconcile-session");setSession(undefined);setToken("");setDraft("")}
  if(!ready||(!session&&demoAvailable===null))return <div className="signin"><Loading/></div>
  if(!session)return <div className="signin"><div className="sign-card"><Brand/>
    <h1>{demoAvailable?"Try ReconcileOS":"Access your workspace"}</h1>
    <p>{demoAvailable?"Open a private demo with fictional invoices and purchase orders.":"Enter the access token issued for your organization."}</p>
    {demoAvailable&&<div className="demo-entry">
      <button className="primary" disabled={checking} onClick={()=>void launchDemo()}>{checking?"Opening workspace…":"Launch demo"}</button>
      <button className="text-button" disabled={checking} aria-expanded={showAccessForm}
        onClick={()=>setShowAccessForm(!showAccessForm)}>Sign in to an existing workspace</button>
    </div>}
    <ErrorText value={error}/>
    {(!demoAvailable||showAccessForm)&&<form onSubmit={event=>{event.preventDefault();void connect(draft.trim())}}>
      <label htmlFor="token">Workspace access token</label><input id="token" type="password" value={draft}
        onChange={event=>setDraft(event.target.value)} autoComplete="off" required/>
      <button className="primary" disabled={checking}>{checking?"Connecting…":"Open workspace"}<ArrowRight size={16}/></button>
    </form>}</div></div>
  const canUpload=session.role!=="auditor"
  const admin=session.role==="admin"
  const canReview=admin||session.role==="reviewer"
  const demo=session.tenant.startsWith("demo-")
  return <div className="shell workspace-shell">
    <aside className="sidebar"><Brand/><div className="workspace-label"><span className="workspace-glyph"><Boxes size={15}/></span>
      <div><strong>{demo?"Demo workspace":session.tenant}</strong><small>Accounts payable</small></div></div>
      <nav aria-label="Workspace">{nav.map(group=><div className="nav-group" key={group.caption}><p>{group.caption}</p>
        {group.items.filter(([id])=>id!=="lab"||demo).map(([id,label,Icon])=><a href={"#"+id} aria-current={page===id?"page":undefined}
          className={page===id?"selected":""} key={id}><Icon size={17}/>{label}</a>)}</div>)}</nav>
      <button className="profile" onClick={logout} aria-label="Sign out"><span className="avatar">{session.actor.slice(0,2).toUpperCase()}</span>
        <span><strong>{session.actor}</strong><small>{title(session.role)}</small></span><LogOut size={16}/></button>
    </aside>
    <main className="main"><header className="top"><span>Workspace</span><ChevronRight size={13}/><strong>{names[page]}</strong>
      {demo&&<span className="sandbox">Demo data</span>}</header>
      <div className="page"><div className="page-heading"><div><h1>{names[page]}</h1><p>{descriptions[page]}</p></div>
        {page==="overview"&&canUpload&&<button className="primary" onClick={()=>go("intake")}><Plus size={17}/>Upload invoice</button>}</div>
        {page==="overview"&&<Dashboard client={client} open={open} history={()=>go("history")} exceptions={()=>go("exceptions")}/>}
        {page==="intake"&&<Intake client={client} open={open} canUpload={canUpload}/>}
        {page==="workflow"&&(active?<Investigation key={active} client={client} id={active} open={open} canReview={canReview} back={()=>go("workflow")}/>:<HistoryView client={client} open={open} workflow/>)}
        {page==="exceptions"&&<ExceptionCenter client={client} open={open}/>}
        {page==="history"&&<HistoryView client={client} open={open}/>}
        {page==="procurement"&&<Procurement client={client} admin={admin}/>}
        {page==="policy"&&<PolicyStudio client={client} admin={admin}/>}
        {page==="audit"&&<AuditTrail client={client}/>}
        {page==="analytics"&&<Analytics client={client}/>}
        {page==="lab"&&<DemoLab key={session.tenant} client={client} canUpload={canUpload} open={open}
          reset={demoAvailable&&session.tenant.startsWith("demo-guest-")?launchDemo:undefined} resetting={checking} sessionError={error}/>}
      </div></main>
  </div>
}

