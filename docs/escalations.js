function escalationRules(){
 return groupData.escalations?.[unitId]||{enabled:false,head:30,it:90}
}
function updateEscalations(e){
 e.preventDefault();
 if(session?.level!==0||Number(e.target.dataset.unit)!==unitId)return;
 const f=e.target.elements,head=Number(f.head.value),it=Number(f.it.value);
 if(!Number.isInteger(head)||!Number.isInteger(it)||head<1||head>=it||it>1440)return toast('IT Manager must follow the Head within 24 hours');
 (groupData.escalations??={})[unitId]={enabled:f.enabled.checked,head,it};
 persist();render();toast('Escalation rules saved')
}
function escalationPage(){
 const {enabled,head,it}=escalationRules(),now=Date.now();
 const stages=[['L1 · Manager',0,2,'MG001'],['L2 · Housekeeping Head',head,1,'HD001'],['L3 · IT Manager',it,0,'IT001']];
 const recipient=(level,account)=>[account,...groupData.users.filter(u=>u.unit===unitId&&u.level===level).map(u=>u.name)].map(encode).join(', ');
 const items=data.filter(open).sort((a,b)=>a.start-b.start);
 return `<section class="panel"><h2>${enabled?'Staged escalation':'Management broadcast'} enabled</h2>
 <p>${enabled?'Each level is notified once per unresolved visit.':'All management roles are alerted at the resolution deadline. Stages below are inactive.'}</p>
 ${stages.map(([label,delay,level,account])=>`<div class="covitem"><strong>${label}</strong><span>${delay?delay+' min after deadline':'At deadline'}</span><span>${recipient(level,account)}</span></div>`).join('')}
 ${session.level===0?`<details class="rplan"><summary>Configure escalation</summary>
 <form id="escalationRules" data-unit="${unitId}">
 <label><input type="checkbox" name="enabled" ${enabled?'checked':''}> Enable staged escalation</label>
 <label>Head · minutes after deadline<input type="number" name="head" min="1" max="1439" required value="${head}"></label>
 <label>IT Manager · minutes after deadline<input type="number" name="it" min="2" max="1440" required value="${it}"></label>
 <button class="go">Save rules</button></form></details>`:''}</section>
 ${dispatchPanel()}<section class="panel"><h2>Open request simulation</h2><p>Shows the highest level due under your current rules. Demo deadlines are 30 minutes after opening. No messages are sent.</p>
 ${items.map(r=>{
 const minutes=Math.floor((now-r.start)/minute)-30;
 const stage=stages.filter(s=>minutes>=s[1]).at(-1);
 return `<div class="covitem"><div><strong>${sites[r.site]} · CP-${r.id}</strong><br><small>${minutes<0?-minutes+' min remaining':minutes+' min past deadline'}</small></div><span class="pill ${stage?'c1':'c3'}">${!stage?'Within target':enabled?stage[0]:'All management'}</span></div>`
 }).join('')||'<p>No open requests.</p>'}</section>`
}

const dispatchRules=()=>groupData.dispatch?.[unitId]||{enabled:false,minutes:10};
function saveDispatch(e){
 e.preventDefault();
 const f=e.target.elements,n=Number(f.wait.value);
 if(session?.level!==0||+e.target.dataset.unit!==unitId||!Number.isInteger(n)||n<1||n>1440)return;
 (groupData.dispatch??={})[unitId]={enabled:f.auto.checked,minutes:n};
 persist();render();toast('Reassignment settings saved')
}
function checkWaiting(now=Date.now()){
 const config=dispatchRules();
 if(!config.enabled)return;
 const team=['ST001 · Staff','ST002 · Staff'];
 const busy=new Set(data.filter(r=>r.queue==='staff'&&open(r)).map(r=>r.owner));
 const waiting=r=>r.waitingSince||r.start;
 const tasks=data.filter(r=>r.queue==='staff'&&r.state==='new'&&!r.autoAt&&now-waiting(r)>=config.minutes*minute).sort((a,b)=>waiting(a)-waiting(b));
 for(const r of tasks){
  const primary=team[r.site%2],old=r.owner;
  const worker=[primary,...team].find(u=>u!==old&&!busy.has(u));
  r.autoAt=now;r.owner=worker||'';
  if(old)busy.delete(old);
  if(worker)busy.add(worker);
  (r.transfers??=[]).push({from:old||'Shared queue',to:worker||'Shared queue',actor:'Automatic reassignment',reason:worker?'Unattended request':'No backup available',time:now});
 }
 if(tasks.length)save()
}
function dispatchPanel(){
 const config=dispatchRules();
 const events=data.flatMap(r=>(r.transfers||[]).filter(x=>x.actor==='Automatic reassignment').map(x=>({...x,id:r.id,site:r.site}))).sort((a,b)=>b.time-a.time);
 return `<section class="panel"><h2>Automatic reassignment · ${config.enabled?'Enabled':'Disabled'}</h2>
 <p>Check unstarted cleaning requests after ${config.minutes} minutes. The demo checks on page navigation and refresh using two fictional on-shift workers. If both are busy, work returns to the shared queue.</p>
 ${session.level===0?`<form id="dispatchRules" class="adminform" data-unit="${unitId}"><label><input type="checkbox" name="auto" ${config.enabled?'checked':''}> Enable automatic reassignment</label><label>Minutes without a start <input type="number" required min="1" max="1440" name="wait" value="${config.minutes}"></label><button class="go">Save reassignment</button></form>`:''}
 <h3>Reassignment history</h3>${events.map(x=>`<div class="covitem"><div><strong>${sites[x.site]} · CP-${x.id}</strong><small>${new Date(x.time).toLocaleString()} · ${x.reason}</small></div><span>${encode(x.from)} → ${encode(x.to)}</span></div>`).join('')||'<p>No automatic reassignments yet.</p>'}</section>`
}
