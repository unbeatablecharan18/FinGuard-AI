import type {StreamEvent} from './types';
export const API='/api/v1';
function message(data:unknown):string{
 if(typeof data==='string')return data;
 if(Array.isArray(data))return data.map(x=>typeof x==='object'&&x&&'msg' in x?String(x.msg):String(x)).join('; ');
 return 'Request could not be completed.';
}
export async function request<T>(url:string, options?:RequestInit):Promise<T>{
 const res=await fetch(url,{...options,headers:{'Content-Type':'application/json',...options?.headers}});
 if(!res.ok){let detail:unknown;try{detail=(await res.json()).detail}catch{/* non-JSON failure */}throw new Error(detail?message(detail):`Request failed (${res.status}).`)}
 return res.json() as Promise<T>;
}
export async function streamInvestigation(tx:string,onEvent:(evt:StreamEvent)=>void):Promise<void>{
 const res=await fetch(API+'/investigations/stream',{method:'POST',headers:{'Content-Type':'application/json','Accept':'application/x-ndjson'},body:JSON.stringify({transaction_id:tx})});
 if(!res.ok){let detail:unknown;try{detail=(await res.json()).detail}catch{}throw new Error(detail?message(detail):`Investigation could not start (${res.status}).`)}
 if(!res.body)throw new Error('Streaming is unavailable in this browser.');
 const reader=res.body.getReader(),decoder=new TextDecoder();let buffer='',sequence=0,terminal=false;
 function parse(line:string){
  if(!line.trim())return;
  const evt=JSON.parse(line) as StreamEvent;
  if(evt.type==='heartbeat')return;
  if(evt.sequence!==sequence+1)throw new Error('The event stream was interrupted. Check investigation history.');
  sequence=evt.sequence;
  if(evt.type==='run_finished'||evt.type==='run_error'||evt.type==='run_cancelled')terminal=true;
  onEvent(evt);
  if(evt.type==='run_error')throw new Error(evt.data.message);
 }
 try{
  while(true){
   const {value,done}=await reader.read();
   if(done)break;
   buffer+=decoder.decode(value,{stream:true});
   const lines=buffer.split('\n');buffer=lines.pop()??'';
   for(const line of lines)parse(line);
  }
  buffer+=decoder.decode();if(buffer.trim())parse(buffer);
  if(!terminal)throw new Error('Connection ended before the result arrived. The server may still save it; check investigation history.');
 }finally{reader.releaseLock()}
}
