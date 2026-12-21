const auditPlans=()=>JSON.parse(localStorage.getItem('cp-plans-'+unitId)||'[]');
const storePlans=rows=>localStorage.setItem('cp-plans-'+unitId,JSON.stringify(rows));
const auditToday=()=>roundDate(new Date());
function nextAudit(p,today=auditToday()){
 const date=new Date(today+'T12:00:00');
 if(p.frequency==='monthly'){
  for(let i=0;i<2;i++){
   const last=new Date(date.getFullYear(),date.getMonth()+i+1,0);
   last.setDate(Math.min(last.getDate(),Number(p.first.slice(-2))));
   if(roundDate(last)>today)return roundDate(last);
  }
 }
 const weekday=new Date(p.first+'T12:00:00').getDay();
 const step=p.frequency==='daily'?1:((weekday-date.getDay()+7)%7||7);
 date.setDate(date.getDate()+step);
 return roundDate(date);
}
function auditReminder(){
 if(!session||session.level===3)return '';
 const count=auditPlans().filter(p=>p.active&&p.due<=auditToday()).length;
 return count?`<p class="notice"><a href="#audits">${count} scheduled audit(s) due</a></p>`:'';
}
function planPanel(){
 const today=auditToday(),plans=auditPlans();
 const stats=groupData.units.map((name,id)=>{
  if(session.level!==0&&id!==unitId)return '';
  const rows=id===unitId?auditRows():JSON.parse(localStorage.getItem('cp-audit-'+id)||'[]');
  function rate(index){
   const cutoff=Date.now()-86400000*30*index;
   const tasks=rows.filter(a=>a.time<=cutoff&&a.time>cutoff-86400000*30).flatMap(a=>a.answers);
   return tasks.length?100*tasks.filter(t=>t[1]==='pass').length/tasks.length:null;
  }
  const a=rate(0),b=rate(1),pct=n=>n===null?'—':n.toFixed(1)+'%';
  return `<tr><th>${encode(name)}</th><td>${pct(a)}</td><td>${pct(b)}</td><td>${a===null||b===null?'—':(a-b).toFixed(1)+' pp'}</td></tr>`;
 }).join('');
 return `<section class="panel outlook"><h2>${session.level===0?'Hospital benchmarks':'Compliance trend'}</h2>
 <div class="weekscroll"><table><thead><tr><th>Hospital</th><th>Last 30 days</th><th>Prior 30 days</th><th>Change</th></tr></thead><tbody>${stats}</tbody></table></div></section>
 <section class="panel"><h2>Recurring audits</h2><details><summary>Add schedule</summary>
 <form id="newAuditPlan" class="supply" data-unit="${unitId}"><label>Location<select name="place">${sites.map((n,i)=>`<option value="${i}">${n}</option>`).join('')}</select></label>
 <label>Department<input name="department" required maxlength="80"></label>
 <label>Frequency<select name="frequency"><option>daily</option><option>weekly</option><option>monthly</option></select></label>
 <label>First date<input type="date" min="${today}" value="${today}" name="first" required></label><button class="go">Add schedule</button></form></details>
 ${plans.map((p,i)=>`<div class="line"><p><b>${encode(p.department)} · ${sites[p.site]}</b><br>${encode(p.frequency)} · ${encode(p.due)} · ${!p.active?'Paused':p.due<today?'Overdue':p.due===today?'Due today':'Upcoming'}</p>
 <div class="actions">${p.active&&p.due<=today?`<a class="btn go" href="#audits/plan/${i}">Start audit</a>`:''}
 <button data-action="toggle-plan" data-id="${i}">${p.active?'Pause':'Resume'}</button></div></div>`).join('')}</section>`;
}
function saveAuditPlan(e){
 e.preventDefault();
 if(!session||session.level===3||+e.target.dataset.unit!==unitId)return;
 const f=e.target.elements,first=f.first.value,site=+f.place.value,frequency=f.frequency.value;
 const department=f.department.value.trim().replace(/\s+/g,' '),plans=auditPlans();
 if(first<auditToday()||!department||plans.some(p=>p.site===site&&p.frequency===frequency&&p.department===department))return toast('Check date, department and existing schedules');
 plans.push({first,site,department,frequency,due:first,active:true});
 storePlans(plans);render();
}
function togglePlan(i){
 if(!session||session.level===3)return;
 const rows=auditPlans();if(!rows[i])return;
 rows[i].active=!rows[i].active;storePlans(rows);
 location.hash='audits';render();
}
