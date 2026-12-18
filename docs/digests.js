let digestDays=7,digestState='';
function digestLog(){
 const states=['Accepted','Failed','Uncertain','Sending'];
 const samples=unitId>1?[]:[
  [0,3,'it',2,1,''],[0,0,'head',2,1,''],[1,1,'manager',1,4,'SMTPAuthenticationError (535)'],
  [2,2,'it',3,2,'SMTPServerDisconnected'],[3,0,'manager',2,3,''],[9,0,'head',5,2,'']
 ];
 const rows=samples.filter(([days])=>days<digestDays);
 const visible=rows.filter(r=>!digestState||states[r[1]]===digestState);
 return `<section class="panel"><div class="line"><h2>Daily inspection summaries</h2><span class="pill c2">Simulated</span></div>
 <p>Fictional delivery records for ${encode(groupData.units[unitId])}. No emails are sent.</p>
 <div class="actions roundtabs"><label>Period <select id="digestDays">${[7,30].map(n=>`<option value="${n}" ${n===digestDays?'selected':''}>${n} days</option>`).join('')}</select></label>
 <label>Status <select id="digestState"><option value="">All statuses</option>${states.map(s=>`<option ${s===digestState?'selected':''}>${s}</option>`).join('')}</select></label></div></section>
 ${metrics(states.map((s,i)=>[s,rows.filter(r=>r[1]===i).length,'Last '+digestDays+' days',['✓','!','?','◷'][i]]))}
 <section class="panel"><h2>Delivery attempts · ${visible.length}</h2><p>Accepted means the mail backend accepted the message. Inbox delivery is unconfirmed.</p>
 ${visible.map(([ago,k,user,c,r,error])=>{
 const d=new Date();d.setDate(d.getDate()-ago);
 return `<div class="covitem"><div><strong>${user}.${unitId+1}@example.com</strong> · ${roundDate(d)}<br><small>${c} complaint visits · ${r} scheduled rounds</small>
 ${error?`<p>${error}</p>`:''}<details><summary>Preview message</summary><strong>CleanPulse · Overdue inspections</strong><p>${encode(groupData.units[unitId])} · ${roundDate(d)}<br>Complaint visits overdue: ${c}<br>Scheduled rounds overdue: ${r}<br>Review target: 60 minutes.<br>Select this hospital after signing in to review pending work.</p></details></div>
 <span class="pill c${k===0?3:k===1?1:2}">${states[k]}</span></div>`
 }).join('')||'<p>No attempts match this selection.</p>'}</section>`
}
