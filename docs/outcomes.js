let overdueOnly=false,reviewFocus=null;
const reviewTarget=()=>groupData.reviewMinutes?.[unitId]??60;
function saveReviewTarget(e){
 e.preventDefault();
 if(!session||session.level>=3)return;
 const value=Number(e.target.elements.minutes.value);
 if(!Number.isInteger(value)||value<1||value>1440)return toast('Choose 1–1440 minutes');
 (groupData.reviewMinutes??={})[unitId]=value;
 persist();render();toast('Hospital review target updated')
}
let outcomeDays=14,outcomeKind='all';
function inspectionData(){
 const pending=[],now=Date.now(),start=now-outcomeDays*86400000;
 const empty=name=>({name,first:0,passed:0,repeats:0,reviewed:0,overdue:0,waiting:0,oldest:null});
 const total=empty('Hospital total'),locations=sites.map(empty);
 function record(site,t,first,pass,source,id){
  if(pass!==null&&(t<start||t>now))return;
  const due=t+reviewTarget()*minute,late=now>due;
  if(pass===null)pending.push({site,t,source,id,due,late});
  for(const row of [locations[site],total]){
   if(pass===null){
    row.waiting++;row.overdue+=Number(late);row.oldest=Math.max(row.oldest||0,Math.floor((now-t)/minute));
   }else{
    row.reviewed++;if(!pass)row.repeats++;
    if(first){row.first++;if(pass)row.passed++}
   }
  }
 }
 if(outcomeKind!=='rounds')for(const r of data){
  if(r.queue!=='staff')continue;
  (r.ends||[]).forEach((t,i)=>{
   const last=i===r.ends.length-1;
   record(r.site,t,i===0,last&&r.state==='inspect'?null:last&&r.state==='verified','Complaint',r.id)
  })
 }
 if(outcomeKind!=='requests')for(const r of readRounds()){
  if(r.done&&!r.cancelled)record(r.site,r.done,!r.original,r.reviewed?!r.follow:null,"Round",r.id)
 }
 const rows=locations.filter(r=>r.waiting||r.reviewed).sort((a,b)=>b.waiting-a.waiting||b.repeats-a.repeats||a.name.localeCompare(b.name));
 for(const r of [total,...rows])r.rate=r.first?(100*r.passed/r.first).toFixed(1):null;
 return {total,rows,now,start,pending:pending.sort((a,b)=>a.t-b.t)}
}
function outcomeReport(){
 const {total:t,rows,pending,now}=inspectionData();
 return `<div class="actions roundtabs"><label>Period <select id="outcomeDays">${[7,14,28].map(n=>`<option value="${n}" ${outcomeDays===n?'selected':''}>${n} days</option>`).join('')}</select></label>
 <label>Visit type <select id="outcomeKind">${Object.entries({all:'All visits',requests:'Complaint cleaning',rounds:'Scheduled rounds'}).map(([k,v])=>`<option value="${k}" ${outcomeKind===k?'selected':''}>${v}</option>`).join('')}</select></label><button data-action="outcome-csv">Download CSV</button></div>
 ${metrics([['First visit pass rate',t.first?t.rate+'%':'—',t.passed+' of '+t.first+' reviewed first visits','✓'],['Reviewed visits',t.reviewed,'Includes follow-ups','◎'],['Repeat decisions',t.repeats,'Across all reviewed visits','↻'],['Awaiting inspection',t.waiting,'All dates','◷']])}
 <section class="panel outlook"><div class="line"><h2>Inspection queue · ${t.overdue} overdue</h2><button data-action="late-only">${overdueOnly?'Show all pending':'Overdue only'}</button></div>
 <p>Review within ${reviewTarget()} minutes of completion. Oldest first, across all dates.</p>
 <details><summary>Change review target</summary><form id="reviewTarget" class="adminform"><label>Minutes after completion <input type="number" required name="minutes" min="1" max="1440" value="${reviewTarget()}"></label><button class="go">Save target</button></form><small>Applies immediately to pending and future inspections at this hospital.</small></details>
 ${pending.filter(x=>!overdueOnly||x.late).map(x=>`<div class="covitem"><div><strong>${sites[x.site]}</strong> · ${x.source}<br><small>Waiting ${Math.floor((now-x.t)/minute)} min · Due ${new Date(x.due).toLocaleString()}</small></div><span class="pill ${x.late?'c1':'c3'}">${x.late?'Overdue':'Within target'}</span><button data-action="${x.source==='Round'?'focus-round':'focus-request'}" data-id="${x.id}">Review visit</button></div>`).join('')||(overdueOnly?'<p>No overdue inspections.</p>':'<p>No pending inspections.</p>')}</section>
 <section class="panel outlook"><h2>Results by location</h2><p>Reviewed visits completed in the last ${outcomeDays} days. Pending inspections include older visits. Follow-up approvals leave first-visit results unchanged.</p>
 <div class="weekscroll" tabindex="0"><table><thead><tr><th>Location</th><th>First visits passed</th><th>Reviewed</th><th>Repeats requested</th><th>Waiting now</th><th>Overdue</th><th>Oldest wait</th></tr></thead><tbody>
 ${rows.map(r=>`<tr><th>${r.name}</th><td>${r.first?`${r.passed}/${r.first} · ${r.rate}%<meter min="0" max="100" value="${r.rate}" aria-label="First visit pass rate"></meter>`:'—'}</td><td>${r.reviewed}</td><td>${r.repeats}</td><td>${r.waiting}</td><td>${r.overdue}</td><td>${r.waiting?r.oldest+' min':'—'}</td></tr>`).join('')||'<tr><td colspan="7">No reviews or pending inspections for this selection.</td></tr>'}
 </tbody></table></div><div class="actions roundtabs">${outcomeKind==='rounds'?'':'<a class="btn" href="#quality">Inspect complaint visits</a>'}${outcomeKind==='requests'?'':'<button class="go" data-action="inspect-rounds">Inspect scheduled rounds</button>'}</div></section>`
}
function exportOutcomes(){
 const {total,rows,now,start}=inspectionData();
 const values=[['Location','Visit type','From','As of','Reviewed','First visits reviewed','First visits passed','First pass %','Repeat decisions','Waiting now','Oldest wait (min)','Overdue inspections','Review target (min)']];
 for(const r of [total,...rows])values.push([r.name,outcomeKind,new Date(start).toISOString(),new Date(now).toISOString(),r.reviewed,r.first,r.passed,r.rate,r.repeats,r.waiting,r.oldest,r.overdue,reviewTarget()]);
 const link=document.createElement('a');
 link.href=URL.createObjectURL(new Blob(['\ufeff',values.map(row=>row.join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
 link.download='inspection-outcomes.csv';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}

function reminderBanner(){
 const cutoff=Date.now()-reviewTarget()*minute;
 const complaints=data.filter(r=>r.state==='inspect'&&r.queue==='staff'&&r.ends?.at(-1)<cutoff).length;
 const rounds=readRounds().filter(r=>r.done&&r.done<cutoff&&!r.reviewed&&!r.cancelled).length;
 if(!complaints&&!rounds)return '';
 return `<div class="review-reminder"><span>${complaints+rounds} overdue · Complaint visits ${complaints} · Scheduled rounds ${rounds}</span><button data-action="reminder-open">Review overdue visits</button></div>`
}
setInterval(()=>{
 const box=document.getElementById('reminderMount');
 if(box&&!document.hidden&&session?.level<3){
  const html=reminderBanner();
  if(box.innerHTML!==html)box.innerHTML=html;
 }
},60000)
