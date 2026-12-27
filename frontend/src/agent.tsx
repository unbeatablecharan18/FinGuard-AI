import {useState,type ReactNode} from 'react';
import {Activity,AlertCircle,ArrowRight,Bot,Check,CheckCircle2,ChevronDown,Clock3,FileSearch,Fingerprint,LoaderCircle,Network,Play,ScanSearch,ShieldCheck,UserCheck,Zap} from 'lucide-react';
import type {DemoCase,Evidence,Investigation,Trace,Transaction} from './types';
import {Card,Empty,ErrorBox,RiskBadge,TextValue} from './components';
import {cut,dateTime,money,pct,recommendations,title,toolNames} from './format';
import {RelationshipGraph} from './graph';
import {API,request} from './api';
import {Explanation,MemoryFeedback,RecoveryPanel,MultiHop} from './intelligence';

export type RunState='idle'|'running'|'done'|'error'|'cancelled';
export interface WorkspaceProps {
 canAct:boolean;canInvestigate:boolean;canCancel:boolean;onCancel:()=>void;onOpenCase:(s:{id:string;transaction_id:string})=>void;onAsk:()=>void;
 cases:DemoCase[];transaction:Transaction|null;result:Investigation|null;trace:Trace[];evidence:Evidence[];
 state:RunState;error:string;stored:boolean;eventCount:number;planner:string;
 onSelect:(t:Transaction)=>void;onRun:()=>void;onReview:(result:Investigation)=>void;onBrowse:()=>void
}
const TOOL_ICONS:Record<string,typeof Activity>={model_screen:ScanSearch,behavior_profile:Activity,velocity:Zap,device_geo:Fingerprint,recipient_network:Network,network_patterns:Network,verify:ShieldCheck};
function TraceTimeline({trace,state,stored,eventCount}:{trace:Trace[];state:RunState;stored:boolean;eventCount:number}){
 return <Card className="trace-card" title="Agent activity" subtitle={stored?'Saved execution trace':state==='running'?'Receiving actual tool events from the server':'Tool execution and verified evidence'} action={<span className={'status-badge '+(state==='running'?'live':state==='done'?'complete':'idle')}><span className="status-dot"/>{state==='running'?'Live':state==='done'?(stored?'Saved':'Complete'):state==='cancelled'?'Cancelled':'Ready'}</span>}>
 {trace.length===0?<Empty icon={Bot} title={state==='running'?'Agent starting…':'Ready to investigate'}>{state==='running'?'Waiting for the first tool event.':'Start the selected transaction to observe the agent’s adaptive investigation.'}</Empty>:
  <div className="timeline" aria-live="polite">{trace.map((step,i)=>{const Icon=TOOL_ICONS[step.tool]??Activity;return <div className={'trace-step '+step.status} key={step.step}><div className="trace-icon"><Icon size={18}/></div><div className="trace-content"><div className="trace-top"><strong>{toolNames[step.tool]??title(step.tool)}</strong><span className={'step-status '+step.status}>{step.status==='running'?<LoaderCircle className="spin" size={13}/>:step.status==='completed'?<CheckCircle2 size={14}/>:<AlertCircle size={14}/>} {step.status==='running'?'Running':step.status==='completed'?'Completed':'Failed'}</span></div><p>{step.summary??step.reason}</p><div className="trace-meta"><span>{step.agent??"Agent"}</span><span>{title(step.planner)}</span>{step.duration_ms!==undefined&&<span>{step.duration_ms.toFixed(1)} ms</span>}<span>Step {i+1}{step.attempt&&step.attempt>1?" · retry "+step.attempt:""}</span></div></div></div>})}</div>}
 <div className="trace-footer"><span><Activity size={14}/>{stored?'Persisted trace':eventCount?eventCount+' received events':'Awaiting execution'}</span><span>{trace.filter(t=>t.status==='completed').length} tools completed</span></div>
 </Card>
}
function EvidenceCard({item}:{item:Evidence}){
 const Icon=TOOL_ICONS[item.tool]??FileSearch;
 return <details className="evidence-item"><summary><span className="evidence-icon"><Icon size={18}/></span><div><strong>{toolNames[item.tool]??title(item.tool)}</strong><p>{item.summary}</p></div><span className="evidence-id">{item.id}</span><ChevronDown className="details-chevron" size={17}/></summary>
 <div className="evidence-body">{item.signals.length>0&&<div className="signal-list">{item.signals.map(s=><div key={s.code}><span><strong>{title(s.code)}</strong><small>{s.description}</small></span><b>+{s.weight} pts</b></div>)}</div>}
  <div className="detail-grid">{Object.entries(item.details).filter(([k,v])=>k!=='graph'&&k!=='observed_features'&&(v===null||['string','number','boolean'].includes(typeof v))).map(([k,v])=><TextValue key={k} label={title(k)} value={typeof v==='boolean'?(v?'Yes':'No'):typeof v==='number'?Number.isInteger(v)?String(v):v.toFixed(4):String(v??'—')}/>)}</div>
  <div className="references"><span>Referenced transactions ({item.references.length})</span><div>{item.references.map(id=><code key={id}>{id}</code>)}</div></div>
  {item.limitations.map((l,i)=><p key={i} className="note">{l}</p>)}</div>
 </details>
}
function ResultPanel({result,onReview,canAct}:{canAct:boolean;result:Investigation;onReview:(r:Investigation)=>void}){
 const [note,setNote]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('');
 async function submit(status:string){
  if(!window.confirm('Save this review decision? It cannot be changed from this console.'))return;
  setBusy(true);setError('');try{const saved=await request<Investigation>(API+'/investigations/'+result.id+'/review',{method:'POST',body:JSON.stringify({status,note:note.trim()})});onReview(saved)}catch(e){setError((e as Error).message)}finally{setBusy(false)}
 }
 return <div className="result-grid">
 <Card title="Investigation outcome" subtitle={'Saved '+dateTime(result.created_at)+' IST'} action={<RiskBadge risk={result.risk_level}/>}>
  <div className="outcome-top"><div className={'score-ring '+result.risk_level} style={{'--score':result.risk_points+'%'} as React.CSSProperties}><div><strong>{result.risk_points}</strong><span>risk points</span></div></div><div className="outcome-copy"><h3>{recommendations[result.recommendation]??title(result.recommendation)}</h3><p>{result.risk_level==='inconclusive'?'Evidence was incomplete or verification failed.':result.human_review_required?'Observed patterns warrant evaluation by an authorized reviewer.':'No elevated risk was identified by the completed synthetic checks.'}</p><span className={'verification '+(result.verified?'verified':'unverified')}>{result.verified?<ShieldCheck size={16}/>:<AlertCircle size={16}/>} {result.verified?'Evidence references verified':'Verification incomplete'}</span></div></div>
  <div className="outcome-stats"><TextValue label={result.model_probability==null?"Legacy model score":"Synthetic-calibrated probability"} value={pct(result.model_probability??result.model_score)}/><TextValue label="Screening threshold" value={pct(result.model_threshold)}/><TextValue label="Tool checks" value={result.trace.length}/><TextValue label="Execution time" value={result.elapsed_ms.toFixed(0)+' ms'}/></div>
  <p className="note">Risk points are heuristic weights; the model probability is calibrated only on fictional transactions, not real-world fraud.</p>
  {result.signals.length>0?<div className="signal-list final-signals">{result.signals.map(s=><div key={s.code}><span><strong>{title(s.code)}</strong><small>{s.description}</small></span><b>+{s.weight} pts</b><div className="risk-meter" aria-label={s.weight+" risk points"}><i style={{width:s.weight+"%"}}/></div></div>)}</div>:<div className="clean-result"><CheckCircle2 size={17}/> No weighted risk signals from executed tools.</div>}
  <a className="button secondary full" href={API+"/investigations/"+result.id+"/report.pdf"}>Download PDF evidence report</a>
 </Card>
 <Card title="Human review" subtitle="Record a review decision; no payment or account action is taken.">
  {result.review.review_status==='pending'&&!canAct?<p>Only signed-in analysts can save review decisions.</p>:result.review.review_status==='pending'?<div className="review-form"><span className="review-indicator"><Clock3 size={15}/> {result.human_review_required?"Pending review":"Review optional"}</span><label htmlFor="review-note">Review note</label><textarea id="review-note" rows={4} maxLength={500} value={note} onChange={e=>setNote(e.target.value)} placeholder="Document your observation or reason for escalation…"/><span className="counter">{note.length}/500</span>{error&&<ErrorBox text={error}/>}<button className="button primary full" disabled={busy||note.trim().length<3} onClick={()=>submit('escalated_for_manual_investigation')}><UserCheck size={18}/> Escalate for manual investigation</button><button className="button secondary full" disabled={busy||note.trim().length<3} onClick={()=>submit('reviewed_no_action')}><Check size={18}/> Mark reviewed · no action</button></div>:
  <div className="review-complete"><CheckCircle2 size={25}/><h3>{result.review.review_status==='reviewed_no_action'?'Reviewed · no action':'Escalated for investigation'}</h3><p>{result.review.review_note}</p>{result.review.reviewed_at&&<small>{dateTime(result.review.reviewed_at)} IST</small>}<p className="note">The review is stored separately from the original evidence.</p></div>}
 </Card>
 </div>
}
export function AgentWorkspace(props:WorkspaceProps){
 const {transaction:tx,result,trace,evidence,state,error,stored,eventCount,cases,planner,onSelect,onRun,onReview,onBrowse,canAct,canInvestigate,canCancel,onCancel,onOpenCase,onAsk}=props;
 const chosen=cases.find(c=>c.transaction.id===tx?.id);
 return <div className="page-stack"><div className="section-head"><div><h2>Investigation workspace</h2><p>Execute the adaptive agent, inspect its evidence and review the outcome.</p></div><span className="mini-pill"><Bot size={14}/>{planner==='llm'?'LLM-assisted planner':'Offline adaptive planner'}</span></div>
  {error&&<ErrorBox text={error}/>}
  <div className="agent-top">
   <Card title="Transaction under review" subtitle="Choose a synthetic demo or browse the ledger.">
    <label className="field-label" htmlFor="demo-select">Demo scenario</label>
    <select id="demo-select" className="full-select" disabled={state==='running'} value={chosen?.transaction.id??''} onChange={e=>{const c=cases.find(v=>v.transaction.id===e.target.value);if(c)onSelect(c.transaction)}}><option value="" disabled>{tx?'Custom ledger transaction':'Select a scenario'}</option>{cases.map(c=><option key={c.transaction.id} value={c.transaction.id}>{c.title}</option>)}</select>
    {tx?<div className="transaction-detail"><div className="tx-total"><span>Transaction amount</span><strong>{money(tx.amount)}</strong><small>{tx.id}</small></div><div className="tx-grid"><TextValue label="Sender account" value={tx.account_id}/><TextValue label="Recipient" value={tx.recipient_id}/><TextValue label="City" value={tx.city}/><TextValue label="Channel" value={tx.channel.toUpperCase()}/><TextValue label="Device" value={tx.device}/><TextValue label="Time (IST)" value={dateTime(tx.timestamp)}/></div></div>:<Empty title="Select a transaction">Choose one of the five demo scenarios or browse the ledger.</Empty>}
    <div className="workspace-actions"><button className="button primary full" disabled={!tx||state==='running'||!canInvestigate} onClick={onRun}>{state==='running'?<LoaderCircle className="spin" size={18}/>:<Play size={18} fill="currentColor"/>}{state==='running'?'Investigation running…':result?'Run new investigation':'Run investigation'}</button>{state==='running'&&<button className="button secondary full" disabled={!canCancel} onClick={onCancel}>Cancel investigation</button>}<button className="button secondary full" disabled={state==='running'} onClick={onBrowse}>Browse transaction ledger <ArrowRight size={16}/></button></div>
   </Card>
   <TraceTimeline trace={trace} state={state} stored={stored} eventCount={eventCount}/>
  </div>
  {result&&<ResultPanel key={"result-"+result.id} result={result} onReview={onReview} canAct={canAct}/>}
  {result&&canInvestigate&&<button className="button secondary" onClick={onAsk}><Bot size={17}/> Ask assistant about this case</button>}
  {result&&<Explanation key={"shap-"+result.id} result={result}/>}
  {result&&<MemoryFeedback key={"memory-"+result.id} result={result} canAct={canAct} onReview={onReview} onOpen={onOpenCase}/>}
  {result&&<RecoveryPanel result={result}/>}
  {evidence.filter(e=>e.tool==='network_patterns').map(e=><Card key={e.id} title="Circular-transfer analysis" subtitle="Observed time-ordered directed relationships"><p>{e.summary}</p><div className="cycle-path">{(e.details.cycle as string[]).map((a,i)=><span key={i}>{i>0?" → ":""}<b>{a}</b></span>)}</div><p className="note">{e.limitations[0]}</p></Card>)}
  {evidence.filter(e=>e.tool==='network_patterns').map(e=><MultiHop key={"multi-"+e.id} item={e}/>)}
  {tx&&(evidence.length>0||result)&&<RelationshipGraph key={"graph-"+(result?.id??tx.id)} evidence={evidence} transaction={tx}/>}
  {evidence.length>0&&<Card title="Evidence explorer" subtitle="Expand a tool result to inspect facts, references and limitations" action={<span className="mini-pill">{evidence.length} evidence items</span>}><div className="evidence-list">{evidence.map(e=><EvidenceCard key={e.id} item={e}/>)}</div></Card>}
  {result&&<Card title="Investigation limitations"><ul className="limitations">{result.limitations.map(l=><li key={l}>{l}</li>)}</ul></Card>}
 </div>
}
