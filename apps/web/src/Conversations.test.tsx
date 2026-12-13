import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import Conversations from './Conversations';
import { DEFAULT_PREFERENCES, savePreferences } from './uiPreferences';

beforeEach(()=>vi.stubGlobal('fetch',vi.fn()));
afterEach(()=>{vi.unstubAllGlobals();vi.restoreAllMocks();});

const idA='00000000-0000-4000-8000-000000000001';
const idB='00000000-0000-4000-8000-000000000002';
const conversation=(id:string,title:string,model:string)=>({id,title,target:{provider:'ollama',model,reasoning_effort:null},revision:0,created_at:'2026-10-10T00:00:00Z',updated_at:'2026-10-10T00:00:00Z',pending_request_id:null,turns:[] as unknown[]});
const reply=(body:unknown,status=200)=>new Response(status===204?null:JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}});
function setup(){
 const values=[conversation(idA,'會話甲','model-a'),conversation(idB,'會話乙','model-b')];
 vi.mocked(fetch).mockImplementation(async(path,init)=>{
  const url=String(path); const method=init?.method??'GET';
  if(url==='/v1/conversations'){
   if(method==='POST'){const row=conversation('00000000-0000-4000-8000-000000000003','新對話 3','qwen3:4b');values.push(row);return reply(row,201);}
   return reply({conversations:values.map(row=>({id:row.id,title:row.title,target:row.target,revision:row.revision,created_at:row.created_at,updated_at:row.updated_at,pending_request_id:row.pending_request_id}))});
  }
  const row=values.find(v=>url.includes(v.id));
  if(!row)return reply({code:'CONVERSATION_NOT_FOUND'},404);
  if(method==='DELETE'){values.splice(values.indexOf(row),1);return reply(null,204);}
  if(method==='PATCH'){const body=JSON.parse(String(init?.body));Object.assign(row,{title:body.title??row.title,target:body.target??row.target,revision:row.revision+1});}
  return reply(row);
 });
 return values;
}

test('恢復會話、模型及草稿按 ID 隔離，內容不寫瀏覽器儲存',async()=>{
 setup(); const spy=vi.spyOn(Storage.prototype,'setItem');
 render(<Conversations/>);
 await screen.findByRole('button',{name:'會話甲'});
 await waitFor(()=>expect(screen.getByLabelText('會話模型 ID')).toHaveValue('model-a'));
 await userEvent.type(screen.getByLabelText('會話訊息'),'甲的草稿');
 await userEvent.click(screen.getByRole('button',{name:'會話乙'}));
 await waitFor(()=>expect(screen.getByLabelText('會話模型 ID')).toHaveValue('model-b'));
 expect(screen.getByLabelText('會話訊息')).toHaveValue('');
 await userEvent.click(screen.getByRole('button',{name:'會話甲'}));
 expect(screen.getByLabelText('會話訊息')).toHaveValue('甲的草稿');
 expect(spy).not.toHaveBeenCalled();
});

test('新增、改名、確認刪除與收合會話欄',async()=>{
 setup(); render(<Conversations/>);
 await screen.findByRole('button',{name:'會話甲'});
 await userEvent.click(await screen.findByRole('button',{name:'改名會話'}));
 await userEvent.clear(screen.getByLabelText('會話名稱'));await userEvent.type(screen.getByLabelText('會話名稱'),'新名稱');
 await userEvent.click(screen.getByRole('button',{name:'儲存名稱'}));
 await screen.findByRole('button',{name:'新名稱'});
 await userEvent.click(screen.getByRole('button',{name:'刪除會話'}));
 const dialog=screen.getByRole('dialog',{name:'刪除會話確認'});
 await userEvent.click(within(dialog).getByRole('button',{name:'確認刪除'}));
 await screen.findByRole('button',{name:'會話乙'});
 expect(screen.queryByRole('button',{name:'新名稱'})).not.toBeInTheDocument();
 await userEvent.click(screen.getByRole('button',{name:'新增會話'}));
 await screen.findByRole('button',{name:'新對話 3'});
 const toggle=screen.getByRole('button',{name:'收合會話欄'});
 await userEvent.click(toggle);expect(toggle).toHaveAttribute('aria-expanded','false');
});

test('甲的延遲回答只更新甲，重新掛載後從 API 恢復',async()=>{
 const values=setup();const normal=vi.mocked(fetch).getMockImplementation()!;
 let finish!:(r:Response)=>void;
 vi.mocked(fetch).mockImplementation((path,init)=>String(path).endsWith('/chat')?new Promise(r=>{finish=r;}):normal(path,init));
 const view=render(<Conversations/>);
 await screen.findByLabelText('會話訊息');await userEvent.type(screen.getByLabelText('會話訊息'),'甲的問題');
 await userEvent.click(screen.getByRole('button',{name:'送出會話訊息'}));
 await userEvent.click(screen.getByRole('button',{name:'會話乙'}));
 const submitted=JSON.parse(String(vi.mocked(fetch).mock.calls.find(([path])=>String(path).endsWith('/chat'))![1]?.body));
 const turn={request_id:submitted.request_id,message:'甲的問題',target:values[0].target,status:'completed',result:{answer:'甲的答案',level:'SAFE',categories:[],spans:[],reason_code:'CLEAN',route:'LOCAL',requested_provider:'ollama',sources:[]},context:{included_turns:0,omitted_turns:0,input_characters:50},error_code:null,created_at:'2026-10-10T00:00:01Z'};
 values[0].turns=[turn];values[0].revision=3;
 await act(async()=>finish(reply({conversation_id:idA,revision:3,turn})));
 expect(screen.queryByText('甲的答案')).not.toBeInTheDocument();
 await userEvent.click(screen.getByRole('button',{name:'會話甲'}));
 await screen.findByText('甲的答案');view.unmount();render(<Conversations/>);
 await screen.findByText('甲的答案');
});

test('保存失敗保留草稿並明示未確認保存',async()=>{
 setup();const normal=vi.mocked(fetch).getMockImplementation()!;
 vi.mocked(fetch).mockImplementation((path,init)=>String(path).endsWith('/chat')?Promise.resolve(reply({code:'HISTORY_UNAVAILABLE'},503)):normal(path,init));
 render(<Conversations/>);await screen.findByLabelText('會話訊息');
 await userEvent.type(screen.getByLabelText('會話訊息'),'保留此草稿');
 await userEvent.click(screen.getByRole('button',{name:'送出會話訊息'}));
 await screen.findByText(/未確認保存/);
 expect(screen.getByLabelText('會話訊息')).toHaveValue('保留此草稿');
});


test('儲存模型後重新掛載仍使用該會話模型',async()=>{
 setup();const view=render(<Conversations/>);
 const input=await screen.findByLabelText('會話模型 ID');
 await userEvent.selectOptions(input,'qwen3:1.7b');
 await userEvent.click(screen.getByRole('button',{name:'儲存模型'}));
 await waitFor(()=>expect(vi.mocked(fetch).mock.calls.some(([,init])=>init?.method==='PATCH')).toBe(true));
 const call=vi.mocked(fetch).mock.calls.find(([,init])=>init?.method==='PATCH');
 expect(JSON.parse(String(call?.[1]?.body)).target.model).toBe('qwen3:1.7b');
 view.unmount();render(<Conversations/>);
 await waitFor(()=>expect(screen.getByLabelText('會話模型 ID')).toHaveValue('qwen3:1.7b'));
});

test('未知結果不自動重送，明確操作才使用新請求 ID',async()=>{
 const values=setup();const oldId='00000000-0000-4000-8000-000000000006';
 values[0].turns=[{request_id:oldId,message:'合成未知問題',target:values[0].target,status:'unknown',result:null,context:null,error_code:'REQUEST_OUTCOME_UNKNOWN',created_at:'2026-10-10T00:00:00Z'}];
 const normal=vi.mocked(fetch).getMockImplementation()!;const posted:string[]=[];
 vi.mocked(fetch).mockImplementation(async(path,init)=>{
  if(!String(path).endsWith('/chat'))return normal(path,init);
  const operation=JSON.parse(String(init?.body));posted.push(operation.request_id);
  const turn={...operation,status:'completed',result:{answer:'新請求答案',level:'SAFE',categories:[],spans:[],reason_code:'CLEAN',route:'LOCAL',requested_provider:'ollama',sources:[]},context:{included_turns:0,omitted_turns:0,input_characters:50},error_code:null,created_at:'2026-10-10T00:00:01Z'};
  delete turn.expected_revision;values[0].turns.push(turn);values[0].revision=3;
  return reply({conversation_id:idA,revision:3,turn});
 });
 render(<Conversations/>);await screen.findByText('生成結果未知，不會自動再送出。');
 expect(posted).toEqual([]);await userEvent.click(screen.getByRole('button',{name:'以新請求重試'}));
 await screen.findByText('新請求答案');expect(posted).toHaveLength(1);expect(posted[0]).not.toBe(oldId);
});

// workspace-sidebars 決策 9（M-188）：會話欄收合成窄軌，只留展開鈕；點鈕不寫偏好。
test('收合會話欄：列表隱藏、展開鈕仍可見且不寫偏好',async()=>{
 setup();const spy=vi.spyOn(Storage.prototype,'setItem');
 render(<Conversations/>);
 await screen.findByRole('button',{name:'會話甲'});
 const sidebar=screen.getByRole('complementary',{name:'會話列表'});
 const collapse=within(sidebar).getByRole('button',{name:'收合會話欄'});
 expect(collapse).toHaveAttribute('aria-controls','history-sidebar');
 await userEvent.click(collapse);
 const expand=within(sidebar).getByRole('button',{name:'展開會話欄'});
 expect(expand).toBeVisible();expect(expand).toHaveAttribute('aria-expanded','false');
 expect(sidebar).toHaveAttribute('data-collapsed','true');
 expect(screen.queryByRole('button',{name:'會話甲'})).not.toBeInTheDocument();
 expect(screen.queryByRole('button',{name:'新增會話'})).not.toBeInTheDocument();
 await userEvent.click(expand);
 expect(screen.getByRole('button',{name:'會話甲'})).toBeVisible();
 expect(spy).not.toHaveBeenCalled();
});

test.each([[true,true],[false,false]])('自動捲動＝%s 時會話更新後捲整頁到底',async(autoScroll,called)=>{
 setup(); savePreferences({...DEFAULT_PREFERENCES,autoScroll});
 const scroll=vi.spyOn(window,'scrollTo').mockImplementation(()=>{});
 render(<Conversations/>);
 await screen.findByLabelText('會話模型 ID');
 await act(()=>new Promise(resolve=>requestAnimationFrame(()=>resolve(null))));
 if(called)expect(scroll).toHaveBeenCalledWith(expect.objectContaining({top:document.documentElement.scrollHeight}));else expect(scroll).not.toHaveBeenCalled();
 localStorage.clear();
});
