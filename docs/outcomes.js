let outcomeDays=14,outcomeKind='all';
function inspectionData(){
 const now=Date.now(),start=now-outcomeDays*86400000;
 const empty=name=>({name,first:0,passed:0,repeats:0,reviewed:0,waiting:0,oldest:null});
 const total=empty('Hospital total'),locations=sites.map(empty);
 function record(site,t,first,pass){
  if(pass!==null&&(t<start||t>now))return;
  for(const row of [locations[site],total]){
   if(pass===null){
    row.waiting++;row.oldest=Math.max(row.oldest||0,Math.floor((now-t)/minute));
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
   record(r.site,t,i===0,last&&r.state==='inspect'?null:last&&r.state==='verified')
  })
 }
 if(outcomeKind!=='requests')for(const r of readRounds()){
  if(r.done&&!r.cancelled)record(r.site,r.done,!r.original,r.reviewed?!r.follow:null)
 }
 const rows=locations.filter(r=>r.waiting||r.reviewed).sort((a,b)=>b.waiting-a.waiting||b.repeats-a.repeats||a.name.localeCompare(b.name));
 for(const r of [total,...rows])r.rate=r.first?(100*r.passed/r.first).toFixed(1):null;
 return {total,rows,now,start}
}
function outcomeReport(){
 const {total:t,rows}=inspectionData();
 return `<div class="actions roundtabs"><label>Period <select id="outcomeDays">${[7,14,28].map(n=>`<option value="${n}" ${outcomeDays===n?'selected':''}>${n} days</option>`).join('')}</select></label>
 <label>Visit type <select id="outcomeKind">${Object.entries({all:'All visits',requests:'Complaint cleaning',rounds:'Scheduled rounds'}).map(([k,v])=>`<option value="${k}" ${outcomeKind===k?'selected':''}>${v}</option>`).join('')}</select></label><button data-action="outcome-csv">Download CSV</button></div>
 ${metrics([['First visit pass rate',t.first?t.rate+'%':'—',t.passed+' of '+t.first+' reviewed first visits','✓'],['Reviewed visits',t.reviewed,'Includes follow-ups','◎'],['Repeat decisions',t.repeats,'Across all reviewed visits','↻'],['Awaiting inspection',t.waiting,'All dates','◷']])}
 <section class="panel outlook"><h2>Results by location</h2><p>Reviewed visits completed in the last ${outcomeDays} days. Pending inspections include older visits. Follow-up approvals leave first-visit results unchanged.</p>
 <div class="weekscroll" tabindex="0"><table><thead><tr><th>Location</th><th>First visits passed</th><th>Reviewed</th><th>Repeats requested</th><th>Waiting now</th><th>Oldest wait</th></tr></thead><tbody>
 ${rows.map(r=>`<tr><th>${r.name}</th><td>${r.first?`${r.passed}/${r.first} · ${r.rate}%<meter min="0" max="100" value="${r.rate}" aria-label="First visit pass rate"></meter>`:'—'}</td><td>${r.reviewed}</td><td>${r.repeats}</td><td>${r.waiting}</td><td>${r.waiting?r.oldest+' min':'—'}</td></tr>`).join('')||'<tr><td colspan="6">No reviews or pending inspections for this selection.</td></tr>'}
 </tbody></table></div><div class="actions roundtabs">${outcomeKind==='rounds'?'':'<a class="btn" href="#quality">Inspect complaint visits</a>'}${outcomeKind==='requests'?'':'<button class="go" data-action="inspect-rounds">Inspect scheduled rounds</button>'}</div></section>`
}
function exportOutcomes(){
 const {total,rows,now,start}=inspectionData();
 const values=[['Location','Visit type','From','As of','Reviewed','First visits reviewed','First visits passed','First pass %','Repeat decisions','Waiting now','Oldest wait (min)']];
 for(const r of [total,...rows])values.push([r.name,outcomeKind,new Date(start).toISOString(),new Date(now).toISOString(),r.reviewed,r.first,r.passed,r.rate,r.repeats,r.waiting,r.oldest]);
 const link=document.createElement('a');
 link.href=URL.createObjectURL(new Blob(['\ufeff',values.map(row=>row.join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
 link.download='inspection-outcomes.csv';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}
