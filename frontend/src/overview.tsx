import {Activity,ArrowRight,Clock3,Database,FileSearch,ShieldAlert,ShieldCheck,TrendingUp,Network,Fingerprint,Zap,ScanSearch} from 'lucide-react';
import {Bar,BarChart,CartesianGrid,Cell,ResponsiveContainer,Pie,PieChart,Tooltip,XAxis,YAxis} from 'recharts';
import type {Dashboard,DemoCase,Meta,Summary,Transaction,Risk,Observability} from './types';
import {Card,Kpi,InvestigationTable,Empty} from './components';
import {dateShort,money,number,pct,riskLabels} from './format';
const COLORS:Record<Risk,string>={low:'#15977f',medium:'#e7ac40',high:'#e76b71',inconclusive:'#8e99a9'};
const DEMO_ICONS=[ShieldCheck,Fingerprint,Network,Zap,ScanSearch];
export function Overview({dashboard,meta,obs,cases,onCase,onSaved,onAll}:{dashboard:Dashboard;meta:Meta;obs:Observability|null;cases:DemoCase[];onCase:(t:Transaction)=>void;onSaved:(s:Summary)=>void;onAll:()=>void}){
 const distribution=(Object.keys(dashboard.risk_counts) as Risk[]).map(risk=>({risk,name:riskLabels[risk],value:dashboard.risk_counts[risk]}));
 const total=distribution.reduce((n,d)=>n+d.value,0);
 return <div className="page-stack">
  <div className="welcome-band"><div className="welcome-main"><div className="welcome-icon"><ShieldCheck size={27}/></div><div><h2>Financial risk overview</h2><p>Investigate suspicious transactions with evidence-driven AI and human oversight.</p></div></div><button className="button primary" onClick={()=>onCase(cases[2]?.transaction??cases[0]?.transaction)} disabled={!cases.length}><FileSearch size={17}/> Start investigation <ArrowRight size={17}/></button></div>
  <div className="kpi-grid">
   <Kpi label="Transactions" value={number(dashboard.transactions)} detail={number(dashboard.accounts)+' synthetic accounts'} icon={Database}/>
   <Kpi label="Investigations" value={number(dashboard.investigations)} detail="Saved agent investigations" icon={FileSearch} tone="blue"/>
   <Kpi label="High-risk cases" value={number(dashboard.risk_counts.high)} detail="Persisted investigation outcomes" icon={ShieldAlert} tone="red"/>
   <Kpi label="Awaiting review" value={number(dashboard.awaiting_review)} detail="Cases requiring human review" icon={Clock3} tone="amber"/>
  </div>
  <div className="overview-charts">
   <Card title="Transaction activity" subtitle="Latest 14 recorded dates · UTC" action={<span className="legend-chip"><i/>Transactions</span>}>
    <div className="chart-box"><ResponsiveContainer width="100%" height="100%" minHeight={215}><BarChart data={dashboard.trend} margin={{top:8,right:6,left:-16,bottom:0}}><CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e4ebef"/><XAxis dataKey="date" tickFormatter={dateShort} axisLine={false} tickLine={false} minTickGap={20} tick={{fontSize:11,fill:'#6a7c8b'}}/><YAxis axisLine={false} tickLine={false} tick={{fontSize:11,fill:'#6a7c8b'}} allowDecimals={false}/><Tooltip labelFormatter={(v)=>dateShort(String(v))} cursor={{fill:'#e9f3f1'}} contentStyle={{border:'1px solid #dce5e8',borderRadius:9,fontSize:12}}/><Bar isAnimationActive={false} name="Transactions" dataKey="count" fill="#159783" radius={[4,4,0,0]} maxBarSize={29}/></BarChart></ResponsiveContainer></div>
    <p className="chart-foot"><TrendingUp size={15}/> Synthetic transaction counts, not detected fraud counts.</p>
   </Card>
   <Card title="Risk distribution" subtitle="Saved investigation outcomes">
    <div className="donut-content"><div className="donut">
     {total===0?<div className="empty-ring"/>:<ResponsiveContainer height="100%" width="100%"><PieChart><Pie isAnimationActive={false} data={distribution.filter(x=>x.value>0)} innerRadius="71%" outerRadius="90%" dataKey="value" nameKey="name" paddingAngle={distribution.filter(x=>x.value>0).length>1?3:0} stroke="none">{distribution.filter(x=>x.value>0).map(r=><Cell key={r.risk} fill={COLORS[r.risk]}/>)}</Pie><Tooltip contentStyle={{borderRadius:8,fontSize:12}}/></PieChart></ResponsiveContainer>}
     <div className="donut-center"><strong>{number(total)}</strong><small>investigations</small></div>
    </div><div className="risk-legend">{distribution.map(r=><div key={r.risk}><span><i style={{background:COLORS[r.risk]}}/>{r.name}</span><strong>{r.value}</strong></div>)}</div></div>
   </Card>
  </div>
  <div className="overview-bottom">
   <Card title="Recent investigations" subtitle="Saved agent activity and review status" action={<button className="button text-button small" onClick={onAll}>View all <ArrowRight size={15}/></button>}><InvestigationTable rows={dashboard.recent.slice(0,5)} onOpen={onSaved}/></Card>
   <Card title="Demo scenarios" subtitle="Start an evidence-driven investigation">
    <div className="demo-list">{cases.map((c,i)=>{const Icon=DEMO_ICONS[i]??ScanSearch;return <button className="demo-row" key={c.transaction.id} onClick={()=>onCase(c.transaction)}><span className="demo-icon"><Icon size={18}/></span><span className="demo-info"><strong>{c.title}</strong><small>{money(c.transaction.amount)} · {c.transaction.account_id}</small></span><ArrowRight size={16} className="demo-arrow"/></button>})}</div>
   </Card>
  </div>
  <Card title="Model evaluation" subtitle="Chronological holdout of synthetic transactions" action={<span className="mini-pill">Synthetic benchmark</span>}>
   <div className="metric-grid"><div><span>ROC-AUC</span><strong>{pct(meta.benchmark.roc_auc)}</strong></div><div><span>Recall</span><strong>{pct(meta.benchmark.recall)}</strong></div><div><span>Precision</span><strong>{pct(meta.benchmark.precision)}</strong></div><div><span>Test transactions</span><strong>{number(meta.benchmark.test_count)}</strong></div></div>
   <div className="metric-grid"><div><span>Alert rate</span><strong>{pct(meta.benchmark.alert_rate)}</strong></div><div><span>3-fold temporal CV AUC</span><strong>{pct(meta.benchmark.cv_mean_roc_auc)}</strong></div><div><span>Brier score</span><strong>{meta.benchmark.brier_score.toFixed(4)}</strong></div><div><span>Raw Brier score</span><strong>{meta.benchmark.raw_test_brier_score.toFixed(4)}</strong></div></div>
   <p className="note">The benchmark is synthetic only. Calibration and threshold tuning use separate synthetic partitions; real-world evaluation is pending.</p>
  </Card>
  {obs&&<Card title="System observability" subtitle="Latest 1,000 persisted investigations; active streams are process-local"><div className="metric-grid"><div><span>Model / frontend</span><strong>{obs.model} / {obs.frontend}</strong></div><div><span>Mean duration</span><strong>{obs.average_duration_ms.toFixed(1)} ms</strong></div><div><span>Tool failure rate</span><strong>{pct(obs.tool_failure_rate)}</strong></div><div><span>Active / cancelled</span><strong>{obs.active_streams} / {obs.cancelled_since_start}</strong></div></div></Card>}
 </div>
}
