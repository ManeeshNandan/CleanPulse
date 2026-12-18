function peakCoverage(week,points,start,today,range,slots){
 const visits=readRounds().filter(v=>!v.cancelled&&!v.done);
 const groups=[[],[],[]];
 for(const {day,ready,counts,high} of week){
  if(!ready)continue;
  counts.forEach((count,i)=>{
   if(count!==high)return;
   const demand=new Map();
   for(const p of points){
    const d=new Date(p.time);
    if(p.score===1&&d>=start&&d<today&&d.getDay()===day.getDay()&&Math.floor(d.getHours()/2)===i)
     demand.set(p.site,(demand.get(p.site)||0)+1)
   }
   for(const [site,n] of [...demand].sort((a,b)=>b[1]-a[1]||a[0]-b[0])){
    const matches=visits.filter(v=>{
     const d=new Date(v.start);
     return v.site===site&&roundDate(d)===roundDate(day)&&Math.floor(d.getHours()/2)===i
    }).sort((a,b)=>a.start-b.start);
    const level=matches.some(v=>v.owner)?2:Number(matches.length>0);
    const label=day.toLocaleDateString('en-GB',{weekday:'short',day:'numeric',month:'short'});
    const info=`<strong>${sites[site]}</strong> · ${label} · ${range(slots[i])}`;
    const times=matches.map(v=>new Date(v.start).toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'})+' · '+encode(v.owner||'Shared queue')).join('<br>');
    groups[level].push(`<div class="covitem"><div>${info}<br><small>${n} historical Poor rating${n===1?'':'s'}</small></div>${level?`<div>${times}</div>`:`<a class="btn go" href="#rounds/${roundDate(day)}/${slots[i].hour}/${site}">Plan visit</a>`}</div>`);
   }
  })
 }
 const [gaps,shared,assigned]=groups,booked=shared.concat(assigned);
 return `<section id="coverage" class="panel outlook"><h2>Peak coverage</h2>
 <p>Locations with Poor ratings during the matching weekday and time over the last four weeks. Each location counts once per peak. A visit must start within the two-hour slot.</p>
 ${!gaps.length&&!booked.length?'<p>No forecast peaks with matching locations yet.</p>':`
 <div class="covsummary"><b>${gaps.length} unscheduled</b><b>${shared.length} shared only</b><b>${assigned.length} assigned</b></div>
 ${gaps.join('')||'<p>Every listed location has a visit scheduled during its peak.</p>'}
 ${booked.length?`<details><summary>Scheduled visits by location</summary>${booked.join('')}</details>`:''}`}</section>`
}
