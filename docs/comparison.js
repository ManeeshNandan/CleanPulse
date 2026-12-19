let period=7;
function collectReport(group){
 const now=new Date();
 const midnight=offset=>new Date(now.getFullYear(),now.getMonth(),now.getDate()-offset);
 const end=midnight(0),start=midnight(period),prior=midnight(2*period);
 const all=[];
 const rows=(group?groupData.units:sites).map((name,id)=>{
   const list=group?(id===unitId?data:loadData(id)):data.filter(r=>r.site===id);
   all.push(...list);
   return summarize(name,id,list);
 }).sort((a,b)=>b.late-a.late||b.open-a.open);
 function summarize(name,id,list){
   const current=list.filter(r=>r.time>=start&&r.time<end);
   const previous=list.filter(r=>r.time>=prior&&r.time<start);
   const poor=count(current,r=>r.score===1),average=count(current,r=>r.score===2),good=current.length-poor-average;
   const oldpoor=count(previous,r=>r.score===1);
   const share=current.length?100*poor/current.length:null;
   const delta=share!==null&&previous.length?share-100*oldpoor/previous.length:null;
   return {name,id,total:current.length,poor,average,good,share,delta,old:previous.length,oldpoor,open:count(list,open),late:count(list,late)};
 }
 const fmt=d=>d.toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'});
 return {rows,total:summarize('Total',-1,all),from:fmt(start),to:fmt(midnight(1)),now:now.toISOString()}
}
function comparison(group){
 const {rows,total,from,to}=collectReport(group);
 const pct=r=>r.share===null?'—':r.share.toFixed(1)+'%';
 return `<div class="line"><div class="tabs">${[7,14,28].map(n=>`<button data-action="period" data-id="${n}" class="${period===n?'on':''}">${n} days</button>`).join('')}</div><button class="go" data-action="csv">Download CSV</button></div>
 <p class="range">${from} – ${to} · vs previous ${period} days</p>
 ${metrics([['Ratings',total.total,'Complete days','☆'],['Poor share',pct(total),total.poor+' Poor ratings','%'],['Open now',total.open,'All dates','◷'],['Overdue now',total.late,'Past target','!']])}
 ${group?executiveView(rows,total):''}
 <section class="panel"><h2>${group?'Hospitals':'Locations'} by overdue workload</h2><p>Change in Poor share is shown in percentage points. A decline indicates improvement.</p>
 ${rows.map(r=>`<article class="comparison"><div><b>${encode(r.name)}</b><small>${r.open} open · ${r.late} overdue</small></div>
 <div>${r.total?`<div class="distribution">${[3,2,1].map(s=>`<i style="background:${colors[s]};width:${100*[0,r.poor,r.average,r.good][s]/r.total}%"></i>`).join('')}</div><small>${r.good} Good · ${r.average} Average · ${r.poor} Poor</small>`:'No ratings'}</div>
 <div>${r.total?pct(r)+' Poor':''}<small class="${r.delta===null?'':r.delta<0?'better':r.delta>0?'worse':''}">${r.delta===null?'No comparison':(r.delta>0?'+':'')+r.delta.toFixed(1)+' pp'}</small></div>
 <button data-action="${group?'unitview':'siteview'}" data-id="${r.id}">${group?'Compare locations':'View queue'}</button></article>`).join('')}</section>`
}
function downloadReport(group){
 const report=collectReport(group);
 const values=[[group?'Hospital':'Location','Start','End','Ratings','Poor','Average','Good','Poor %','Prior ratings','Prior poor','Change (pp)','Open now','Overdue now','Snapshot']];
 for(const r of report.rows){
   const safe=/^\s*[=+@-]/.test(r.name)?"'"+r.name:r.name;
   values.push([safe,report.from,report.to,r.total,r.poor,r.average,r.good,r.share?.toFixed(1),r.old,r.oldpoor,r.delta?.toFixed(1),r.open,r.late,report.now]);
 }
 const csv=values.map(row=>row.map(v=>'"'+String(v??'').replaceAll('"','""')+'"').join(',')).join('\r\n');
 const link=document.createElement('a');
 link.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}));
 link.download='CleanPulse-'+(group?'hospitals':'locations')+'-'+period+'d.csv';link.click();
 setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}
