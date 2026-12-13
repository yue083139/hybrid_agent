import { fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import Conversations from './Conversations';
import { streamed } from './streamTestUtils';

beforeEach(()=>vi.stubGlobal('fetch',vi.fn()));
afterEach(()=>{vi.unstubAllGlobals();vi.restoreAllMocks();vi.useRealTimers();});

const id=(n:number)=>`00000000-0000-4000-8000-${String(n).padStart(12,'0')}`;
const reply=(body:unknown,status=200)=>new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}});
const target={provider:'ollama',model:'qwen3:4b',reasoning_effort:null};
const result=(route:string,level='SAFE')=>({answer:route==='BLOCK'?null:'合成回答',level,categories:[],spans:[],reason_code:'CLEAN',route,requested_provider:route==='LOCAL'?'ollama':'openai',sources:[]});
const turn=(n:number,message:string,status:string,route='LOCAL',level='SAFE')=>({request_id:id(100+n),message,target,marks:[],revised_marks:null,status,
 result:status==='completed'?result(route,level):null,context:status==='completed'?{included_turns:0,omitted_turns:0,input_characters:1}:null,
 error_code:status==='completed'?null:'PROVIDER_ERROR',created_at:'2026-12-12T00:00:00Z'});
function row(n:number,title:string,updated:string,turns:unknown[]=[]){return {id:id(n),title,target,revision:0,created_at:updated,updated_at:updated,pending_request_id:null,turns};}
function serve(rows:ReturnType<typeof row>[],onChat?:(body:Record<string,unknown>)=>Promise<Response>){
 vi.mocked(fetch).mockImplementation(async(path,init)=>{
  const url=String(path);
  if(url==='/v1/conversations')return reply({conversations:rows.map(r=>{const rest:Record<string,unknown>={...r};delete rest.turns;return rest;})});
  if(url.endsWith('/chat/stream')&&onChat)return streamed(onChat(JSON.parse(String(init?.body))));
  const found=rows.find(r=>url.includes(r.id));return found?reply(found):reply({code:'CONVERSATION_NOT_FOUND'},404);
 });
}

test('會話欄可依標題搜尋，並依最後更新分組為今天、昨天、過去 7 天、更早',async()=>{
 vi.useFakeTimers({shouldAdvanceTime:true,now:new Date('2026-12-12T12:00:00')});
 serve([row(1,'季報整理',new Date('2026-12-12T09:00:00').toISOString()),row(2,'旅遊規劃',new Date('2026-12-11T09:00:00').toISOString()),
  row(3,'季度目標',new Date('2026-12-08T09:00:00').toISOString()),row(4,'舊筆記',new Date('2026-10-01T09:00:00').toISOString())]);
 render(<Conversations/>);
 const list=await screen.findByRole('complementary',{name:'會話列表'});
 await within(list).findByRole('button',{name:'季報整理'});
 for(const heading of ['今天','昨天','過去 7 天','更早'])expect(within(list).getByText(heading)).toBeInTheDocument();
 await userEvent.type(within(list).getByRole('searchbox',{name:'搜尋會話'}),'季');
 expect(within(list).getByRole('button',{name:'季報整理'})).toBeInTheDocument();
 expect(within(list).getByRole('button',{name:'季度目標'})).toBeInTheDocument();
 expect(within(list).queryByRole('button',{name:'旅遊規劃'})).toBeNull();
 expect(within(list).queryByText('昨天')).toBeNull();
 await userEvent.clear(within(list).getByRole('searchbox',{name:'搜尋會話'}));
 await userEvent.type(within(list).getByRole('searchbox',{name:'搜尋會話'}),'不存在');
 expect(within(list).getByText('沒有符合的會話。')).toBeInTheDocument();
});

test('以新請求重試送出的是失敗那輪的原文，不是輸入框裡的新草稿；草稿保留',async()=>{
 const bodies:Record<string,unknown>[]=[];
 const conversation=row(1,'會話甲','2026-12-12T00:00:00Z',[turn(1,'失敗的問題','failed')]);
 serve([conversation],async body=>{bodies.push(body);return reply({code:'PROVIDER_ERROR'},502);});
 render(<Conversations/>);
 await userEvent.type(await screen.findByLabelText('會話訊息'),'下一題草稿');
 expect(screen.getByText(/重試內容：失敗的問題/)).toBeInTheDocument();
 await userEvent.click(screen.getByRole('button',{name:'以新請求重試'}));
 expect(bodies[0].message).toBe('失敗的問題');
 expect(screen.getByLabelText('會話訊息')).toHaveValue('下一題草稿');
});

test('等待回覆時仍可輸入下一則；送出成功只清掉剛送出的那段，期間新打的字保留',async()=>{
 let release:(r:Response)=>void=()=>{};
 const conversation=row(1,'會話甲','2026-12-12T00:00:00Z');
 serve([conversation],body=>new Promise(resolve=>{release=()=>{
  const done=turn(9,String(body.message),'completed');done.request_id=String(body.request_id);
  conversation.turns=[done];conversation.revision=1;resolve(reply({conversation_id:conversation.id,revision:1,turn:done}));};}));
 render(<Conversations/>);
 const box=await screen.findByLabelText('會話訊息');
 await userEvent.type(box,'第一題');
 await userEvent.click(screen.getByRole('button',{name:'送出會話訊息'}));
 expect(box).toBeEnabled();
 expect(screen.getByRole('button',{name:'送出會話訊息'})).toBeDisabled();
 await userEvent.clear(box);await userEvent.type(box,'第二題');
 release(new Response());
 await screen.findByText('合成回答');
 expect(box).toHaveValue('第二題');
});

test('輸入框下方常駐顯示碼位數與上限，超過即標示',async()=>{
 serve([row(1,'會話甲','2026-12-12T00:00:00Z')]);
 render(<Conversations/>);
 const box=await screen.findByLabelText('會話訊息');
 expect(screen.getByText('0／11,000')).toBeInTheDocument();
 await userEvent.type(box,'𠀀ab');
 expect(screen.getByText('3／11,000')).toBeInTheDocument();
});

test('會話標題列彙總各輪實際去向：送雲端、遮罩、本地、拒絕各幾輪',async()=>{
 serve([row(1,'會話甲','2026-12-12T00:00:00Z',[turn(1,'甲','completed','CLOUD'),turn(2,'乙','completed','CLOUD_MASKED','SENSITIVE'),turn(3,'丙','completed','CLOUD'),turn(4,'丁','completed','BLOCK','HIGH_RISK'),turn(5,'戊','failed')])]);
 render(<Conversations/>);
 const summary=await screen.findByRole('list',{name:'本會話去向統計'});
 expect(summary).toHaveTextContent('送雲端 2');
 expect(summary).toHaveTextContent('遮罩後送雲端 1');
 expect(summary).toHaveTextContent('已拒絕 1');
 expect(summary).not.toHaveTextContent('本地');
});

test('送出鈕不可用時以可見文字說明原因',async()=>{
 serve([row(1,'會話甲','2026-12-12T00:00:00Z')]);
 render(<Conversations/>);
 await screen.findByLabelText('會話訊息');
 const send=screen.getByRole('button',{name:'送出會話訊息'});
 expect(send).toBeDisabled();
 expect(send).toHaveAccessibleDescription('請先輸入訊息');
});

test('重試不得帶草稿上的標記：送出的是失敗那輪原文與那輪自己的標記（評審 B-1 負例）',async()=>{
 const bodies:Record<string,unknown>[]=[];
 const failed={...turn(1,'王小明身分證A123456789','failed'),marks:[{start:0,end:3,action:'MASK'}]};
 serve([row(1,'會話甲','2026-12-12T00:00:00Z',[failed])],async body=>{bodies.push(body);return reply({code:'PROVIDER_ERROR'},502);});
 render(<Conversations/>);
 await userEvent.type(await screen.findByLabelText('會話訊息'),'這段草稿全部放行沒關係');
 await userEvent.click(screen.getByRole('button',{name:'標記後送出'}));
 select(screen.getByLabelText('標記原文'),0,11);
 await userEvent.click(within(screen.getByRole('toolbar',{name:'標記工具列'})).getByRole('button',{name:'放行'}));
 expect(screen.getByRole('button',{name:'標記後送出'})).toHaveAttribute('aria-pressed','true');
 await userEvent.click(screen.getByRole('button',{name:'以新請求重試'}));
 expect(bodies[0].message).toBe('王小明身分證A123456789');
 expect(bodies[0].marks).toEqual([{start:0,end:3,action:'MASK'}]);
});

function select(editor:HTMLElement,start:number,end:number){
 const walker=document.createTreeWalker(editor,NodeFilter.SHOW_TEXT);const range=document.createRange();let seen=0;
 for(let node=walker.nextNode();node;node=walker.nextNode()){
  const points=Array.from(node.textContent??'');const units=(n:number)=>points.slice(0,n).join('').length;
  if(start>=seen&&start<=seen+points.length)range.setStart(node,units(start-seen));
  if(end>=seen&&end<=seen+points.length){range.setEnd(node,units(end-seen));break;}
  seen+=points.length;
 }
 const selection=window.getSelection()!;selection.removeAllRanges();selection.addRange(range);fireEvent.mouseUp(editor);
}
