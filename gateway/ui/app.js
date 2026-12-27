"use strict";
const $=id=>document.getElementById(id);
let token="",epoch=0,recordId="",sessionId="",recordNext=null,sessionNext=null,historyNext=null,relationNext=null,fieldNext=null,stateNext=null,fieldArgs=null,searchArgs={};
const tabs=["overview","records","sessions","metrics"];
function note(message){$("notice").textContent=message}
function lock(){epoch++;token="";recordId="";sessionId="";fieldArgs=null;searchArgs={};$("token").value="";$("query").value="";$("status").value="";$("kind").replaceChildren(new Option("All",""));$("revision").value="0";$("mode").value="";$("field").value="body";$("domain").textContent="Read-only inspection";$("dashboard").hidden=true;$("login").hidden=false;$("lock").hidden=true;
 for(const id of ["cards","counts","session-counts","results","record-title","record-meta","field-text","history","relations","session-list","session-title","session-state","metrics-summary","tool-metrics"])$(id).replaceChildren();
 $("record-detail").hidden=true;$("session-detail").hidden=true;for(const id of ["more-records","more-field","more-history","more-relations","more-sessions","more-state"])$(id).hidden=true;note("Locked.");}
async function api(op,data={}){
 const generation=epoch;
 const response=await fetch("/ui/api/"+op,{method:"POST",headers:{"Authorization":"Bearer "+token,"Content-Type":"application/json"},body:JSON.stringify(data),cache:"no-store",credentials:"omit",redirect:"error"});
 if(generation!==epoch)throw Error("Inspection locked");
 if(response.status===401){lock();throw Error("Authentication failed")}
 if(!response.ok)throw Error("Inspection request failed ("+response.status+")");
 const value=await response.json();if(generation!==epoch)throw Error("Inspection locked");return value;
}
function safe(fn){return async event=>{if(event)event.preventDefault();const generation=epoch;try{note("");await fn(event)}catch(e){if(generation===epoch||!token)note(e.message||"Request failed")}}}
function card(label,value){const d=document.createElement("div");d.className="card";const v=document.createElement("strong");v.textContent=value;const l=document.createElement("span");l.textContent=label;d.append(v,l);return d}
function table(id,columns,rows){
 const wrap=document.createElement("div");wrap.className="table-wrap";const t=document.createElement("table");const head=t.createTHead().insertRow();
 for(const col of columns){const th=document.createElement("th");th.scope="col";th.textContent=col[0];head.append(th)}
 const body=t.createTBody();for(const row of rows){const tr=body.insertRow();for(const col of columns){const td=tr.insertCell();const v=col[1](row);if(v instanceof Node)td.append(v);else td.textContent=v??""}}
 wrap.append(t);$(id).replaceChildren(wrap);if(!rows.length){const p=document.createElement("p");p.textContent="No entries.";$(id).append(p)}
}
function action(text,fn){const b=document.createElement("button");b.type="button";b.textContent=text;b.addEventListener("click",safe(fn));return b}
function fmt(n){return Number(n||0).toLocaleString()}
function pretty(v){return JSON.stringify(v,null,2)}
function next(button,offset){$(button).hidden=offset===null||offset===undefined}
async function overview(){
 const v=await api("overview");$("domain").textContent=v.pack+" · DB schema "+v.schema;
 const total=v.counts.reduce((a,r)=>a+r.count,0),resources=v.counts.filter(r=>r.kind===v.resource_kind);
 $("cards").replaceChildren(card("Knowledge records",fmt(total)),card("Resources",fmt(resources.reduce((a,r)=>a+r.count,0))),card("Pending resources",fmt(resources.filter(r=>r.status==="pending").reduce((a,r)=>a+r.count,0))),card("Database bytes",fmt(v.database_bytes)));
 $("kind").replaceChildren(new Option("All",""),...v.kinds.map(k=>new Option(k,k)));
 table("counts",[["Kind",r=>r.kind],["Status",r=>r.status],["Count",r=>fmt(r.count)]],v.counts);
 table("session-counts",[["Mode",r=>r.mode],["State",r=>r.finalized?"Finalized":"Open"],["Count",r=>fmt(r.count)]],v.sessions);
}
async function search(offset=0){
 $("record-detail").hidden=true;recordId="";
 if(!offset)searchArgs={query:$("query").value,kind:$("kind").value,status:$("status").value};
 const v=await api("search",{...searchArgs,offset});recordNext=v.next_offset;next("more-records",recordNext);
 table("results",[["Record",r=>action(r.id,()=>openRecord(r.id))],["Summary",r=>r.summary],["Status",r=>r.status],["Freshness",r=>r.freshness],["Rev",r=>r.revision]],v.items);
 if(!v.items.length&&v.required_budget){next("more-records",null);note("This result exceeds the inspection page budget. Narrow the search.")}
}
async function openRecord(id){
 recordId=id;const v=await api("record",{id});if(recordId!==id)return;
 $("record-detail").hidden=false;$("record-title").textContent=id;$("record-meta").textContent=pretty(v.items[0]||v);
 $("revision").value=v.items[0]?.revision||0;$("field").value="body";$("field-text").textContent="";
 await Promise.all([loadField(),loadHistory(),loadRelations()]);
}
async function loadField(offset=0){
 const id=recordId;if(!offset){fieldArgs={id,revision:Number($("revision").value),field:$("field").value};$("field-text").textContent=""}
 const args=fieldArgs;const v=await api("field",{...args,offset});if(recordId!==id||fieldArgs!==args)return;
 if(!v.missing){args.revision=v.revision;$("revision").value=v.revision}
 $("field-text").textContent+=v.missing?"Record or revision not found":v.text;
 fieldNext=v.next_offset;next("more-field",fieldNext);
}
async function loadHistory(offset=0){
 const id=recordId;const v=await api("history",{id,offset});if(recordId!==id)return;
 historyNext=v.next_offset;next("more-history",historyNext);
 table("history",[["Revision",r=>action(String(r.revision),()=>{$("revision").value=r.revision;return loadField()})],["Status",r=>r.status],["Summary",r=>r.summary],["Updated",r=>r.updated_at]],v.items);
}
async function loadRelations(offset=0){
 const id=recordId;const v=await api("relations",{id,offset});if(recordId!==id)return;
 relationNext=v.next_offset;next("more-relations",relationNext);
 table("relations",[["From",r=>action(r.source,()=>openRecord(r.source))],["To",r=>action(r.target,()=>openRecord(r.target))],["Type",r=>r.type],["Origin",r=>r.origin]],v.items);
}
async function sessions(offset=0){
 $("session-detail").hidden=true;sessionId="";
 const v=await api("sessions",{mode:$("mode").value,offset});sessionNext=v.next_offset;next("more-sessions",sessionNext);
 table("session-list",[["Session",r=>action(r.id,()=>openSession(r.id))],["Scope",r=>r.scope],["Mode",r=>r.mode],["State",r=>r.finalized?"Finalized":"Open"],["Rev",r=>r.revision],["Updated",r=>r.updated_at]],v.items);
}
async function openSession(id){sessionId=id;$("session-detail").hidden=false;$("session-title").textContent=id;$("session-state").textContent="";await loadState()}
async function loadState(offset=0){const id=sessionId;const v=await api("session",{id,offset});if(sessionId!==id)return;const value={session:v.session,items:v.items,missing:v.missing,required_budget:v.required_budget};$("session-state").textContent=pretty(value);stateNext=v.next_offset;next("more-state",stateNext);if(v.required_budget)next("more-state",null)}
async function metrics(){
 const v=await api("metrics");const sum=k=>v.tools.reduce((a,r)=>a+r[k],0);
 $("metrics-summary").replaceChildren(card("Calls",fmt(sum("calls"))),card("Errors",fmt(sum("errors"))),card("Request bytes",fmt(sum("request_bytes"))),card("Response bytes",fmt(sum("response_bytes"))),card("Known revisions omitted",fmt(sum("known_omitted"))),card("Returned items",fmt(sum("returned_items"))));
 table("tool-metrics",[["Tool",r=>r.tool],["Calls",r=>fmt(r.calls)],["Errors",r=>fmt(r.errors)],["Request B",r=>fmt(r.request_bytes)],["Response B",r=>fmt(r.response_bytes)],["Mean ms",r=>(r.elapsed_us/Math.max(1,r.calls)/1000).toFixed(2)],["Omitted",r=>fmt(r.known_omitted)]],v.tools);
}
async function tab(name){for(const t of tabs)$(t).hidden=t!==name;for(const b of document.querySelectorAll("[data-tab]"))b.setAttribute("aria-current",String(b.dataset.tab===name));if(name==="overview")await overview();if(name==="records")await search();if(name==="sessions")await sessions();if(name==="metrics")await metrics()}
$("login-form").addEventListener("submit",safe(async()=>{token=$("token").value;$("token").value="";epoch++;await overview();$("login").hidden=true;$("dashboard").hidden=false;$("lock").hidden=false;await tab("overview")}));
$("lock").addEventListener("click",lock);for(const b of document.querySelectorAll("[data-tab]"))b.addEventListener("click",safe(()=>tab(b.dataset.tab)));
$("search-form").addEventListener("submit",safe(()=>search()));$("more-records").addEventListener("click",safe(()=>search(recordNext)));$("load-field").addEventListener("click",safe(()=>loadField()));$("more-field").addEventListener("click",safe(()=>loadField(fieldNext)));$("more-history").addEventListener("click",safe(()=>loadHistory(historyNext)));$("more-relations").addEventListener("click",safe(()=>loadRelations(relationNext)));$("mode").addEventListener("change",safe(()=>sessions()));$("more-sessions").addEventListener("click",safe(()=>sessions(sessionNext)));$("more-state").addEventListener("click",safe(()=>loadState(stateNext)));$("refresh-metrics").addEventListener("click",safe(metrics));
window.addEventListener("pagehide",lock);
