let roundView='open',roundMine=false;
function writeRounds(rows){
 localStorage.setItem('cp-rounds-'+unitId,JSON.stringify(rows))
}
function readRounds(){
 const saved=JSON.parse(localStorage.getItem('cp-rounds-'+unitId));
 if(saved)return saved;
 const now=Date.now();
 const rows=[-12,-45,90,-180,-1800].map((offset,i)=>({
  id:i+1,batch:i,start:now+offset*minute,due:now+(offset+30)*minute,site:i,
  owner:i===1?'ST001 · Staff':'',instructions:['Check soap and dry the floor','Clean high-touch surfaces','Wipe dining tables','',''][i],
  done:i===3?now-160*minute:null,by:i===3?'ST001 · Staff':''
 }));
 writeRounds(rows);return rows
}
function roundState(r,now){
 if(r.cancelled)return 'Cancelled';
 if(r.done)return r.done<=r.due?'On time':'Late';
 return now<r.start?'Upcoming':now<=r.due?'Due now':now<=r.due+1440*minute?'Overdue':'Missed'
}
function roundDate(d){
 return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')
}
function roundPlanner(){
 const start=new Date(),end=new Date();end.setDate(start.getDate()+6);
 const [,day,hour,site,lead]=route();
 const draft=/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(day)&&day>roundDate(start)&&/^(0[02468]|1[02468]|2[02])$/.test(hour);
 const staff=incomingStaff();
 return `<a class="btn" href="#insights/coverage">Check peak coverage</a><details class="panel rplan" ${draft?"open":""}><summary>Schedule a round</summary>
 ${draft?"<p>Draft from "+(lead==="early"?"Prevention":"Insights")+". Check the location and time before creating visits.</p>":""}<p>Choose up to 90 days within the next year. Only future visits are added. Use fictional details.</p>
 <form id="roundplan"><label>Location<select name="site" required>${draft&&!site?'<option value="">Choose a location</option>':''}${sites.map((s,i)=>`<option value="${i}" ${draft&&String(i)===site?"selected":""}>${s}</option>`).join('')}</select></label>
 <label>Assigned to<select name="owner"><option value="">Shared staff queue</option>${staff.map(s=>`<option>${encode(s)}</option>`).join('')}</select></label>
 <label>First date<input type="date" name="start" required min="${roundDate(start)}" value="${draft?day:roundDate(start)}"></label>
 <label>Through<input type="date" name="end" required value="${draft?day:roundDate(end)}"></label>
 <label>Start time<input type="time" required name="clock" value="${draft&&lead==="early"&&+hour?String(+hour-1).padStart(2,"0")+":30":(draft?hour:"09")+":00"}"></label>
 <label>Window (minutes)<input type="number" name="minutes" min="5" max="240" value="30" required></label>
 <div class="actions">${['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map((d,i)=>`<label><input type="checkbox" checked name="days" value="${(i+1)%7}"> ${d}</label>`).join('')}</div>
 <label>Instructions<input name="instructions" maxlength="200"></label><button class="go">Create visits</button></form></details>`
}
function savePlan(e){
 e.preventDefault();if(!session||session.level===3)return;
 const f=new FormData(e.target),rows=readRounds(),batch=Date.now(),added=[];
 const d=new Date(f.get('start')+'T12:00'),end=new Date(f.get('end')+'T12:00'),limit=new Date();
 limit.setDate(limit.getDate()+365);
 if(f.get('start')<roundDate(new Date())||f.get('end')>roundDate(limit)||end<d)return toast('Choose dates within the next year');
 for(let n=0;d<=end;n++,d.setDate(d.getDate()+1)){
  if(n>=90)return toast('Select up to 90 days');
  const start=Date.parse(roundDate(d)+'T'+f.get('clock')),site=+f.get('site');
  if(start<=batch||!f.getAll('days').includes(String(d.getDay())))continue;
  if(rows.some(r=>!r.cancelled&&r.start===start&&r.site===site))return toast('Duplicate start time. No visits added.');
  added.push({id:batch+n,batch,site,start,due:start+minute*Number(f.get('minutes')),owner:f.get('owner'),instructions:f.get('instructions')})
 }
 if(!added.length)return toast('No future visits match your selection');
 writeRounds(rows.concat(added));roundView='next';roundMine=false;if(route()[1])history.replaceState(null,"","#rounds");render();toast(added.length+' visits scheduled')
}
const receiptMinutes=()=>groupData.receiptMinutes?.[unitId]??15;
const receiptDue=r=>r.transfers.at(-1).time+receiptMinutes()*minute;
function saveReceiptTarget(e){
 e.preventDefault();
 const n=Number(e.target.elements.minutes.value);
 if(!session||session.level>=3||Number(e.target.dataset.unit)!==unitId)return;
 if(!Number.isInteger(n)||n<1||n>1440)return toast('Choose 1–1440 minutes');
 (groupData.receiptMinutes??={})[unitId]=n;
 persist();roundView='receipts';roundMine=false;render();toast('Receipt target updated')
}
function receiptSettings(){
 return `<details class="panel rplan"><summary>Transfer receipt target · ${receiptMinutes()} min</summary>
 <form id="receiptTarget" class="adminform" data-unit="${unitId}"><label>Minutes after transfer <input type="number" required min="1" max="1440" name="minutes" value="${receiptMinutes()}"></label><button class="go">Save target</button></form>
 <small>Applies immediately to pending and future transfers at this hospital. Cleaning deadlines stay unchanged.</small></details>`
}
function roundPage(){
 const now=Date.now(),today=new Date(now),first=new Date(now);
 first.setHours(0,0,0,0);first.setDate(first.getDate()-27);
 const all=readRounds(),pending=r=>r.done&&!r.reviewed&&!r.cancelled;
 if(roundView==='inspect'&&session.level>=3)roundView='open';
 const rows=all.filter(r=>!roundMine||r.owner===session.name).filter(r=>{
  if(roundView==='unconfirmed')return pendingReceipt(r,now)&&receiptDue(r)<now;
  if(roundView==='receipts')return pendingReceipt(r,now);
  if(roundView==='inspect')return pending(r);
  if(roundView==='history')return r.start>=first&&r.start<=now;
  if(roundView==='next')return roundState(r,now)==='Upcoming';
  if(roundView==='today')return new Date(r.start).toDateString()===today.toDateString();
  return ['Due now','Overdue'].includes(roundState(r,now))
 }).sort((a,b)=>(a.start-b.start)*(roundView==='history'?-1:1));
 if(['receipts','unconfirmed'].includes(roundView))rows.sort((a,b)=>receiptDue(a)-receiptDue(b));
 if(roundView==='inspect'){
  const focus=reviewFocus?.unit===unitId&&reviewFocus.round?reviewFocus.id:null;
  rows.sort((a,b)=>Number(b.id===focus)-Number(a.id===focus)||a.done-b.done)
 }
 const count=(...states)=>rows.filter(r=>states.includes(roundState(r,now))).length;
 const stamp=t=>new Date(t).toLocaleString('en-GB',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
 const manager=session.level<3;
 return (manager?receiptSettings()+roundPlanner():'')+`<div class="actions roundtabs">${Object.entries({today:'Today',open:'Due & overdue',next:'Upcoming',receipts:`Awaiting receipt (${all.filter(r=>pendingReceipt(r,now)).length})`,unconfirmed:`Overdue receipts (${all.filter(r=>pendingReceipt(r,now)&&receiptDue(r)<now).length})`,history:'28-day history',...(manager?{inspect:`Awaiting inspection (${all.filter(pending).length})`}:{})}).map(([k,v])=>`<button class="${roundView===k?'go':''}" data-action="round-view" data-id="${k}">${v}</button>`).join('')}<button data-action="round-mine">${roundMine?'Show all visits':'My assignments'}</button></div>`
 +metrics([['Upcoming',count('Upcoming'),'In this view','◷'],['Due now',count('Due now'),'Within window','◎'],['Overdue or missed',count('Overdue','Missed'),'Past deadline','!'],['Completed',count('On time','Late'),'On time or late','✓']])
 +`<section class="panel"><div class="line"><h2>Visits · local time</h2><button data-action="round-refresh">Refresh</button></div><p>Overdue visits close as missed 24 hours after the deadline.</p>${rows.map(r=>{
 const state=roundState(r,now),canFinish=['Due now','Overdue'].includes(state)&&(manager||!r.owner||r.owner===session.name);
 return `<div class="visit"><div><b>${sites[r.site]}</b> <small>#${r.id}${r.original?` · Repeat of #${r.original}`:""}</small> <span class="pill c${['Overdue','Missed','Late'].includes(state)?1:state==='On time'?3:2}">${state}</span>
 <p>${stamp(r.start)} – ${stamp(r.due)} · ${encode(r.owner||'Shared staff queue')}</p>${encode(r.instructions||'')}
 ${['Upcoming','Due now','Overdue'].includes(state)?transferControl(r,true):''}
 ${pendingReceipt(r,now)?`<div class="notice">${receiptDue(r)<now?'<strong class="pill c1">Receipt overdue</strong>':'Awaiting receipt'} · Waiting ${Math.floor((now-r.transfers.at(-1).time)/minute)} min · Acknowledge by ${stamp(receiptDue(r))}<br> ${encode(r.transfers.at(-1).reason)} ${r.owner===session.name?`<button class="go" data-action="round-ack" data-id="${r.id}-${r.transfers.length}">Acknowledge transfer</button>`:''}</div>`:''}
 ${r.transfers?.length?`<details><summary>Transfer history · ${r.transfers.length}</summary>${transferHistory(r)}</details>`:''}${canFinish?taskBoxes(r.site,'round'+r.id):taskHistory(r.confirmations)}
 ${r.done?`<p>Completed ${stamp(r.done)} by ${encode(r.by)} · ${encode(r.note||'')}</p><strong>${r.reviewed?r.follow?'Repeat requested':'Approved':'Awaiting inspection'}</strong>${r.reviewed?`<p>${encode(r.reviewer)} · ${stamp(r.reviewed)} · ${encode(r.reviewNote)} ${r.follow?`· Follow-up #${r.follow}`:''}</p>`:''}`:''}</div>
 <div class="actions">${manager&&pending(r)?inspectionControls(r):canFinish?`<button class="go" data-action="round-finish" data-id="${r.id}">Complete visit</button>`:manager&&state==='Upcoming'?`<button data-action="round-cancel" data-id="${r.id}">Cancel visit</button><button data-action="round-series" data-id="${r.id}">Cancel from here</button>`:''}</div></div>`
 }).join('')||'<p>No visits in this view.</p>'}</section>`
}
function roundAction(action,id){
 if(!session)return;
 if(action==='round-repeat'||action==='round-approve')return reviewRound(id,action==='round-repeat');
 if(action==='round-ack')return receiveTransfer(id);
 if(action==='round-receipts'){roundMine=false;roundView='receipts';if(location.hash==='#rounds')render();else location.hash='rounds';return}
 if(action==='round-view'){roundView=id;if(id==='inspect'||id==='receipts'||id==='unconfirmed')roundMine=false}
 if(action==='round-mine')roundMine=!roundMine;
 if(['round-finish','round-series','round-cancel'].includes(action)){
  const finish=action==='round-finish',series=action==='round-series';
  const current=readRounds().find(x=>x.id===+id);
  if(!current)return render();
  const items=finish?confirmedTasks(current.site,'round'+id):[];
  if(!items)return;
  const note=finish?prompt('Optional completion note · fictional details only',''):'';
  if(note===null||(!finish&&!confirm(series?'Cancel this and later visits in this series?':'Cancel this visit?')))return;
  const rows=readRounds(),r=rows.find(x=>x.id===+id),now=Date.now();
  if(!r)return render();
  if(finish&&['Due now','Overdue'].includes(roundState(r,now))&&(session.level<3||!r.owner||r.owner===session.name)){
   Object.assign(r,{confirmations:[{visit:1,items}],done:now,by:session.name,note:note.slice(0,200)});roundView='history'
  }else if(!finish&&session.level<3&&roundState(r,now)==='Upcoming'){
   for(const x of rows)if(x===r||(series&&x.batch===r.batch&&x.start>=r.start))x.cancelled=true
  }else return render();
  writeRounds(rows)
 }
 render()
}

function inspectionControls(r){
 return `<div class="roundreview"><label>Inspection note (required for repeat)<textarea id="review-${r.id}" rows="2" maxlength="200" placeholder="Use fictional details only"></textarea></label>
 <small>Repeat cleaning starts immediately in the shared queue with the same time allowance.</small>
 <div class="actions"><button class="go" data-action="round-approve" data-id="${r.id}">Approve</button><button data-action="round-repeat" data-id="${r.id}">Request repeat</button></div></div>`
}
function reviewRound(id,repeat){
 if(!session||session.level>=3)return;
 const rows=readRounds(),r=rows.find(x=>x.id===Number(id));
 if(!r?.done||r.reviewed||r.cancelled)return render();
 const note=document.querySelector('#review-'+r.id).value.trim();
 if(note.length>200||repeat&&!note)return toast('Enter a repeat reason of up to 200 characters');
 const now=Date.now();
 Object.assign(r,{reviewed:now,reviewer:session.name,reviewNote:note});
 if(repeat){
  const child=rows.reduce((n,x)=>Math.max(n,x.id+1),now);
  r.follow=child;
  rows.push({id:child,original:r.id,batch:child,start:now,due:now+(r.due-r.start),site:r.site,owner:'',instructions:note});
 }
 writeRounds(rows);roundMine=false;roundView=repeat?'open':'inspect';render();
 toast(repeat?'Repeat visit sent to the shared queue':'Visit approved')
}

function pendingReceipt(r,now){
 const x=r.transfers?.at(-1);
 return x?.receiptRequired&&!x.received&&x.to===r.owner&&(session.level<3||session.name===r.owner)&&['Upcoming','Due now','Overdue'].includes(roundState(r,now))
}
function receiptBanner(){
 const now=Date.now(),waiting=readRounds().filter(r=>pendingReceipt(r,now)),count=waiting.length;
 return count?`<div class="review-reminder">Round transfers awaiting receipt · ${count} · Overdue ${waiting.filter(r=>receiptDue(r)<now).length}<button data-action="round-receipts">Review transfers</button></div>`:''
}
function receiveTransfer(id){
 const [visit,version]=id.split('-').map(Number),rows=readRounds(),r=rows.find(v=>v.id===visit);
 if(!r||r.owner!==session.name||!pendingReceipt(r,Date.now())||r.transfers.length!==version)return render();
 r.transfers.at(-1).received=Date.now();writeRounds(rows);render();toast('Transfer acknowledged. Cleaning remains pending.')
}
setInterval(()=>{
 const box=document.getElementById('receiptMount');
 if(!box||document.hidden||!session)return;
 const content=receiptBanner();if(box.innerHTML!==content)box.innerHTML=content
},60000)
