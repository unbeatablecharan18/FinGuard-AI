import {useEffect,useRef,useState} from 'react';
import {API,request} from './api';
import {Card,ErrorBox,RiskBadge} from './components';
import {money} from './format';
import type {Investigation,Transaction,Summary} from './types';
interface Tick {scenario:string;transaction:Transaction;investigation:Investigation}
export function Simulator({onRefresh,onOpen}:{onRefresh:()=>void;onOpen:(s:Summary)=>void}){
 const [pattern,setPattern]=useState('mixed'),[running,setRunning]=useState(false),[busy,setBusy]=useState(false),[items,setItems]=useState<Tick[]>([]),[error,setError]=useState('');
 const active=useRef(false),mounted=useRef(true),timer=useRef<ReturnType<typeof setTimeout>|undefined>(undefined),lock=useRef(false);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;active.current=false;clearTimeout(timer.current)}},[]);
 async function one(loop=false){
  if(lock.current)return;lock.current=true;setBusy(true);setError('');
  try{const r=await request<Tick>(API+'/simulator/tick',{method:'POST',body:JSON.stringify({pattern})});if(mounted.current){setItems(old=>[r,...old].slice(0,25));onRefresh()}}
  catch(e){if(mounted.current){setError((e as Error).message);stop()}}
  finally{lock.current=false;if(mounted.current){setBusy(false);if(loop&&active.current)timer.current=setTimeout(()=>void one(true),1800)}}
 }
 function stop(){active.current=false;setRunning(false);clearTimeout(timer.current)}
 function start(){active.current=true;setRunning(true);void one(true)}
 return <div className="page-stack"><div className="section-head"><div><h2>Live transaction simulator</h2><p>Generate fictional scenarios and automatically investigate each new target transaction.</p></div></div>
 <Card title="Simulation control" subtitle="Local demo only. Each cycle writes actual synthetic ledger entries and saves a real agent result."><label className="field-label" htmlFor="pattern">Scenario</label><select className="full-select" id="pattern" value={pattern} disabled={running||busy} onChange={e=>setPattern(e.target.value)}>{['mixed','routine','takeover','burst','shared','cycle'].map(s=><option key={s}>{s}</option>)}</select><div className="workspace-actions"><button className="button primary" disabled={running||busy} onClick={()=>void one()}>Generate one transaction</button><button className="button secondary" disabled={busy&&!running} onClick={running?stop:start}>{running?'Pause simulation':'Start live simulation'}</button></div><p aria-live="polite">{busy?'Investigating current scenario…':running?'Waiting for next tick…':'Paused / ready'}</p>{error&&<ErrorBox text={error}/>}</Card>
 <Card title="Recent simulation activity" subtitle="Observed patterns are not ground-truth fraud labels."><div className="table-scroll"><table><thead><tr><th>Scenario</th><th>Transaction</th><th>Amount</th><th>Outcome</th><th>Evidence</th></tr></thead><tbody>{items.map(({scenario,transaction:t,investigation:r})=><tr key={r.id}><td>{scenario}</td><td>{t.id}</td><td>{money(t.amount)}</td><td><RiskBadge risk={r.risk_level}/></td><td><button className="button text-button" onClick={()=>onOpen({...r,review_status:r.review.review_status,amount:t.amount,account_id:t.account_id,recipient_id:t.recipient_id})}>Open investigation</button></td></tr>)}</tbody></table></div>{!items.length&&<p className="note">No simulation events in this session yet.</p>}</Card></div>
}
