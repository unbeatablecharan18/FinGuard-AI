import {useEffect,useState,type FormEvent} from 'react';
import {ArrowLeft,ArrowRight,Plus,Search,X,ScanSearch,ChevronLeft,ChevronRight,LoaderCircle} from 'lucide-react';
import type {Transaction,Account,Summary,Risk} from './types';
import {API,request} from './api';
import {Card,Empty,ErrorBox,Loading,InvestigationTable} from './components';
import {cut,dateTime,money} from './format';

const PAGE_SIZE=20;
export function Transactions({onSelect,onCreated,canCreate=true}:{canCreate?:boolean;onSelect:(t:Transaction)=>void;onCreated:()=>void}){
 const [filter,setFilter]=useState(''),[q,setQ]=useState(''),[page,setPage]=useState(0),[rows,setRows]=useState<Transaction[]|null>(null),[error,setError]=useState(''),[reload,setReload]=useState(0),[modal,setModal]=useState(false);
 useEffect(()=>{let active=true;setRows(null);setError('');request<Transaction[]>(API+`/transactions?limit=${PAGE_SIZE}&offset=${page*PAGE_SIZE}&q=${encodeURIComponent(q)}`).then(v=>{if(active)setRows(v)}).catch(e=>{if(active)setError(e.message)});return()=>{active=false}},[page,q,reload]);
 function search(e:FormEvent){e.preventDefault();setPage(0);setQ(filter.trim())}
 return <div className="page-stack"><div className="section-head"><div><h2>Transaction explorer</h2><p>Search the synthetic transaction ledger and select a case for investigation.</p></div>{canCreate&&<button className="button primary" onClick={()=>setModal(true)}><Plus size={18}/> Add synthetic transaction</button>}</div>
 <Card title="Transaction ledger" action={<form className="search-form" onSubmit={search}><div className="search-input"><Search size={17}/><input aria-label="Search transactions" placeholder="ID, account, recipient, city…" value={filter} maxLength={64} onChange={e=>setFilter(e.target.value)}/>{filter&&<button className="icon-button clear-search" type="button" aria-label="Clear search" onClick={()=>{setFilter('');setQ('');setPage(0)}}><X size={15}/></button>}</div><button className="button secondary small" type="submit">Search</button></form>}>
  {error?<ErrorBox text={error} retry={()=>setReload(x=>x+1)}/>:!rows?<Loading/>:rows.length===0?<Empty title="No matching transactions">Try another transaction, account, recipient or city.</Empty>:<>
   <div className="table-scroll"><table><thead><tr><th>Transaction ID</th><th>Account / recipient</th><th>Amount</th><th>City</th><th>Channel</th><th>Time (IST)</th><th>Action</th></tr></thead><tbody>{rows.map(t=><tr key={t.id}><td><strong className="mono">{cut(t.id,28)}</strong></td><td>{t.account_id}<span className="table-sub">{t.recipient_id}</span></td><td className="numeric">{money(t.amount)}</td><td>{t.city}</td><td><span className="mini-pill">{t.channel.toUpperCase()}</span></td><td className="muted nowrap">{dateTime(t.timestamp)}</td><td><button className="button secondary small" onClick={()=>onSelect(t)}><ScanSearch size={15}/> Investigate</button></td></tr>)}</tbody></table></div>
   <div className="pagination"><span>{page*PAGE_SIZE+1}–{page*PAGE_SIZE+rows.length}{q?' matching results':''}</span><div><button className="icon-button" disabled={page===0} aria-label="Previous page" onClick={()=>setPage(p=>p-1)}><ChevronLeft size={18}/></button><span>Page {page+1}</span><button className="icon-button" disabled={rows.length<PAGE_SIZE} aria-label="Next page" onClick={()=>setPage(p=>p+1)}><ChevronRight size={18}/></button></div></div>
  </>}
 </Card>
 {modal&&<NewTransaction onClose={()=>setModal(false)} onSuccess={t=>{setModal(false);setReload(x=>x+1);onCreated();onSelect(t)}}/>}
 </div>
}
function NewTransaction({onClose,onSuccess}:{onClose:()=>void;onSuccess:(t:Transaction)=>void}){
 const [accounts,setAccounts]=useState<Account[]>([]),[account,setAccount]=useState(''),[recipient,setRecipient]=useState('MER-DEMO-NEW'),[amount,setAmount]=useState('25000'),[city,setCity]=useState('Hyderabad'),[device,setDevice]=useState(''),[channel,setChannel]=useState('upi'),[busy,setBusy]=useState(false),[error,setError]=useState('');
 useEffect(()=>{let active=true;request<Account[]>(API+'/accounts?limit=100').then(v=>{if(active){setAccounts(v);if(v[0])choose(v[0])}}).catch(e=>{if(active)setError(e.message)});return()=>{active=false}},[]);
 function choose(a:Account){setAccount(a.id);setCity(a.home_city);setDevice(a.usual_device)}
 async function submit(e:FormEvent){e.preventDefault();setBusy(true);setError('');try{const t=await request<Transaction>(API+'/transactions',{method:'POST',body:JSON.stringify({account_id:account,recipient_id:recipient,amount:Number(amount),city,device,channel})});onSuccess(t)}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 return <div className="modal-backdrop" onClick={()=>!busy&&onClose()}><div className="modal" role="dialog" aria-modal="true" aria-label="Add synthetic transaction" onClick={e=>e.stopPropagation()}><div className="modal-header"><div><h2>Add synthetic transaction</h2><p>Use fictional identifiers only.</p></div><button className="icon-button" disabled={busy} onClick={onClose} aria-label="Close"><X size={20}/></button></div><form className="form-grid" onSubmit={submit}>
 <label>Account<select required value={account} onChange={e=>{const a=accounts.find(x=>x.id===e.target.value);if(a)choose(a)}}><option value="" disabled>Choose account</option>{accounts.map(a=><option key={a.id} value={a.id}>{a.id} · {a.home_city}</option>)}</select></label>
 <label>Recipient ID<input required maxLength={64} pattern="[A-Za-z0-9][A-Za-z0-9_\-]{0,63}" value={recipient} onChange={e=>setRecipient(e.target.value)}/></label>
 <label>Amount (INR)<input type="number" required min=".01" max="10000000" step=".01" value={amount} onChange={e=>setAmount(e.target.value)}/></label>
 <label>City<select value={city} onChange={e=>setCity(e.target.value)}>{['Hyderabad','Mumbai','Delhi','Bengaluru','Pune','Chennai','Kolkata'].map(c=><option key={c}>{c}</option>)}</select></label>
 <label>Device ID<input required maxLength={64} pattern="[A-Za-z0-9][A-Za-z0-9_\-]{0,63}" value={device} onChange={e=>setDevice(e.target.value)}/></label>
 <label>Channel<select value={channel} onChange={e=>setChannel(e.target.value)}>{['upi','mobile','web'].map(c=><option key={c}>{c}</option>)}</select></label>
 {error&&<div className="form-full"><ErrorBox text={error}/></div>}
 <div className="modal-actions form-full"><button type="button" className="button secondary" disabled={busy} onClick={onClose}>Cancel</button><button type="submit" className="button primary" disabled={busy||!account}>{busy?<LoaderCircle className="spin" size={17}/>:<Plus size={17}/>} Create & investigate</button></div></form></div></div>
}
export function Investigations({onOpen,onNew}:{onOpen:(s:Summary)=>void;onNew:()=>void}){
 const [rows,setRows]=useState<Summary[]|null>(null),[page,setPage]=useState(0),[filter,setFilter]=useState<Risk|'all'>('all'),[error,setError]=useState(''),[reload,setReload]=useState(0);
 useEffect(()=>{let active=true;setError('');setRows(null);request<Summary[]>(API+`/investigations?limit=100&offset=${page*100}`).then(v=>{if(active)setRows(v)}).catch(e=>{if(active)setError(e.message)});return()=>{active=false}},[page,reload]);
 const filtered=rows?.filter(r=>filter==='all'||r.risk_level===filter)??[];
 return <div className="page-stack"><div className="section-head"><div><h2>Investigation history</h2><p>Review saved outcomes, evidence trails and human review decisions.</p></div><button className="button primary" onClick={onNew}><Plus size={17}/> New investigation</button></div><Card title="Saved investigations" action={<select className="filter-select" aria-label="Filter current page by risk" value={filter} onChange={e=>setFilter(e.target.value as Risk|'all')}><option value="all">All risk levels</option><option value="high">High risk</option><option value="medium">Medium risk</option><option value="low">Low risk</option><option value="inconclusive">Inconclusive</option></select>}>
 {error?<ErrorBox text={error} retry={()=>setReload(x=>x+1)}/>:rows===null?<Loading/>:<><InvestigationTable rows={filtered} onOpen={onOpen}/><div className="pagination"><span>{filtered.length} shown · risk filter applies to current page</span><div><button className="icon-button" disabled={!page} aria-label="Previous investigation page" onClick={()=>setPage(p=>p-1)}><ChevronLeft size={18}/></button><span>Page {page+1}</span><button className="icon-button" disabled={rows.length<100} aria-label="Next investigation page" onClick={()=>setPage(p=>p+1)}><ChevronRight size={18}/></button></div></div></>}</Card></div>
}
