import {lazy,Suspense,useCallback,useEffect,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {Activity,ArrowLeftRight,Bell,Bot,MessageCircle,ChevronRight,ExternalLink,FileSearch,LayoutDashboard,Menu,Plus,RefreshCw,Shield,ShieldCheck,X} from 'lucide-react';
import {API,request,streamInvestigation} from './api';
import type {Dashboard,DemoCase,Evidence,Investigation,Meta,Page,Summary,Trace,Transaction,Session,Observability,Notifications} from './types';
const Overview=lazy(()=>import('./overview').then(m=>({default:m.Overview})));
const Transactions=lazy(()=>import('./transactions').then(m=>({default:m.Transactions})));
const Investigations=lazy(()=>import('./transactions').then(m=>({default:m.Investigations})));
const Assistant=lazy(()=>import('./assistant').then(m=>({default:m.Assistant})));
const NotificationCenter=lazy(()=>import('./assistant').then(m=>({default:m.NotificationCenter})));
const Simulator=lazy(()=>import('./simulator').then(m=>({default:m.Simulator})));
import type {RunState} from './agent';
const AgentWorkspace=lazy(()=>import('./agent').then(m=>({default:m.AgentWorkspace})));
import {ErrorBox,Loading,SafetyNote} from './components';
import './styles.css';

const NAV=[{id:'overview',label:'Overview',icon:LayoutDashboard},{id:'transactions',label:'Transactions',icon:ArrowLeftRight},{id:'investigations',label:'Investigations',icon:FileSearch},{id:'agent',label:'Agent workspace',icon:Bot},{id:'simulator',label:'Live simulator',icon:Activity},{id:'assistant',label:'Investigation assistant',icon:MessageCircle},{id:'notifications',label:'Notifications',icon:Bell}] as const;
function readPage():Page{const h=location.hash.slice(1);return NAV.some(n=>n.id===h)?h as Page:'overview'}
function App(){
 const [page,setPage]=useState<Page>(readPage),[navOpen,setNavOpen]=useState(false);
 const [dashboard,setDashboard]=useState<Dashboard|null>(null),[meta,setMeta]=useState<Meta|null>(null),[cases,setCases]=useState<DemoCase[]>([]),[loading,setLoading]=useState(true),[loadError,setLoadError]=useState('');
 const [tx,setTx]=useState<Transaction|null>(null),[result,setResult]=useState<Investigation|null>(null),[trace,setTrace]=useState<Trace[]>([]),[evidence,setEvidence]=useState<Evidence[]>([]),[state,setState]=useState<RunState>('idle'),[error,setError]=useState(''),[stored,setStored]=useState(false),[eventCount,setEventCount]=useState(0);
 const [session,setSession]=useState<Session|null>(null),[obs,setObs]=useState<Observability|null>(null),[runId,setRunId]=useState(""),[password,setPassword]=useState(""),[role,setRole]=useState("analyst"),[authError,setAuthError]=useState(""),[signingIn,setSigningIn]=useState(false);
 const [notices,setNotices]=useState<Notifications|null>(null),[pollError,setPollError]=useState("");const noticeSeq=useRef(0);
 const refreshNotices=useCallback(async()=>{const seq=++noticeSeq.current;try{const next=await request<Notifications>(API+'/notifications');if(seq===noticeSeq.current){setNotices(next);setPollError("")}}catch(e){if(seq===noticeSeq.current)setPollError("Notifications may be stale: "+(e as Error).message)}},[]);
 useEffect(()=>{if(!session?.role)return;void refreshNotices();const timer=window.setInterval(()=>void refreshNotices(),10000);return()=>window.clearInterval(timer)},[session?.role,refreshNotices]);
 const busy=useRef(false);const initial=useRef(false);const refreshId=useRef(0);
 const refresh=useCallback(async()=>{const id=++refreshId.current;setLoadError('');setLoading(true);try{const [d,m,c,o]=await Promise.all([request<Dashboard>(API+'/dashboard'),request<Meta>(API+'/meta'),request<DemoCase[]>(API+'/demo/cases'),request<Observability>(API+'/observability')]);if(id!==refreshId.current)return;setDashboard(d);setMeta(m);setCases(c);setObs(o);if(!initial.current){initial.current=true;setTx(c[2]?.transaction??c[0]?.transaction??null)}}catch(e){if(id===refreshId.current)setLoadError((e as Error).message)}finally{if(id===refreshId.current)setLoading(false)}},[]);
 useEffect(()=>{request<Session>(API+'/auth/session').then(s=>{setSession(s);if(s.role)void refresh()}).catch(e=>{setAuthError(e.message);setLoading(false)});const change=()=>setPage(readPage());window.addEventListener('hashchange',change);return()=>window.removeEventListener('hashchange',change)},[refresh]);
 function navigate(p:Page){location.hash=p;setPage(p);setNavOpen(false);window.scrollTo({top:0,behavior:'instant'})}
 function reset(t:Transaction){setTx(t);setResult(null);setTrace([]);setEvidence([]);setError('');setState('idle');setStored(false);setEventCount(0)}
 function select(t:Transaction){if(busy.current){navigate('agent');return}reset(t);navigate('agent')}
 function newInvestigation(){if(busy.current){navigate('agent');return}const t=cases[2]?.transaction??cases[0]?.transaction;if(t)reset(t);navigate('agent')}
 async function openSaved(s:Pick<Summary,"id"|"transaction_id">){
  if(busy.current){navigate('agent');return}
  busy.current=true;setError('');setState('idle');setTx(null);setResult(null);setTrace([]);setEvidence([]);setEventCount(0);setStored(true);navigate('agent');
  try{const [r,t]=await Promise.all([request<Investigation>(API+'/investigations/'+s.id),request<Transaction>(API+'/transactions/'+s.transaction_id)]);setTx(t);setResult(r);setTrace(r.trace);setEvidence(r.evidence);setState('done')}
  catch(e){setError((e as Error).message);setState('error')}finally{busy.current=false}
 }
 async function run(){
  if(!tx||busy.current)return;busy.current=true;setResult(null);setTrace([]);setEvidence([]);setEventCount(0);setStored(false);setError('');setState('running');setRunId('');
  try{
   await streamInvestigation(tx.id,evt=>{
    if(evt.type==='heartbeat')return;
    setEventCount(evt.sequence);
    if(evt.type==='run_started')setRunId(evt.data.run_id);
    if(evt.type==='run_cancelled')setState('cancelled');
    if(evt.type==='tool_started')setTrace(old=>[...old.filter(t=>t.step!==evt.data.step),evt.data].sort((a,b)=>a.step-b.step));
    if(evt.type==='tool_finished'){const {trace:t,evidence:e}=evt.data;setTrace(old=>[...old.filter(x=>x.step!==t.step),t].sort((a,b)=>a.step-b.step));if(e)setEvidence(old=>[...old.filter(x=>x.id!==e.id),e]);}
    if(evt.type==='run_finished'){setResult(evt.data);setTrace(evt.data.trace);setEvidence(evt.data.evidence);setState('done')}
   });void refresh();void refreshNotices();
  }catch(e){setError((e as Error).message);setState('error');void refresh()}finally{busy.current=false;setRunId('')}
 }
 async function cancel(){if(!runId)return;try{await request(API+'/investigations/runs/'+runId+'/cancel',{method:'POST',body:'{}'})}catch(e){setError((e as Error).message)}}
 function reviewed(r:Investigation){setResult(r);void refresh();void refreshNotices()}
 async function guestLogin(){if(signingIn)return;setAuthError("");setSigningIn(true);try{const s=await request<Session>(API+"/auth/demo",{method:"POST",body:"{}"});setSession(s);void refresh()}catch(e){setAuthError((e as Error).message)}finally{setSigningIn(false)}}
 async function login(e:React.FormEvent){e.preventDefault();if(signingIn||!password)return;setAuthError('');setSigningIn(true);try{const s=await request<Session>(API+'/auth/login',{method:'POST',body:JSON.stringify({role,password})});setSession(s);setPassword('');void refresh()}catch(e){setAuthError((e as Error).message)}finally{setSigningIn(false)}}
 if(!session)return <main className="login-shell"><Loading/>{authError&&<ErrorBox text={authError} retry={()=>location.reload()}/>}</main>;
 if(!session.role)return <main className="login-shell"><form className="card login-card" onSubmit={login}><ShieldCheck size={36}/><h1>FinGuard AI</h1><p>Sign in to the synthetic investigation console.</p><label htmlFor="role">Role</label><select id="role" value={role} disabled={signingIn} aria-describedby="role-description" onChange={e=>{setRole(e.target.value);setPassword("");setAuthError("")}}><option value="analyst">Analyst</option><option value="viewer">Viewer</option></select><p className="note" id="role-description">{role==="analyst"?"Run investigations, inspect evidence, use the assistant and record reviews.":"Read saved cases, evidence and reports. Cannot modify cases."}</p><label htmlFor="password">Password</label><input id="password" type="password" autoComplete="current-password" maxLength={256} value={password} disabled={signingIn} onChange={e=>setPassword(e.target.value)} required/>{authError&&<ErrorBox text={authError}/>}<button className="button primary" disabled={signingIn||!password} aria-busy={signingIn}>{signingIn?"Signing in…":"Sign in"}</button>{session.demo_access&&<><button type="button" className="button secondary" disabled={signingIn} onClick={()=>void guestLogin()}>Try interactive demo · no login needed</button><p className="note">Guest access: run the autonomous agent, explore fictional evidence and ask the assistant. Review decisions and feedback remain analyst-only. Never enter real financial data.</p></>}<p className="note">Analyst and viewer roles require credentials from the project owner.</p></form></main>;
 const canInvestigate=session.role==='analyst'||session.role==='demo';
 const current=NAV.find(n=>n.id===page)!;
 return <div className="app-shell">
  {navOpen&&<button className="nav-overlay" aria-label="Close navigation" onClick={()=>setNavOpen(false)}/>}
  <aside className={'sidebar '+(navOpen?'open':'')}>
   <div className="brand"><span className="brand-icon"><ShieldCheck size={28}/></span><div><strong>FinGuard<span> AI</span></strong><small>Risk intelligence</small></div><button className="mobile-close icon-button" onClick={()=>setNavOpen(false)} aria-label="Close navigation"><X size={20}/></button></div>
   <nav aria-label="Main navigation"><div className="nav-caption">Workspace</div>{NAV.filter(n=>(n.id!=='simulator'||session.synthetic_creation)&&(n.id!=='assistant'||canInvestigate)).map(n=><button key={n.id} className={'nav-item '+(page===n.id?'active':'')} onClick={()=>navigate(n.id)} aria-current={page===n.id?'page':undefined}><n.icon size={19}/><span>{n.label}</span>{page===n.id&&<ChevronRight size={16} className="nav-chevron"/>}{n.id==='notifications'&&!!notices?.unread&&<span className="nav-unread">{notices.unread>99?'99+':notices.unread}</span>}{n.id==='agent'&&state==='running'&&<span className="nav-running"/>}</button>)}</nav>
   <div className="sidebar-bottom"><div className="sidebar-system"><span className={'system-dot '+(dashboard&&!loadError?'online':'')}/><div><strong>{loadError?'Connection interrupted':dashboard?'System online':'System status'}</strong><small>{session.mode==='public'?session.role+' · protected demo':'Local synthetic environment'}</small></div></div>{session.mode==='local'&&<a href="/docs" target="_blank" rel="noreferrer" className="docs-link"><FileSearch size={17}/> API documentation <ExternalLink size={14}/></a>}{session.mode==='public'&&<button className="button secondary" onClick={async()=>{await request(API+'/auth/logout',{method:'POST',body:'{}'});location.hash='overview';location.reload()}}>Sign out</button>}<div className="sidebar-footer">FinGuard AI <span>v0.4</span></div></div>
  </aside>
  <div className="main-shell">
   <header className="topbar"><div className="header-left"><button className="mobile-menu icon-button" aria-label="Open navigation" onClick={()=>setNavOpen(true)}><Menu size={23}/></button><span className="top-icon"><current.icon size={20}/></span><div><h1>{current.label}</h1><span>Financial investigation console</span></div></div><div className="top-actions"><span className="dataset-pill"><Shield size={14}/> Synthetic demo</span><button className="icon-button refresh" onClick={()=>void refresh()} title="Refresh data" aria-label="Refresh data" disabled={loading}><RefreshCw size={18} className={loading?'spin':''}/></button>{page!=='agent'&&canInvestigate&&<button className="button primary top-new" onClick={newInvestigation}><Plus size={17}/> New investigation</button>}</div></header>
   <main className="main-content">
    {loadError&&<ErrorBox text={'Unable to load backend data: '+loadError} retry={()=>void refresh()}/>}
    {!dashboard||!meta?(loading?<Loading/>:null):<Suspense fallback={<Loading/>}>
     {page==='overview'&&<Overview dashboard={dashboard} meta={meta} obs={obs} cases={cases} onCase={select} onSaved={openSaved} onAll={()=>navigate('investigations')}/>}
     {page==='transactions'&&<Transactions canCreate={session.synthetic_creation} onSelect={select} onCreated={()=>void refresh()}/>}
     {page==='investigations'&&<Investigations onOpen={openSaved} onNew={newInvestigation}/>}
     {page==='agent'&&<AgentWorkspace onOpenCase={openSaved} onAsk={()=>navigate('assistant')} canAct={session.role==='analyst'} canInvestigate={canInvestigate} canCancel={!!runId} onCancel={()=>void cancel()} cases={cases} transaction={tx} result={result} trace={trace} evidence={evidence} state={state} error={error} stored={stored} eventCount={eventCount} planner={meta.planner} onSelect={select} onRun={()=>void run()} onReview={reviewed} onBrowse={()=>navigate('transactions')}/>}
     {page==='simulator'&&session.synthetic_creation&&<Simulator onRefresh={()=>{void refresh();void refreshNotices()}} onOpen={openSaved}/>}
     {page==='assistant'&&canInvestigate&&<Assistant selectedId={result?.id} configured={!!meta.assistant_llm_configured} onOpen={openSaved}/>}
     {page==='notifications'&&<NotificationCenter pollError={pollError} data={notices} canAct={session.role==='analyst'} onRefresh={()=>void refreshNotices()} onOpen={openSaved}/>}
    </Suspense>}
    <SafetyNote/>
   </main>
  </div>
 </div>
}
createRoot(document.getElementById('root')!).render(<App/>);
