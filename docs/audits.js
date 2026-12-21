let auditSite=0;
function auditTasks(){
 const list=tasksFor(auditSite);
 return list.length?list:['Floor clean and dry','Surfaces clean','Waste removed'];
}
function auditRows(){
 const saved=localStorage.getItem('cp-audit-'+unitId);
 if(saved)return JSON.parse(saved);
 if(unitId>1)return [];
 return [{site:0,department:'Outpatient',auditor:'MG001',time:Date.now()-3600000,answers:[['Soap available','pass'],['Floor dry','fail']],owner:'ST001 · Staff',note:'Dry the floor and check again.',state:'open',history:[]}];
}
const recentAudits=()=>auditRows().filter(a=>a.time>=Date.now()-30*86400000);
function auditPage(){
 const manager=session.level<3,stats=new Map();
 const rows=auditRows().map((a,i)=>({...a,i})).filter(a=>manager||a.owner===session.name).reverse();
 const pending=rows.filter(a=>['open','review'].includes(a.state));
 const closed=rows.filter(a=>!pending.includes(a)).slice(0,20);
 for(const a of recentAudits()){
  const key=a.department.toLowerCase(),s=stats.get(key)||{name:a.department,pass:0,n:0};
  s.pass+=a.answers.filter(x=>x[1]==='pass').length;s.n+=a.answers.length;stats.set(key,s);
 }
 const card=a=>`<article class="panel"><small>${encode(a.auditor)} · ${new Date(a.time).toLocaleString()}</small>
 <div class="line"><h2>${encode(a.department)} · ${sites[a.site]}</h2><span class="pill c${a.state==='open'?1:a.state==='review'?2:3}">${a.state}</span></div>
 <details><summary>Checklist results</summary>${a.answers.map(([q,v])=>`<p>${v} · ${encode(q)}</p>`).join('')}</details>
 ${a.owner?`<p>${encode(a.owner)} · ${encode(a.note)}</p>`:''}
 ${a.history.map(h=>`<p>${encode(h)}</p>`).join('')}
 ${(!manager&&a.state==='open'||manager&&a.state==='review')?`<form class="supply" data-unit="${unitId}" data-audit="${a.i}" data-rev="${a.history.length}"><label>${manager?'Review note · required for return':'Work completed'}<input name="note" maxlength="300" required></label>
 ${manager?'<button class="go" value="verify" formnovalidate>Verify correction</button> <button value="return">Return to staff</button>':'<button class="go" value="submit">Submit for review</button>'}</form>`:''}</article>`;
 return (manager?`<section class="panel"><div class="line"><h2>Department compliance · 30 days</h2><button data-action="audit-export">30-day CSV</button></div>
 ${[...stats.values()].map(s=>`<p class="line"><b>${encode(s.name)}</b><progress value="${s.pass}" max="${s.n}"></progress> ${Math.round(100*s.pass/s.n)}% · ${s.pass}/${s.n} passed</p>`).join('')||'No audits yet.'}</section>
 <details class="panel" open><summary>New audit</summary>
 <form class="supply" data-unit="${unitId}" data-audit="new">
 <label>Location<select id="auditSite">${sites.map((s,i)=>`<option value="${i}" ${auditSite===i?'selected':''}>${s}</option>`).join('')}</select></label>
 <label>Department<input name="department" maxlength="80" required></label>
 ${auditTasks().map((q,i)=>`<label>${encode(q)}<select required name="q${i}"><option value="">Choose result</option><option value="pass">Pass</option><option value="fail">Fail</option></select></label>`).join('')}
 <p>For failures, assign staff and describe the correction. Use fictional information only.</p>
 <select name="worker" aria-label="Staff member"><option value="">Select staff</option>${incomingStaff().map(n=>`<option>${encode(n)}</option>`).join('')}</select>
 <label>Instructions<input name="note" maxlength="300"></label><button class="go" value="record">Record audit</button></form></details>`:'')+
 `<h2>Corrective actions · ${pending.length}</h2>${pending.map(card).join('')||'No outstanding actions.'}<h2>Recently closed</h2>${closed.map(card).join('')}`;
}
function saveAudit(e){
 e.preventDefault();
 const f=e.target,d=f.dataset,v=f.elements,op=e.submitter?.value;
 if(!session||+d.unit!==unitId)return;
 const note=v.note.value.trim(),rows=auditRows(),manager=session.level<3;
 if(d.audit==='new'&&manager){
  const department=v.department.value.trim().replace(/\s+/g,' ');
  const answers=auditTasks().map((q,i)=>[q,v['q'+i].value]);
  const failed=answers.some(a=>a[1]==='fail');
  if(!department||answers.some(a=>!a[1]))return toast('Answer every check and enter a department');
  if(failed&&(!note||!incomingStaff().includes(v.worker.value)))return toast('Choose staff and enter corrective instructions');
  rows.push({site:auditSite,department,answers,auditor:session.name,time:Date.now(),owner:failed?v.worker.value:'',note:failed?note:'',state:failed?'open':'passed',history:[]});
 }else{
  const a=rows[+d.audit];
  if(!a||+d.rev!==a.history.length)return toast('Refresh this audit');
  if(op!=='verify'&&!note)return toast('Enter a note');
  if(!manager&&a.owner===session.name&&a.state==='open'&&op==='submit')a.state='review';
  else if(manager&&a.state==='review'&&['verify','return'].includes(op))a.state=op==='verify'?'verified':'open';
  else return;
  a.history.push([new Date().toISOString(),session.name,op,note].join(' · '));
 }
 localStorage.setItem('cp-audit-'+unitId,JSON.stringify(rows));render();toast('Audit saved');
}
function auditExport(){
 if(!session||session.level===3)return;
 const lines=[['Date','Department','Location','Auditor','Check','Result','Owner','Instructions','Status','History']];
 for(const a of recentAudits())for(const [task,value] of a.answers)
  lines.push([new Date(a.time).toISOString(),a.department,sites[a.site],a.auditor,task,value,a.owner,a.note,a.state,a.history.join(' / ')]);
 const csv=lines.map(row=>row.map(v=>'"'+(/^\s*[=+@-]/.test(v)?"'":'')+v.replaceAll('"','""')+'"').join(',')).join('\r\n');
 const link=document.createElement('a');
 link.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}));
 link.download='housekeeping-audits.csv';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}
