let visitRecorded=false,qrDays=7;
const qrKey=i=>'cleanpulse-qr-'+unitId+'-'+i;
function qrPaused(i){
 return localStorage.getItem(qrKey(i)+'-paused')==='yes';
}
function pausedForm(i){
 return `<div class="form">${hospitalBrand()}<section class="panel"><h1>Feedback temporarily paused</h1>
 <p>${sites[i]} · Contact staff for immediate cleaning assistance.</p>
 <a class="btn" href="#qr">Back to demo</a></section></div>`;
}
function recordOpen(i){
 const key=qrKey(i)+'-'+roundDate(new Date());
 localStorage.setItem(key,String(1+Number(localStorage.getItem(key)||0)));
}
function qrActivity(){
 const day=new Date();
 day.setHours(0,0,0,0);
 const dates=Array.from({length:qrDays},(_,i)=>{
  if(i)day.setDate(day.getDate()-1);
  return roundDate(day)
 });
 return sites.map((s,i)=>{
  const n=dates.reduce((a,d)=>a+Number(localStorage.getItem(qrKey(i)+'-'+d)||0),0);
  const responses=data.filter(r=>r.site===i&&r.time>=day).length;
  return {s,i,n,responses,paused:qrPaused(i),from:dates.at(-1),to:dates[0]};
 });
}
function qrPage(){
 const rows=qrActivity();
 return `<section class="panel"><div class="line"><h2>Feedback activity</h2><div class="actions">${[7,30].map(n=>`<button data-action="qr-days" data-id="${n}" class="${n===qrDays?'go':''}">${n} days</button>`).join('')}<button data-action="qr-csv">Activity CSV</button>
 ${unitId<2&&rows.some(r=>!r.paused)?'<button data-action="qr-batch">Print active posters</button>':''}</div></div>
 <p>Opens and pause settings apply only in this browser. Submissions include sample data. Printed demo codes open the public demo on the scanning device.</p></section>
 <div class="places">${rows.map(({s,i,n,responses})=>{
   const paused=qrPaused(i),src='qr'+(unitId===1?'b':'')+i+'.png';
  return `<section class="panel"><span class="pill c${paused?2:3}">${paused?'Paused':'Active'}</span>
  <h2>${s}</h2><p>${n} form opens · ${responses} submissions</p>
  ${unitId<2?`<article class="qr-sheet" id="poster-${i}">${hospitalBrand()}<strong>${s}</strong>
  <h3>How clean is this space?</h3><img src="${src}" alt="${s} feedback QR">
  <p>Scan to rate cleanliness</p><small>CleanPulse demo · ${encode(groupData.units[unitId])}</small></article>`:'<small>Local demo hospital · preview only</small>'}
  <div class="actions">${!paused?`<a class="btn go" href="#rate/${i}/${unitId}">Open form</a>
  ${unitId<2?`<button data-action="qr-print" data-id="${i}">Print poster</button><a class="btn" download href="${src}">Save QR</a>`:''}`:''}
  <button data-action="qr-toggle" data-id="${i}">${paused?'Resume':'Pause'} feedback</button></div></section>`
 }).join('')}</div>`;
}
function qrAction(action,i){
 if(!session||session.level===3||route()[0]!=='qr')return;
 if(action==='qr-days'){qrDays=i===30?30:7;render();return}
 if(action==='qr-csv'){
  const rows=[['Hospital','Location','From','Through','Status','Form opens','Submissions'],
   ...qrActivity().map(r=>[groupData.units[unitId],r.s,r.from,r.to,r.paused?'Paused':'Active',r.n,r.responses])];
  const csv=rows.map(row=>row.map(v=>{
   const text=String(v).replaceAll('"','""');
   return '"'+(/^\s*[=+@-]/.test(text)?"'":"")+text+'"';
  }).join(',')).join('\r\n');
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}));
  link.download='CleanPulse-QR-'+qrDays+'d.csv';
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);return
 }
 if(action==='qr-batch'&&unitId<2)return printSheets(qrActivity().filter(r=>!r.paused).map(r=>r.i));
 if(!sites[i])return;
 if(action==='qr-toggle'){
  localStorage.setItem(qrKey(i)+'-paused',qrPaused(i)?'no':'yes');
  render();return
 }
 if(action==='qr-print'&&!qrPaused(i)&&unitId<2)printSheets([i]);
}
async function printSheets(ids){
 if(!ids.length||document.getElementById('print-qr'))return;
 const batch=document.createElement('div');
 batch.id='print-qr';
 batch.style.setProperty('--accent',identity().color);
 for(const id of ids){
  const sheet=document.getElementById('poster-'+id).cloneNode(true);
  sheet.removeAttribute('id');
  batch.appendChild(sheet);
 }
 document.body.appendChild(batch);
 try{
  await Promise.all([...batch.querySelectorAll('img')].map(img=>img.decode()));
  window.print();
 }catch{toast('QR image unavailable')}
 finally{batch.remove()}
}
