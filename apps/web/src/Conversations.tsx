import { scrollPageToBottom } from './autoScroll';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError,codeText,errorText,jsonBody,parseModels,parseSettings,PROVIDERS,PROVIDER_NAMES,request,streamRequest,StreamStopped,type Mark,type Override,type ProviderModel } from './api';
import { parseConversation,parseConversationReply,parseConversations,type Conversation,type Summary,type Target } from './conversationApi';
import ChatResult from './ChatResult';
import ConversationInspector from './ConversationInspector';
import { useClassifierModel } from './localModel';
import { MARK_HINT, MarkEditor } from './BlockReview';
import { loadPreferences,submitOnKey,useUiPreferences } from './uiPreferences';
import { tabMemory } from './conversationMemory';
import Elapsed from './Elapsed';
import { notifyReplyDone } from './notify';
import { focusComposer, KEYS, useShortcuts } from './shortcuts';
import { filterByTitle, groupByUpdated } from './conversationGroups';
import { DISABLED_HINT, UNAVAILABLE_HINT, useProviderControls } from './providerControls';

const ROUTE_NAMES={CLOUD:'送雲端',CLOUD_MASKED:'遮罩後送雲端',LOCAL:'本地回答',BLOCK:'已拒絕'} as const;

export default function Conversations(){
 const [rows,setRows]=useState<Summary[]>([]);const [selected,setSelected]=useState(tabMemory.selected);
 const [records,setRecords]=useState<Record<string,Conversation>>({});const [drafts,setDrafts]=useState<Record<string,string>>(tabMemory.drafts);
 const [targets,setTargets]=useState<Record<string,Target>>({});const [busy,setBusy]=useState<Record<string,boolean>>({});
 const [errors,setErrors]=useState<Record<string,string>>({});const [globalError,setGlobalError]=useState('');
 const [models,setModels]=useState<Record<string,ProviderModel[]>>({});
 const [draftMarks,setDraftMarks]=useState<Record<string,Mark[]>>({});const [marking,setMarking]=useState<Record<string,boolean>>({});
 const [open,setOpen]=useState(()=>loadPreferences().sidebarOpen);const [rename,setRename]=useState(false);const [name,setName]=useState('');const [deleting,setDeleting]=useState(false);
 const [preferences]=useUiPreferences();const draftsRef=useRef(drafts);draftsRef.current=drafts;useEffect(()=>{tabMemory.selected=selected;tabMemory.drafts=drafts;},[selected,drafts]);const [query,setQuery]=useState('');const searchRef=useRef<HTMLInputElement>(null);
 // 串流中已收到的逐段文字（按會話）；stopping＝已按停止、等伺服器保存（streaming-replies D7）。
 const [streams,setStreams]=useState<Record<string,{text:string;stopping:boolean}>>({});const aborts=useRef<Record<string,AbortController>>({});
 const alive=useRef(true);const deleted=useRef(new Set<string>());const inflight=useRef(new Set<string>());
 const pendingIDs=useRef(new Set<string>());const versions=useRef<Record<string,number>>({});
 const retries=useRef<Record<string,{request_id:string;message:string;target:Target;marks?:Mark[];override?:Override}>>({});
 const controls=useProviderControls();const providerEnabled=controls.enabled;
 // 新建會話與切回 Ollama 用分類模型；已存會話的 target 照伺服器值（workspace-sidebars 決策 3）。
 const classifier=useClassifierModel();
 const current=records[selected];const target=targets[selected]??current?.target;
 // 目標停用或控制未載入時不可送出、不載模型、不自動改選（provider-controls D2、D7）。
 const targetBlocked=Boolean(target&&target.provider!=='ollama'&&!controls.enabled(target.provider));
 const modelKey=target?selected+'/'+target.provider:'';const options=models[modelKey];
 const remember=useCallback((row:Conversation)=>{
  if(!alive.current||deleted.current.has(row.id))return;
  if((versions.current[row.id]??-1)>row.revision)return;versions.current[row.id]=row.revision;
  if(row.pending_request_id)pendingIDs.current.add(row.id);else pendingIDs.current.delete(row.id);
  setRecords(previous=>!previous[row.id]||previous[row.id].revision<=row.revision?{...previous,[row.id]:row}:previous);
  setTargets(previous=>previous[row.id]?previous:{...previous,[row.id]:row.target});
 },[]);
 const load=useCallback(async(cid:string)=>{const row=parseConversation(await request('/v1/conversations/'+cid));if(row.id!==cid)throw new Error();remember(row);return row;},[remember]);
 const refresh=useCallback(async()=>{const list=parseConversations(await request('/v1/conversations'));if(alive.current)setRows(list.filter(row=>!deleted.current.has(row.id)));return list;},[]);
 useEffect(()=>{alive.current=true;void refresh().then(list=>{if(alive.current)setSelected(previous=>list.some(row=>row.id===previous)?previous:list[0]?.id||'');}).catch(e=>{if(alive.current)setGlobalError(errorText(e));});return()=>{alive.current=false;};},[refresh]);
 useEffect(()=>{
  if(!selected)return;let active=true;
  const read=()=>{void load(selected).catch(e=>{if(active)setErrors(previous=>({...previous,[selected]:errorText(e)}));});};
  read();const timer=setInterval(()=>{if(active&&pendingIDs.current.has(selected))read();},3000);
  return()=>{active=false;clearInterval(timer);};
 },[selected,load]);
 useEffect(()=>{
  if(!target||target.provider==='ollama'||models[modelKey]||!providerEnabled(target.provider))return;
  let active=true;const provider=target.provider;const cid=selected;
  void request('/v1/providers/'+provider+'/models').then(value=>parseModels(value,provider)).then(result=>{
   if(!active)return;setModels(previous=>({...previous,[modelKey]:result.models}));
   setTargets(previous=>{
    const old=previous[cid];if(!old||old.provider!==provider)return previous;
    const chosen=result.models.find(item=>item.id===old.model)??result.models.find(item=>item.tier==='primary');
    return chosen?{...previous,[cid]:{provider,model:chosen.id,reasoning_effort:chosen.default_reasoning_effort}}:previous;
   });
  }).catch(e=>{if(active)setErrors(previous=>({...previous,[cid]:errorText(e)}));});
  return()=>{active=false;};
 },[selected,target,modelKey,models,providerEnabled]);
 async function create(){
  if(!classifier.ready)return;
  try{setGlobalError('');const row=parseConversation(await request('/v1/conversations',jsonBody('POST',{target:{provider:'ollama',model:classifier.model}})));remember(row);setSelected(row.id);setRename(false);setDeleting(false);await refresh();}
  catch(e){setGlobalError(errorText(e));}
 }
 async function update(fields:{title?:string;target?:Target}){
  if(!current)return;const cid=current.id;
  try{const row=parseConversation(await request('/v1/conversations/'+cid,jsonBody('PATCH',{expected_revision:current.revision,...fields})));remember(row);setTargets(previous=>({...previous,[cid]:row.target}));setRename(false);setErrors(previous=>({...previous,[cid]:''}));await refresh();}
  catch(e){setErrors(previous=>({...previous,[cid]:errorText(e)}));await load(cid).catch(()=>{});}
 }
 async function remove(){
  if(!current)return;const cid=current.id;
  try{await request('/v1/conversations/'+cid+'?expected_revision='+current.revision,{method:'DELETE'});deleted.current.add(cid);setDeleting(false);const list=await refresh();setSelected(list.find(row=>row.id!==cid)?.id??'');}
  catch(e){setErrors(previous=>({...previous,[cid]:errorText(e)}));setDeleting(false);await load(cid).catch(()=>{});}
 }
function clearStream(cid:string){setStreams(previous=>{const next={...previous};delete next[cid];return next;});}
 // 停止後以伺服器保存的輪次為準：最多載入 3 次（立即、1 秒、2 秒後），仍未保存即顯示生成結果未知；停止不發通知（D7）。
 async function settleStopped(cid:string,requestId:string){
  setStreams(previous=>previous[cid]?{...previous,[cid]:{...previous[cid],stopping:true}}:{...previous,[cid]:{text:'',stopping:true}});
  for(const wait of [0,1000,2000]){
   if(wait)await new Promise(resolve=>setTimeout(resolve,wait));
   if(!alive.current||deleted.current.has(cid))return;
   const row=await load(cid).catch(()=>null);
   const turn=row?.turns.find(t=>t.request_id===requestId);
   if(row&&turn&&turn.status!=='pending'){clearStream(cid);await refresh().catch(()=>{});return;}
  }
  clearStream(cid);setErrors(previous=>({...previous,[cid]:codeText('REQUEST_OUTCOME_UNKNOWN')}));
 }
 async function send(confirmPending=false,fresh=false,review?:{message:string;marks:Mark[];override?:Override;target?:Target}){
  if(!current||!target||inflight.current.has(current.id))return;
  const cid=current.id;const pending=confirmPending?current.turns.find(turn=>turn.request_id===current.pending_request_id):undefined;
  const failed=[...current.turns].reverse().find(turn=>turn.status==='failed'||turn.status==='unknown');
  // 以新請求重試一律送失敗那輪原文；輸入框裡的新草稿不受影響（chat-ergonomics 決策 3）。
  const text=review?.message??pending?.message??(fresh?failed?.message??'':drafts[cid]??'');const selectedTarget=pending?.target??review?.target??target;
  if(selectedTarget.provider!=='ollama'&&!controls.enabled(selectedTarget.provider))return;
  if(!text.trim()||Array.from(text).length>11000||(!pending&&selectedTarget.provider!=='ollama'&&!options?.some(item=>item.id===selectedTarget.model)))return;
  if(fresh||review)delete retries.current[cid];
  // 依標記重送與覆寫一律用新請求識別碼；覆寫不得沿用被擋那輪的冪等鍵。
  // 一般送出也不得沿用帶覆寫的失敗請求：覆寫只對那次明確確認有效，同文重送要重新判定（edit-question 評審 M-1）。
  // 重試送的是失敗那輪原文，標記也必須是那輪自己的；草稿標記的碼位是照草稿算的，錯位套上會把原文的個資誤放行（評審 B-1）。
  const drafted=fresh?failed?.marks??[]:!review&&!pending&&marking[cid]?draftMarks[cid]??[]:[];
  const extra=review?{...(review.marks.length?{marks:review.marks}:{}),...(review.override?{override:review.override}:{})}:drafted.length?{marks:drafted}:{};
  const old=retries.current[cid];const operation=pending?{request_id:pending.request_id,message:text,target:selectedTarget,...(pending.marks.length?{marks:pending.marks}:{})}:review?{request_id:crypto.randomUUID(),message:text,target:selectedTarget,...extra}:old&&!old.override&&old.message===text&&JSON.stringify(old.target)===JSON.stringify(selectedTarget)&&JSON.stringify(old.marks??[])===JSON.stringify(drafted)?old:{request_id:crypto.randomUUID(),message:text,target:selectedTarget,...extra};
  retries.current[cid]=operation;inflight.current.add(cid);setBusy(previous=>({...previous,[cid]:true}));setErrors(previous=>({...previous,[cid]:''}));
  // 已存檔後的重新載入失敗不算本輪失敗，提示只發一次（reply-notify 評審 m-1）。
  let saved=false;
  try{
   const controller=new AbortController();aborts.current[cid]=controller;
   const done=await streamRequest('/v1/conversations/'+cid+'/chat/stream',{...jsonBody('POST',{...operation,expected_revision:current.revision}),signal:controller.signal},delta=>setStreams(previous=>({...previous,[cid]:{text:(previous[cid]?.text??'')+delta,stopping:false}})));
   clearStream(cid);
   const reply=parseConversationReply(done,cid);
   if(reply.turn.request_id!==operation.request_id||reply.turn.message!==operation.message||reply.turn.status!=='completed')throw new ApiError('回應與本輪請求不符，未確認保存');
   delete retries.current[cid];saved=true;notifyReplyDone(true);if(alive.current&&!deleted.current.has(cid)){// 等待期間可續打下一則；只有輸入框仍是剛送出的原文時才清空（chat-ergonomics 決策 2）。
   if(!review&&!fresh&&!pending&&(draftsRef.current[cid]??'')===text){setDrafts(previous=>({...previous,[cid]:''}));setDraftMarks(previous=>({...previous,[cid]:[]}));setMarking(previous=>({...previous,[cid]:false}));}await load(cid);await refresh();}
  }catch(e){
   if(e instanceof StreamStopped){if(alive.current&&!deleted.current.has(cid))await settleStopped(cid,operation.request_id);}
   else{clearStream(cid);if(!saved)notifyReplyDone(false);if(alive.current&&!deleted.current.has(cid)){setErrors(previous=>({...previous,[cid]:errorText(e)}));await load(cid).catch(()=>{});}}
  }
  finally{delete aborts.current[cid];inflight.current.delete(cid);if(alive.current)setBusy(previous=>({...previous,[cid]:false}));}
 }
 const lastTurn=current?.turns[current.turns.length-1];const turnKey=current?current.turns.length+':'+(lastTurn?.status??''):'';
 useEffect(()=>{if(preferences.autoScroll&&turnKey)scrollPageToBottom();},[turnKey,preferences.autoScroll]);
 // 本機處理：以分類用的本地模型重送同一則（不帶覆寫），完成後把會話目標改回原雲端目標；改回失敗時停在本地（安全方向）。
 async function processLocally(message:string,marks:Mark[]){
  if(!current||!target)return;const cid=current.id;const back=target;
  try{
   const settings=parseSettings(await request('/v1/settings'));
   await send(false,false,{message,marks,target:{provider:'ollama',model:settings.classifier_model}});
   const row=await load(cid);
   if(back.provider!=='ollama'&&row.target.provider==='ollama'){
    try{const updated=parseConversation(await request('/v1/conversations/'+cid,jsonBody('PATCH',{expected_revision:row.revision,target:back})));remember(updated);setTargets(previous=>({...previous,[cid]:updated.target}));}
    catch{setTargets(previous=>({...previous,[cid]:row.target}));setErrors(previous=>({...previous,[cid]:'會話已切到本地模型'}));}
   }
  }catch(e){setErrors(previous=>({...previous,[cid]:errorText(e)}));}
 }
 async function updateMarks(requestId:string,marks:Mark[]){
  if(!current)return;const cid=current.id;
  try{const row=parseConversation(await request('/v1/conversations/'+cid+'/turns/'+requestId+'/marks',jsonBody('PATCH',{expected_revision:current.revision,marks})));remember(row);setErrors(previous=>({...previous,[cid]:''}));}
  catch(e){setErrors(previous=>({...previous,[cid]:errorText(e)}));await load(cid).catch(()=>{});}
 }
 useShortcuts([
  {...KEYS.newChat,run:()=>{void create().then(()=>setTimeout(focusComposer,0));}},
  {...KEYS.search,run:()=>{setOpen(true);setTimeout(()=>searchRef.current?.focus(),0);}},
 ]);
 // 窄螢幕會話欄是覆蓋式，選完即收起，否則蓋住剛選的會話（chat-shortcuts 決策 4）。
 const pick=(cid:string)=>{setSelected(cid);setRename(false);setDeleting(false);if(typeof window.matchMedia==='function'&&window.matchMedia('(max-width: 700px)').matches)setOpen(false);};
 // 放回輸入框一律清掉草稿標記並結束標記模式（同 chat-ergonomics 評審 B-1：舊碼位錯套會誤放行）。
 const putBack=(cid:string,text:string)=>{setDrafts(previous=>({...previous,[cid]:text}));setDraftMarks(previous=>({...previous,[cid]:[]}));setMarking(previous=>({...previous,[cid]:false}));setTimeout(focusComposer,0);};
 const selectionReady=target&&(target.provider==='ollama'?Boolean(target.model):Boolean(options?.some(item=>item.id===target.model)));
 const draft=drafts[selected]??'';const draftLength=Array.from(draft).length;
 // 送出鈕不可用時以可見文字說明原因（chat-ergonomics 決策 5）；順序＝使用者最先要處理的事。
 const blockedReason=!current?'':busy[selected]?'正在等待上一則回覆':current.pending_request_id?'請先處理未確認的請求':targetBlocked?DISABLED_HINT:!selectionReady?'請先選擇模型':!draft.trim()?'請先輸入訊息':draftLength>11000?'訊息超過 11,000 碼位':'';
 const failedTurn=current?[...current.turns].reverse().find(turn=>turn.status==='failed'||turn.status==='unknown'):undefined;
 // 只彙總 gateway 回傳的 route，不另做判定（chat-ergonomics 決策 6）。
 const routeCounts=current?(['CLOUD','CLOUD_MASKED','LOCAL','BLOCK'] as const).map(route=>[route,current.turns.filter(turn=>turn.status==='completed'&&turn.result?.route===route).length] as const).filter(([,n])=>n>0):[];
 return <section className="history-page">
  {globalError&&<p role="alert" className="alert-row">{globalError}<button type="button" onClick={()=>{setGlobalError('');void refresh().catch(e=>setGlobalError(errorText(e)));}}>重新載入會話</button></p>}
  <div className="history-layout">
   {/* 收合只改本分頁狀態不寫偏好；初值依 sidebarOpen（workspace-sidebars 決策 9）。 */}
   <aside className="history-sidebar panel" aria-label="會話列表" data-collapsed={!open}>
    <div className="rail-head">{open&&<h2>會話列表</h2>}<button type="button" className="secondary rail-toggle" aria-expanded={open} aria-controls="history-sidebar" aria-label={open?'收合會話欄':'展開會話欄'} onClick={()=>setOpen(value=>!value)}>{open?'‹':'›'}</button></div>
    <div id="history-sidebar" hidden={!open}>
     <button type="button" className="history-new" disabled={!classifier.ready} onClick={()=>void create()}>新增會話</button>
     {rows.length>0&&<input ref={searchRef} type="search" className="history-search" aria-label="搜尋會話" placeholder="搜尋會話標題…" value={query} onChange={e=>setQuery(e.target.value)}/>}
     {groupByUpdated(filterByTitle(rows,query)).map(group=><div className="history-group" key={group.label}>
      <h3 className="history-group-label">{group.label}</h3>
      {group.rows.map(row=><button className="history-item secondary" type="button" aria-pressed={selected===row.id} key={row.id} onClick={()=>pick(row.id)}>{row.title}</button>)}
     </div>)}
     {rows.length===0&&<p>尚無保存的會話。</p>}
     {rows.length>0&&filterByTitle(rows,query).length===0&&<p className="muted">沒有符合的會話。</p>}
    </div>
   </aside>
   <div className="history-content workspace">
    <div className="workspace-body">
    {!selected&&<div className="empty-state"><h2>新增或選取會話開始</h2><p>從左側新增會話，或選一則已保存的會話繼續聊。</p></div>}
    {selected&&!current&&<p role="status">正在讀取會話…</p>}
    {errors[selected]&&<p role="alert">{errors[selected]}</p>}
    {controls.failed&&<p role="alert">{UNAVAILABLE_HINT}</p>}
    {targetBlocked&&controls.controls&&!controls.failed&&<p role="alert">{DISABLED_HINT}</p>}
    {current&&target&&<>
     <div className="conversation-head"><div className="conversation-title"><h2>{current.title}</h2>{routeCounts.length>0&&<ul className="route-summary" aria-label="本會話去向統計">{routeCounts.map(([route,n])=><li key={route} className={'route-'+route.toLowerCase()}>{ROUTE_NAMES[route]} {n}</li>)}</ul>}</div><button type="button" className="secondary" disabled={Boolean(current.pending_request_id)} onClick={()=>{setName(current.title);setRename(true);}}>改名會話</button><button type="button" className="secondary" onClick={()=>setDeleting(true)}>刪除會話</button></div>
     {rename&&<form onKeyDown={e=>{if(e.key==='Escape'){e.preventDefault();setRename(false);}}} onSubmit={e=>{e.preventDefault();void update({title:name});}}><label>會話名稱<input value={name} onChange={e=>setName(e.target.value)} maxLength={80} required autoFocus/></label><button type="submit">儲存名稱</button><button type="button" onClick={()=>setRename(false)}>取消改名</button></form>}
     {deleting&&<div role="dialog" aria-modal="true" aria-label="刪除會話確認" className="panel" onKeyDown={e=>{if(e.key==='Escape'){e.preventDefault();setDeleting(false);}}}><p>刪除後不能續聊此會話。受管冷備份可能保留至下一次成功清理；已送出的生成不能撤回。</p><button type="button" onClick={()=>void remove()}>確認刪除</button><button type="button" autoFocus onClick={()=>setDeleting(false)}>取消刪除</button></div>}
     <div className="conversation" aria-label="持久會話紀錄" aria-live="polite">
      {current.turns.map((turn,index)=><article className="panel" key={turn.request_id}>
       {turn.result?<ChatResult message={turn.message} result={turn.result} review={index===current.turns.length-1&&turn.status==='completed'&&!current.pending_request_id?{judgedMarks:turn.marks,disabled:busy[selected]||!selectionReady,cloudBlocked:targetBlocked?DISABLED_HINT:undefined,unsentTurns:current.turns.slice(0,-1).filter(t=>t.status==='completed'&&(t.result?.route==='LOCAL'||t.result?.route==='BLOCK')).length,onResend:(marks,override)=>send(false,false,{message:turn.message,marks,override}),onLocal:()=>processLocally(turn.message,turn.marks)}:undefined} history={turn.status==='completed'&&!current.pending_request_id&&!(index===current.turns.length-1)?{marks:turn.revised_marks??turn.marks,onChange:marks=>void updateMarks(turn.request_id,marks)}:undefined} edit={turn.status==='completed'?{replacesDraft:draft.trim()!==''&&draft!==turn.message,onEdit:()=>putBack(selected,turn.message)}:undefined}/>:<><p className="message">{turn.message}</p><p>{turn.status==='pending'?'正在處理，結果尚未確認保存。':turn.status==='unknown'?'生成結果未知，不會自動再送出。':turn.error_code==='LOCAL_UNAVAILABLE'?codeText('LOCAL_UNAVAILABLE'):'此輪未完成，未納入後續上下文。'}</p></>}
       {turn.context&&<p className="muted">本輪納入 {turn.context.included_turns} 輪；省略 {turn.context.omitted_turns} 個較舊輪次。</p>}
      </article>)}
      {streams[selected]&&<article className="panel" aria-label="生成中的回答"><div className="answer draft"><p className="answer-text">{streams[selected].text}</p></div><p role="status" className="muted">{streams[selected].stopping?'正在停止…':'生成中…'}</p></article>}
     </div>
     {current.pending_request_id&&(()=>{const pendingTarget=current.turns.find(turn=>turn.request_id===current.pending_request_id)?.target;const blocked=Boolean(pendingTarget&&pendingTarget.provider!=='ollama'&&!controls.enabled(pendingTarget.provider));return <button type="button" disabled={busy[selected]||blocked} title={blocked?DISABLED_HINT:undefined} onClick={()=>void send(true)}>重新確認請求</button>;})()}
     {!current.pending_request_id&&current.turns.some(turn=>turn.status==='failed'||turn.status==='unknown')&&<button type="button" className="secondary" disabled={busy[selected]||!selectionReady} onClick={()=>void send(false,true)}>以新請求重試</button>}
     {!current.pending_request_id&&failedTurn&&<p className="muted retry-preview">重試內容：{Array.from(failedTurn.message).slice(0,60).join('')}{Array.from(failedTurn.message).length>60?'…':''}</p>}
    </>}
    </div>
    {/* 模型區移入右側欄；輸入元件以 form 屬性綁回表單（workspace-sidebars 決策 2）。 */}
    <ConversationInspector id="conversation-inspector">
     {current&&target&&<>
       <div className="model-controls"><label>會話供應商<select form="conversation-composer" value={target.provider} disabled={busy[selected]||Boolean(current.pending_request_id)} onChange={e=>setTargets(previous=>({...previous,[selected]:{provider:e.target.value as Target['provider'],model:e.target.value==='ollama'?classifier.model:''}}))}><option value="ollama">Ollama（本地）</option>{PROVIDERS.map(provider=><option key={provider} value={provider} disabled={controls.shownDisabled(provider)}>{PROVIDER_NAMES[provider]}{controls.shownDisabled(provider)?'（已停用）':''}</option>)}</select></label>
       {target.provider==='ollama'?<label>會話模型 ID<input form="conversation-composer" value={target.model} pattern="[A-Za-z0-9._:\-]{1,128}" required disabled={busy[selected]||Boolean(current.pending_request_id)} onChange={e=>setTargets(previous=>({...previous,[selected]:{...target,model:e.target.value}}))}/></label>:<label>會話雲端模型<select form="conversation-composer" value={target.model} disabled={!options?.length||busy[selected]||Boolean(current.pending_request_id)} required onChange={e=>{const model=options?.find(item=>item.id===e.target.value);if(model)setTargets(previous=>({...previous,[selected]:{provider:target.provider,model:model.id,reasoning_effort:model.default_reasoning_effort}}));}}><option value="">選擇模型</option>{options?.map(model=><option value={model.id} key={model.id}>{model.id}{model.tier==='primary'?'（主力）':''}</option>)}</select></label>}
       <button type="button" className="secondary" disabled={!selectionReady||busy[selected]||Boolean(current.pending_request_id)} onClick={()=>void update({target})}>儲存模型</button></div>
     </>}
    </ConversationInspector>
    {current&&target&&<form id="conversation-composer" className="composer panel" onSubmit={e=>{e.preventDefault();void send();}}>
      <label>會話訊息<textarea rows={1} value={drafts[selected]??''} maxLength={22000} required onKeyDown={e=>submitOnKey(e,preferences.sendKey)} onChange={e=>{setDrafts(previous=>({...previous,[selected]:e.target.value}));setDraftMarks(previous=>({...previous,[selected]:[]}));}}/></label>
      {marking[selected]&&drafts[selected]&&<div className="mark-preview"><p className="muted">{MARK_HINT}</p><MarkEditor text={drafts[selected]} highlights={[]} spans={[]} marks={draftMarks[selected]??[]} onChange={marks=>setDraftMarks(previous=>({...previous,[selected]:marks}))}/></div>}
      {draftLength>11000&&<p role="alert">訊息超過 11,000 碼位，請縮短後送出。</p>}
      <p className="muted char-count" data-over={draftLength>11000}>{draftLength.toLocaleString('en-US')}／11,000</p>
      <div className="actions"><span/><button type="button" className="secondary" aria-pressed={Boolean(marking[selected])} disabled={busy[selected]||Boolean(current.pending_request_id)||!(drafts[selected]??'')} onClick={()=>{setMarking(previous=>({...previous,[selected]:!previous[selected]}));setDraftMarks(previous=>({...previous,[selected]:[]}));}}>標記後送出</button>
      <button type="submit" disabled={Boolean(blockedReason)} aria-describedby={blockedReason?'conversation-send-reason':undefined}>送出會話訊息</button>{busy[selected]&&!streams[selected]?.stopping&&<button type="button" className="secondary" aria-label="停止生成" onClick={()=>aborts.current[selected]?.abort()}>停止</button>}</div>
      {blockedReason&&<p id="conversation-send-reason" className="muted send-reason">{blockedReason}{busy[selected]&&!streams[selected]&&<Elapsed/>}</p>}
      <p className="muted target-summary">目前目標：{target.provider==='ollama'?`Ollama（本地）・${target.model}`:`${PROVIDER_NAMES[target.provider]}・${target.model||'尚未選擇模型'}`}</p>
     </form>}
   </div>
  </div>
 </section>;
}
