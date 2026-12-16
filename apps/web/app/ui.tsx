"use client"
import {useCallback,useEffect,useRef,useState} from "react"
import {CircleAlert,ClipboardCheck,FileText,ChevronRight} from "lucide-react"
import {amount,dateTime,title} from "./client"
import type {Client,InvoiceRow} from "./client"

export function useData<T>(client:Client,path:string) {
  const [data,setData]=useState<T>()
  const [error,setError]=useState("")
  const sequence=useRef(0)
  const refresh=useCallback(async()=>{
    const request=++sequence.current
    try {
      const next=await client.get<T>(path)
      if(request===sequence.current){setData(next);setError("")}
    } catch(err) {
      if(request===sequence.current)setError((err as Error).message)
    }
  },[client,path])
  useEffect(()=>{
    const timer=setTimeout(()=>void refresh(),0)
    const requests=sequence
    return ()=>{clearTimeout(timer);requests.current++}
  },[refresh])
  return {data,error,refresh}
}
export function Status({value}:{value:string}) {
  return <span className={"status "+value.toLowerCase()}>{title(value)}</span>
}
export function Blank({text}:{text:string}) {return <div className="blank"><FileText size={23}/><p>{text}</p></div>}
export function ErrorText({value}:{value:string}) {return value?<p className="error" role="alert"><CircleAlert size={16}/>{value}</p>:null}
export function Loading() {return <div className="loading" role="status" aria-label="Loading"><i/><i/><i/></div>}
export function Panel({label,action,children}:{label:string;action?:React.ReactNode;children:React.ReactNode}) {
  return <section className="panel"><header><h2>{label}</h2>{action}</header>{children}</section>
}
export function Brand() {return <div className="brand"><span className="mark"><ClipboardCheck size={21}/></span><strong>Reconcile<span>OS</span></strong></div>}
export function Metric({label,value,icon,hint}:{label:string;value:string|number;icon:React.ReactNode;hint:string}) {
  return <article className="metric"><header><span>{label}</span>{icon}</header><strong>{value}</strong><small>{hint}</small></article>
}
export function InvoiceTable({rows,open}:{rows:InvoiceRow[];open:(id:string)=>void}) {
  if(!rows.length)return <Blank text="No invoices match this view."/>
  return <div className="table-wrap"><table className="invoice-table"><thead><tr><th>Invoice</th><th>Vendor</th><th className="number">Gross amount</th><th>Status</th><th>Submitted</th><th/></tr></thead>
    <tbody>{rows.map(row=><tr key={row.id}><td><button className="table-link" onClick={()=>open(row.id)}><FileText size={15}/>{row.number||row.name}</button>
      {row.number&&<small className="cell-detail">{row.name}</small>}</td><td>{row.vendor||"—"}</td><td className="number">
        {row.gross?(row.currency==="INR"?amount(row.gross):[row.currency,row.gross].filter(Boolean).join(" ")):"—"}</td>
      <td><Status value={row.outcome||row.state}/></td><td>{dateTime(row.created)}</td>
      <td><button className="icon-button" aria-label={"Open "+(row.number||row.name)} onClick={()=>open(row.id)}><ChevronRight size={16}/></button></td></tr>)}</tbody></table></div>
}
export function GenericTable({rows}:{rows:Record<string,string>[]}) {
  if(!rows.length)return <Blank text="No records available."/>
  const columns=Object.keys(rows[0])
  return <div className="table-wrap"><table><thead><tr>{columns.map(key=><th key={key}>{title(key)}</th>)}</tr></thead>
    <tbody>{rows.map((row,index)=><tr key={index}>{columns.map(key=><td key={key}>{row[key]}</td>)}</tr>)}</tbody></table></div>
}

