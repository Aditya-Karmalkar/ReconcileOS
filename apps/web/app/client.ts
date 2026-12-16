export type StageEvent = {seq:number; stage:string; at:string; detail:{previous_stage_ms?:number; message?:string; provider?:string; model_verified_fields?:number}}
export type Rule = {code:string;status:string;severity:string;action:string|null;expected:string|null;actual:string|null;variance:string|null;line:string|null;field?:string;explanation?:string;source?:Source|null;method?:string|null}
export type Decision = {id:string;outcome:string;rules:Rule[];reason_codes:string[];actions:string[];allocation_ids:string[];policy_version:string;reviewer:string|null}
export type Case = {id:string;run:string;status:string;created:string;data:{owner:string;root_cause:string;draft:string;findings:Rule[];actions:string[]}}
export type Source = {page:number;text:string;method:string;box:number[]|null}
export type Candidate = {id:string;reference:string;score:number;remaining_net:string;basis:Record<string,number>}
export type Run = {id:string;state:string;parent:string|null;document:string;file:{name:string};extraction:(Record<string,unknown>&{evidence:Record<string,Source>})|null;candidates:Candidate[]|null;case:Case|null;decision:Decision|null;events:StageEvent[];error:string|null}
export type InvoiceRow = {id:string;name:string;number:string|null;vendor:string|null;gross:string|null;currency:string|null;state:string;outcome:string|null;created:string}
export type Metrics = {runs:number;completed:number;outcomes:Record<string,number>;open_cases:number;median_ms:number|null;average_ms:number|null;touchless_rate:number;blocked_exposure:string;duplicate_attempts:number;exception_trend:Record<string,number>;median_resolution_seconds:number|null}
export type Sample = {file:string;label:string;outcome:string;fixture_setup:string|null;po_references?:string[]}
export type Session = {tenant:string;actor:string;role:string}
export type Master = {id:string;vendor?:string;po?:string;data:Record<string,string|Record<string,string>[]>;allocations?:Record<string,string>[]}
export type Audit = {id:string;actor:string;action:string;target:string;at:string}
export type Policy = {id:string;status:string;created:string;data:Record<string,string>}
export const stages = ["QUEUED","EXTRACTING","VALIDATING","MATCHING","RECONCILING","DECIDING","COMPLETED"]
export const terminal = ["COMPLETED","FAILED_FINAL"]
export const title = (value:string) => value.toLowerCase().replaceAll("_"," ").replace(/(^|\s)\S/g,c=>c.toUpperCase())
  .replace(/\b(?:Po|Pdf|Sku|Ocr|Id|Inr)\b/g,word=>word.toUpperCase())
export const dateTime = (value:string) => new Intl.DateTimeFormat(undefined,{month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"}).format(new Date(value))
export const amount = (value:string|number) => new Intl.NumberFormat("en-IN",{style:"currency",currency:"INR",maximumFractionDigits:2}).format(Number(value))

export function transport(token:string) {
  async function response(path:string, options:RequestInit = {}) {
    const headers = new Headers(options.headers)
    headers.set("Authorization","Bearer " + token)
    const result = await fetch("/backend/v1" + path,{...options,headers,cache:"no-store"})
    if (!result.ok) {
      const body = await result.json().catch(()=>null)
      throw new Error(typeof body?.detail === "string" ? body.detail : "Request failed (" + result.status + ").")
    }
    return result
  }
  return {
    response,
    async get<T>(path:string, options?:RequestInit):Promise<T> {
      return (await response(path,options)).json()
    },
    async post<T>(path:string, data:unknown):Promise<T> {
      return (await response(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)})).json()
    },
    async upload(path:string,file:File):Promise<{run_id:string}> {
      const data = new FormData()
      data.set("file",file)
      return (await response(path,{method:"POST",body:data,
        headers:path === "/documents" ? {"Idempotency-Key":crypto.randomUUID()} : undefined})).json()
    },
  }
}

export type Client = ReturnType<typeof transport>

