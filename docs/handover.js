let receivedTab=false;
function handoverNotes(){
 const saved=localStorage.getItem('cp-handover-'+unitId);
 return saved?JSON.parse(saved):unitId<2?[{id:1,author:'Night shift · Demo',time:Date.now()-45*minute,note:'Check the soap dispensers in the OPD washroom before the morning round.'}]:[]
}
function handoverPage(){
 const now=Date.now(),notes=handoverNotes(),requests=data.filter(r=>r.queue==='staff'&&open(r));
 const visits=readRounds().filter(r=>['Overdue','Due now'].includes(roundState(r,now)));
 const work=requests.map(r=>({task:r,owner:r.owner||'Shared queue',label:'CP-'+r.id,site:r.site,due:r.start+30*minute,link:'<a class="btn" href="#staff">Staff queue</a>'}))
 .concat(visits.map(r=>({visit:r,label:'Round #'+r.id,site:r.site,due:r.due,owner:r.owner||'Shared queue',link:'<button data-action="handover-rounds">Open rounds</button>'}))).sort((a,b)=>a.due-b.due);
 const stamp=t=>new Date(t).toLocaleString('en-GB',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
 const shown=notes.filter(n=>!!n.received===receivedTab).sort((a,b)=>(b.received||b.time)-(a.received||a.time));
 return metrics([['Open cleaning requests',requests.length,'Housekeeping only','✓'],['Rounds due',visits.length,'Including overdue','◷'],['Overdue work',work.filter(x=>x.due<now).length,'Past deadline','!'],['Awaiting receipt',notes.filter(n=>!n.received).length,'Team notes','✉']])+`
 <section class="panel"><div class="line"><h2>Team notes</h2><button data-action="handover-refresh">Refresh</button></div>
 <form class="handoff" id="handoverNote"><label>Note for the next shift<textarea required maxlength="400" name="note" rows="3" placeholder="Include the location, remaining work and next step"></textarea></label>
 <small>Fictional details only. Demo notes stay in this browser.</small><button class="go">Post note</button></form>
 <div class="actions roundtabs"><button data-action="handover-pending" class="${receivedTab?'':'go'}">Awaiting receipt</button><button data-action="handover-history" class="${receivedTab?'go':''}">Acknowledged</button></div>
 <p>One colleague can acknowledge a note. This leaves assignments and work status unchanged.</p>
 ${shown.map(n=>`<div class="covitem"><div><strong>${encode(n.author)}</strong> · ${stamp(n.time)}<p>${encode(n.note)}</p>${n.received?`<small>Received by ${encode(n.by)} · ${stamp(n.received)}</small>`:''}</div>${!n.received&&n.author!==session.name?`<button class="go" data-action="handover-ack" data-id="${n.id}">Acknowledge</button>`:''}</div>`).join('')||'<p>No notes in this view.</p>'}</section>
 <section class="panel"><h2>Unfinished work · earliest deadline first</h2>${work.map(w=>`<div class="covitem"><div><strong>${sites[w.site]}</strong> · ${w.label}<br><small>${w.owner?encode(w.owner)+' · ':''}Due ${stamp(w.due)}</small></div>${w.due<now?'<span class="pill c1">Overdue</span>':''}${w.link}${transferControl(w.task||w.visit,!!w.visit)}</div>`).join('')||'<p>No open requests or due rounds.</p>'}</section>`
}
function postHandover(e){
 e.preventDefault();
 const note=e.target.elements.note.value.trim();
 if(!session||!note||note.length>400)return toast('Enter a note of 1–400 characters');
 const notes=handoverNotes(),time=Date.now();
 notes.unshift({id:time,author:session.name,time,note});
 localStorage.setItem('cp-handover-'+unitId,JSON.stringify(notes));
 receivedTab=false;render()
}
function handoverAction(action,id){
 if(!session)return;
 if(action==='handover-rounds'){roundView='open';roundMine=false;location.hash='rounds';return}
 if(action==='handover-history')receivedTab=true;
 if(action==='handover-pending')receivedTab=false;
 if(action==='handover-ack'){
  const notes=handoverNotes(),n=notes.find(x=>x.id===+id);
  if(!n||n.received||n.author===session.name)return render();
  n.received=Date.now();n.by=session.name;
  localStorage.setItem('cp-handover-'+unitId,JSON.stringify(notes));
  receivedTab=true
 }
 render()
}

function incomingStaff(){
 return ['ST001 · Staff','ST002 · Staff',...groupData.users.filter(u=>u.level===3&&u.unit===unitId).map(u=>u.name)]
}
function transferControl(r,round=false){
 if(!r||session.level===3)return '';
 const staff=incomingStaff().filter(name=>name!==r.owner);
 return `<details class="transfer"><summary>Transfer ${round?'round':'request'}</summary>
 <form class="handoff" data-transfer="${r.id}" data-kind="${round?'round':'request'}" data-unit="${unitId}" data-version="${r.transfers?.length||0}">
 <label>Incoming staff<select name="worker" required><option value="">Choose staff</option>${staff.map(s=>`<option>${encode(s)}</option>`).join('')}</select></label>
 <label>Reason<textarea required maxlength="150" name="reason" rows="2" placeholder="Use fictional details only"></textarea></label>
 <small>Current status and deadline stay unchanged.</small><button class="go">Confirm transfer</button></form></details>`
}
function transferHistory(r){
 return (r.transfers||[]).map(x=>`<small>${encode(x.from)} → ${encode(x.to)} · ${encode(x.actor)} · ${new Date(x.time).toLocaleString()} · ${encode(x.reason)}${x.received?' · Received '+new Date(x.received).toLocaleString():''}</small>`).join('')
}
function transferRequest(e){
 e.preventDefault();
 const f=e.target,reason=f.elements.reason.value.trim(),worker=f.elements.worker.value;
 if(!session||session.level>=3||+f.dataset.unit!==unitId||!incomingStaff().includes(worker))return;
 const round=f.dataset.kind==='round';
 const rows=round?readRounds():localStorage.getItem(key())?loadData():data;
 const task=rows.find(r=>r.id===Number(f.dataset.transfer));
 if(!task||(round?!['Upcoming','Due now','Overdue'].includes(roundState(task,Date.now())):!open(task)||task.queue!=='staff')||task.owner===worker||(task.transfers?.length||0)!==Number(f.dataset.version))return toast('Assignment changed. Refresh the board.');
 if(!reason||reason.length>150)return toast('Enter a reason of 1–150 characters');
 (task.transfers??=[]).push({receiptRequired:round,from:task.owner||'Shared queue',to:worker,actor:session.name,reason,time:Date.now()});
 task.owner=worker;if(!round)task.waitingSince=Date.now();if(round)writeRounds(rows);else{data=rows;save()}render();toast('Transferred to '+worker)
}
