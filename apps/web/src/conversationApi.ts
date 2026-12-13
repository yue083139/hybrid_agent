import { ApiError, MARK_ACTIONS, parseChat, PROVIDERS, type ChatResponse, type CloudProvider, type Mark, type ReasoningEffort } from './api';
export interface Target { provider: CloudProvider | 'ollama'; model: string; reasoning_effort?: ReasoningEffort | null }
export interface ContextUsage { included_turns: number; omitted_turns: number; input_characters: number }
export interface Turn { request_id:string; message:string; target:Target; marks:Mark[]; revised_marks?:Mark[]|null; status:'pending'|'completed'|'failed'|'unknown'; result:ChatResponse|null; context:ContextUsage|null; error_code:string|null; created_at:string }
export interface Summary { id:string;title:string;target:Target;revision:number;created_at:string;updated_at:string;pending_request_id:string|null }
export interface Conversation extends Summary { turns:Turn[] }
const invalid=()=>new ApiError('回應格式不符契約，請重新載入會話');
const uuid=/^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/;
function object(v:unknown,fields:string[]):Record<string,unknown>{
 if(!v||typeof v!=='object'||Array.isArray(v)||Object.keys(v).some(k=>!fields.includes(k)))throw invalid();return v as Record<string,unknown>;
}
function text(v:unknown,max=Infinity):string{if(typeof v!=='string'||!v.length||Array.from(v).length>max)throw invalid();return v;}
function id(v:unknown):string{const s=text(v);if(!uuid.test(s))throw invalid();return s;}
function integer(v:unknown,max=Number.MAX_SAFE_INTEGER):number{if(!Number.isSafeInteger(v)||(v as number)<0||(v as number)>max)throw invalid();return v as number;}
function date(v:unknown):string{const s=text(v);if(!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)$/.test(s)||!Number.isFinite(Date.parse(s)))throw invalid();return s;}
export function parseTarget(value:unknown):Target{
 const v=object(value,['provider','model','reasoning_effort']);
 if(![...PROVIDERS,'ollama'].includes(v.provider as CloudProvider)||typeof v.model!=='string'||!/^[A-Za-z0-9._:-]{1,128}$/.test(v.model))throw invalid();
 if(v.reasoning_effort!==undefined&&v.reasoning_effort!==null&&!['low','medium','high'].includes(v.reasoning_effort as string))throw invalid();
 return {provider:v.provider as Target['provider'],model:v.model,reasoning_effort:v.reasoning_effort as Target['reasoning_effort']};
}
function usage(value:unknown):ContextUsage{const v=object(value,['included_turns','omitted_turns','input_characters']);return {included_turns:integer(v.included_turns,8),omitted_turns:integer(v.omitted_turns),input_characters:integer(v.input_characters,12000)};}
const codes=['ORIGIN_REJECTED','UNSUPPORTED_MEDIA_TYPE','VAULT_UNAVAILABLE','KEY_NOT_CONFIGURED','PROVIDER_ERROR','NOT_READY','CONVERSATION_NOT_FOUND','REVISION_CONFLICT','CONVERSATION_BUSY','REQUEST_CONFLICT','REQUEST_OUTCOME_UNKNOWN','CONTEXT_LIMIT','HISTORY_LIMIT','HISTORY_UNAVAILABLE','HISTORY_KEY_UNAVAILABLE','HISTORY_CORRUPT','OVERRIDE_STALE','OVERRIDE_CONFIRMATION_REQUIRED','PROVIDER_DISABLED','PROVIDER_CONTROLS_UNAVAILABLE','LOCAL_UNAVAILABLE'];
function marks(v:unknown,message:string):Mark[]{
 if(v===undefined)return [];if(!Array.isArray(v)||v.length>200)throw invalid();const size=Array.from(message).length;
 return v.map(item=>{const m=object(item,['start','end','action']);const start=integer(m.start),end=integer(m.end);if(end<=start||end>size||!MARK_ACTIONS.includes(m.action as Mark['action']))throw invalid();return {start,end,action:m.action as Mark['action']};});
}
export function parseTurn(value:unknown):Turn{
 const v=object(value,['request_id','message','target','marks','revised_marks','status','result','context','error_code','created_at']);
 if(!['pending','completed','failed','unknown'].includes(v.status as string))throw invalid();
 const result=v.result===null?null:parseChat(v.result);const context=v.context===null?null:usage(v.context);
 if(v.error_code!==null&&!codes.includes(v.error_code as string))throw invalid();
 if(v.status==='completed'&&(!result||!context||v.error_code!==null))throw invalid();
 if(v.status==='pending'&&(result||v.error_code!==null))throw invalid();
 if(['failed','unknown'].includes(v.status as string)&&(result||v.error_code===null))throw invalid();
 const message=text(v.message,11000);
 return {request_id:id(v.request_id),message,target:parseTarget(v.target),marks:marks(v.marks,message),revised_marks:v.revised_marks==null?null:marks(v.revised_marks,message),status:v.status as Turn['status'],result,context,error_code:v.error_code as string|null,created_at:date(v.created_at)};
}
const summaryFields=['id','title','target','revision','created_at','updated_at','pending_request_id'];
function summary(v:Record<string,unknown>):Summary{return {id:id(v.id),title:text(v.title,80),target:parseTarget(v.target),revision:integer(v.revision),created_at:date(v.created_at),updated_at:date(v.updated_at),pending_request_id:v.pending_request_id===null?null:id(v.pending_request_id)};}
export function parseConversation(value:unknown):Conversation{
 const v=object(value,[...summaryFields,'turns']);if(!Array.isArray(v.turns)||v.turns.length>100)throw invalid();
 const turns=v.turns.map(parseTurn);if(new Set(turns.map(t=>t.request_id)).size!==turns.length)throw invalid();
 return {...summary(v),turns};
}
export function parseConversations(value:unknown):Summary[]{const v=object(value,['conversations']);if(!Array.isArray(v.conversations)||v.conversations.length>128)throw invalid();const rows=v.conversations.map(item=>summary(object(item,summaryFields)));if(new Set(rows.map(c=>c.id)).size!==rows.length)throw invalid();return rows;}
export function parseConversationReply(value:unknown,expected:string):{conversation_id:string;revision:number;turn:Turn}{const v=object(value,['conversation_id','revision','turn']);const cid=id(v.conversation_id);if(cid!==expected)throw invalid();return {conversation_id:cid,revision:integer(v.revision),turn:parseTurn(v.turn)};}
