function staffCards(){
 const days=route()[1]==='30'?30:7,now=Date.now(),visits=readRounds(),team=shiftLoad(now);
 const within=t=>t>=now-days*1440*minute&&t<=now;
 const free=team.filter(x=>x.free);
 const loads=new Map(team.map(x=>[x.person,x.rounds+x.requests]));
 const suggestions=[];
 for(const r of data.filter(r=>r.queue==='staff'&&r.state==='new').sort((a,b)=>a.start-b.start)){
  if(!free.length)break;
  if(loads.get(r.owner)<=1)continue;
  free.sort((a,b)=>Number(b.places.includes(r.site))-Number(a.places.includes(r.site))||a.finished-b.finished);
  const person=free.shift().person;
  if(loads.has(r.owner))loads.set(r.owner,loads.get(r.owner)-1);
  suggestions.push(`<article><b>CP-${r.id} · ${sites[r.site]}</b> → ${encode(person)}${transferControl(r)}</article>`);
 }
 const cards=incomingStaff().map(person=>{
  const shift=team.find(x=>x.person===person);
  const assigned=data.filter(r=>r.queue==='staff'&&r.owner===person);
  const jobs=assigned.filter(r=>['inspect','verified'].includes(r.state)&&within(r.ends?.at(-1)));
  const rounds=visits.filter(v=>!v.cancelled&&v.by===person&&within(v.done));
  const total=jobs.length+rounds.length;
  const met=jobs.filter(r=>r.ends.at(-1)<=r.start+30*minute).length+rounds.filter(v=>v.done<=v.due).length;
  const waits=jobs.filter(r=>r.began>=r.start&&r.began<=r.ends.at(-1)).map(r=>(r.began-r.start)/minute).sort((a,b)=>a-b);
  const n=waits.length;
  const median=n?((waits[Math.floor(n/2)]+waits[Math.floor((n-1)/2)])/2).toFixed(1):null;
  return `<section class="panel"><span class="pill c${shift?.free?3:2}">${!shift?'Off shift':shift.free?'Available':'Busy'}</span>
    <h2>${encode(person)}</h2><p>${assigned.filter(open).length} open requests · ${shift?.rounds??0} blocking rounds</p>
    <strong>${jobs.length} requests completed · ${rounds.length} rounds completed</strong>
    ${total?`<p><progress value="${met}" max="${total}"></progress> ${Math.round(100*met/total)}% on time (${met}/${total})</p>`:'<p>No completions in this period.</p>'}
    ${n?`<small>Median wait · ${median} min across ${n} requests</small>`:''}</section>`;
 });
 return `<section class="panel"><h2>Balance work now</h2><p>Unstarted requests in deadline order. Review staff availability before transferring.</p>
 ${suggestions.join('')||'No eligible transfers right now.'}</section>
 <section class="panel"><div class="line"><h2>Last ${days} days</h2><div class="actions">${[7,30].map(d=>`<a class="btn ${days===d?'go':''}" href="#scorecards/${d}">${d} days</a>`).join('')}</div></div>
 <p>Each resolved request counts once. Wait measures time from opening to starting work.</p></section><div class="places">${cards.join('')}</div>`;
}
