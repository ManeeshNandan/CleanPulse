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
 <section class="panel"><h2>Open request simulation</h2><p>Shows the highest level due under your current rules. Demo deadlines are 30 minutes after opening. No messages are sent.</p>
 ${items.map(r=>{
 const minutes=Math.floor((now-r.start)/minute)-30;
 const stage=stages.filter(s=>minutes>=s[1]).at(-1);
 return `<div class="covitem"><div><strong>${sites[r.site]} · CP-${r.id}</strong><br><small>${minutes<0?-minutes+' min remaining':minutes+' min past deadline'}</small></div><span class="pill ${stage?'c1':'c3'}">${!stage?'Within target':enabled?stage[0]:'All management'}</span></div>`
 }).join('')||'<p>No open requests.</p>'}</section>`
}
