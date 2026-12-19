function reportWindow(date, period) {
  const end = new Date(date);
  end.setHours(0,0,0,0);
  if(period==='Weekly') end.setDate(end.getDate()-(end.getDay()+6)%7);
  if(period==='Monthly') end.setDate(1);
  const start = new Date(end);
  if(period==='Monthly') start.setMonth(start.getMonth()-1);
  else start.setDate(start.getDate()-(period==='Daily'?1:7));
  return [start,end];
}

function managementReports() {
  const periods=['Daily','Weekly','Monthly'];
  const key='cp-reports-'+JSON.stringify([unitId,session.level,session.name]);
  const selected=(localStorage.getItem(key)||'').split(',');
  const cards=periods.map(period=>{
    const [start,end]=reportWindow(new Date(),period);
    const [previous]=reportWindow(start,period);
    const rows=data.filter(r=>r.time>=start && r.time<end);
    const before=data.filter(r=>r.time>=previous && r.time<start && r.score===1).length;
    const totals=[1,2,3].map(score=>rows.filter(r=>r.score===score).length);
    const hours=Array(24).fill(0);
    rows.filter(r=>r.score===1).forEach(r=>hours[new Date(r.time).getHours()]++);
    const peak=Math.max(...hours);
    const diff=totals[0]-before;
    return `<section class="panel"><h2>${period}</h2>
      <small>${start.toLocaleDateString()} – ${new Date(+end-1).toLocaleDateString()}</small>
      <h3>${rows.length} ratings</h3>
      <div style="display:flex;height:10px;border-radius:8px;overflow:hidden;background:#edf1f4">
      ${totals.map((n,i)=>`<span style="flex:${n};background:${colors[i+1]}"></span>`).join('')}</div>
      <p>${totals.map((n,i)=>labels[i+1]+' '+n).join(' · ')}</p>
      <strong>${diff>0?'+':''}${diff} poor ratings vs prior period</strong>
      <p>Peak hour · ${peak?String(hours.indexOf(peak)).padStart(2,'0')+':00 ('+peak+')':'None'}</p>
      </section>`;
  });
  return `<section class="panel"><h2>Email schedule</h2><p>Completed calendar periods in local time. Preferences stay in this browser. No email is sent.</p>
    <form id="reportPrefs" class="actions" data-key="${encode(key)}">
    ${periods.map(p=>`<label><input type="checkbox" name="period" value="${p}" ${selected.includes(p)?'checked':''}> ${p}</label>`).join('')}
    <button class="go">Save schedule</button></form></section><div class="places">${cards.join('')}</div>`;
}
function saveReportPrefs(event){
  if(event.target.id!=='reportPrefs')return;
  event.preventDefault();
  localStorage.setItem(event.target.dataset.key,new FormData(event.target).getAll('period').join(','));
  toast('Demo schedule saved');
}
