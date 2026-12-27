import {useMemo,useState} from 'react';
import {ReactFlow,Background,Controls,Handle,Position,MarkerType,type Node,type Edge,type NodeProps} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {Network,UserRound,Landmark,ArrowUpRight} from 'lucide-react';
import type {Evidence,GraphEdge,Transaction} from './types';
import {Card,Empty} from './components';
import {money,number,dateTime} from './format';

type GraphData={label:string;kind:'account'|'recipient';current:boolean;count:number;side:'left'|'right'|'center';selected:boolean};
type GNode=Node<GraphData,'accountNode'>;
function AccountNode({data}:NodeProps<GNode>){
 const Icon=data.kind==='recipient'?Landmark:UserRound;
 return <div className={'graph-node '+(data.kind==='recipient'?'recipient ':'')+(data.current?'current ':'')+(data.selected?'selected':'')}><Handle type="target" position={Position.Left} id="targetLeft"/><Handle type="target" position={Position.Right} id="targetRight"/><div className="graph-node-icon"><Icon size={16}/></div><div><strong>{data.label}</strong><small>{data.kind==='recipient'?'Recipient':data.count+' payment'+(data.count===1?'':'s')}</small></div><Handle type="source" position={data.side==='right'?Position.Left:Position.Right} id="source"/></div>
}
const nodeTypes={accountNode:AccountNode};
export function RelationshipGraph({evidence,transaction}:{evidence:Evidence[];transaction:Transaction}){
 const network=evidence.find(e=>e.tool==='recipient_network');
 const graph=network?.details.graph as {edges:GraphEdge[];truncated:boolean}|undefined;
 const edges=graph?.edges??[];const target=transaction.recipient_id;
 const [chosen,setChosen]=useState<string|null>(null);
 const [showEdges,setShowEdges]=useState(false);
 const {nodes,links}=useMemo(()=>{
  const unique=[...new Set(edges.map(e=>e.source))];const sources=unique.sort((a,b)=>(a===transaction.account_id?-1:b===transaction.account_id?1:a.localeCompare(b)));
  const half=Math.ceil(sources.length/2),h=Math.max(1,half)*82;
  const targetId='recipient:'+target;
  const ns:GNode[]=[{id:targetId,type:'accountNode',position:{x:310,y:h/2-28},data:{label:target,kind:'recipient',current:true,count:edges.length,side:'center',selected:chosen===targetId}}];
  const es:Edge[]=[];
  sources.forEach((source,i)=>{
   const right=i>=half,idx=right?i-half:i;const groupCount=right?sources.length-half:half;
   const sourceEdges=edges.filter(e=>e.source===source);const hasCurrent=sourceEdges.some(e=>e.transaction_id===transaction.id);
   const id='account:'+source;const top=(h-groupCount*82)/2;
   ns.push({id,type:'accountNode',position:{x:right?620:0,y:top+idx*82},data:{label:source,kind:'account',current:hasCurrent,count:sourceEdges.length,side:right?'right':'left',selected:chosen===id}});
   es.push({id:'edge:'+source,source:id,target:targetId,sourceHandle:'source',targetHandle:right?'targetRight':'targetLeft',type:'smoothstep',animated:false,
    label:sourceEdges.length>1?String(sourceEdges.length)+' tx':undefined,
    style:{stroke:hasCurrent?'#078176':'#8ea4b7',strokeWidth:hasCurrent?2.8:1.5},
    markerEnd:{type:MarkerType.ArrowClosed,color:hasCurrent?'#078176':'#8ea4b7'},
    labelStyle:{fill:'#40576b',fontSize:10},labelBgStyle:{fill:'#f7fafc'}});
  });return {nodes:ns,links:es};
 },[edges,target,transaction.id,transaction.account_id,chosen]);
 const selectedEdges=chosen?.startsWith('account:')?edges.filter(e=>e.source===chosen.slice(8)):edges;
 const selectedLabel=chosen?chosen.slice(chosen.indexOf(':')+1):target;
 if(!network||!edges.length)return <Card title="Transaction relationships" subtitle="Observed links from recipient-network evidence"><Empty icon={Network} title="No relationship evidence collected">The agent only runs this tool when its investigation calls for a recipient check. Try the shared-recipient demo to explore the network.</Empty></Card>;
 return <Card title="Transaction relationships" subtitle="Observed payment links · prior 24 hours and current transaction" action={<button className="button secondary small" onClick={()=>setShowEdges(!showEdges)}>{showEdges?'Hide payments':'View payments'}</button>}>
  <div className="graph-summary"><div><strong>{number(new Set(edges.map(e=>e.source)).size)}</strong><span>Shown accounts</span></div><div><strong>{number(edges.length)}</strong><span>Shown payments</span></div><div><strong>{money(edges.reduce((a,e)=>a+e.amount,0))}</strong><span>Shown amount</span></div></div>
  <label className="field-label" htmlFor="graph-entity">Inspect a graph entity with keyboard</label><select id="graph-entity" className="full-select" value={chosen??""} onChange={e=>setChosen(e.target.value||null)}><option value="">All shown payments</option>{nodes.map(n=><option key={n.id} value={n.id}>{n.data.label} · {n.data.kind}</option>)}</select>
  <div className="graph-frame" aria-label="Interactive recipient network graph">
   <ReactFlow key={transaction.id} nodes={nodes} edges={links} nodeTypes={nodeTypes} fitView fitViewOptions={{padding:.24,maxZoom:1}} minZoom={.18} maxZoom={2.5} nodesDraggable={false} nodesConnectable={false} elementsSelectable onNodeClick={(_,node)=>setChosen(node.id)} onPaneClick={()=>setChosen(null)} proOptions={{hideAttribution:true}}>
    <Background color="#dbe4e8" gap={20} size={1.3}/><Controls position="bottom-right" showInteractive={false}/>
   </ReactFlow>
  </div>
  <div className="graph-legend"><span><i className="graph-line current"/>Current transaction link</span><span><i className="graph-line"/>Other observed payments</span><span>Select a node to inspect links.</span></div>
  <div className="graph-selection" aria-live="polite"><div><span>Selected entity</span><strong>{selectedLabel}</strong></div><div><span>Shown payments</span><strong>{selectedEdges.length}</strong></div><div><span>Shown total</span><strong>{money(selectedEdges.reduce((a,e)=>a+e.amount,0))}</strong></div></div>
  {graph?.truncated&&<p className="note">Graph is limited to the latest 25 links. Underlying aggregate counts in the evidence use the full observed window.</p>}
  {showEdges&&<div className="table-scroll graph-payments"><table><thead><tr><th>Sender</th><th>Recipient</th><th>Amount</th><th>Time (IST)</th></tr></thead><tbody>{selectedEdges.map(e=><tr key={e.transaction_id}><td>{e.source}{e.transaction_id===transaction.id&&<ArrowUpRight size={13} className="inline-icon"/>}</td><td>{e.target}</td><td>{money(e.amount)}</td><td className="nowrap">{dateTime(e.timestamp)}</td></tr>)}</tbody></table></div>}
  <p className="note">A shared recipient is an investigation signal, not evidence of criminal coordination.</p>
 </Card>
}
