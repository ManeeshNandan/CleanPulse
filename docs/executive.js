let executiveSlot=null;

function executiveView(rows,total){
 if(session?.level!==0)return '';
 const end=new Date();
 end.setHours(0,0,0,0);
 const start=new Date(end);
 start.setDate(start.getDate()-period);
 const hours=Array.from({length:12},(_,i)=>i*2);
 const clock=h=>String(h).padStart(2,'0')+':00';
 let best=null,selected=null;
 const hospitals=rows.map(row=>{
  const slots=hours.map(hour=>({hour,id:row.id+'-'+hour,name:row.name,volume:0,poor:0,locations:new Map()}));
  for(const r of row.id===unitId?data:loadData(row.id)){
   if(r.time<start||r.time>=end)continue;
   const slot=slots[Math.floor(new Date(r.time).getHours()/2)];
   const loc=slot.locations.get(r.site)||{name:sites[r.site],volume:0,poor:0};
   slot.volume++;loc.volume++;
   if(r.score===1){slot.poor++;loc.poor++}
   slot.locations.set(r.site,loc);
  }
  for(const slot of slots){
   if(!slot.volume)continue;
   if(!best||slot.poor>best.poor)best=slot;
   if(slot.id===executiveSlot)selected=slot;
  }
  return {row,slots};
 });
 const focus=selected||best;
 const gap=r=>r.total?((r.share>total.share?'+':'')+(r.share-total.share).toFixed(1)+' pp'):'—';
 const cell=s=>s.volume?`<td class="heat${Math.ceil(4*s.poor/(best.poor||1))}"><button style="background:transparent;color:inherit;padding:7px;border:0;outline:${s===focus?'2px solid #075e59':'none'}" data-action="exec-slot" data-id="${s.id}" aria-pressed="${s===focus}" aria-label="${encode(s.name)} ${clock(s.hour)}, ${s.poor} poor of ${s.volume}">${s.poor}</button></td>`:'<td>—</td>';
 return `<section id="executive" class="panel outlook"><h2>Executive command centre</h2>
 <p>Poor ratings by two-hour window · local time. Darker cells have more poor ratings. A dash means no feedback. Select a count to see locations.</p>
 <div class="weekscroll" tabindex="0"><table><thead><tr><th>Hospital</th><th>vs group</th>${hours.map(h=>`<th>${clock(h)}</th>`).join('')}</tr></thead>
 <tbody>${hospitals.map(({row,slots})=>`<tr><th>${encode(row.name)}</th><td>${gap(row)}</td>${slots.map(cell).join('')}</tr>`).join('')}</tbody></table></div>
 <small>Benchmark compares each hospital’s poor rating share with all group responses, in percentage points. Lower is better.</small>
 ${focus?`<h3>${encode(focus.name)} · ${clock(focus.hour)} – ${clock(focus.hour+2)}</h3>
 <p>${focus.poor} poor ratings from ${focus.volume} responses</p>
 ${[...focus.locations.values()].sort((a,b)=>b.poor-a.poor||b.volume-a.volume).map(l=>`<div class="line"><strong>${encode(l.name)}</strong><span>${l.poor} of ${l.volume} poor · ${Math.round(l.poor*100/l.volume)}%</span></div>`).join('')}`:'<p>No ratings in this period.</p>'}</section>`;
}
