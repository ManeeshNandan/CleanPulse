function preventiveRows(today, ratings, visits) {
  const since = new Date(today);
  since.setDate(since.getDate()-28);
  const rows=[];
  for(let offset=1;offset<=7;offset++){
    const day=new Date(today);
    day.setDate(day.getDate()+offset);
    sites.forEach((name,site)=>{
      const dates=new Set(), slots=Array.from({length:12},()=>new Set());
      for(const r of ratings){
        if(r.site!==site || r.time<since || r.time>=today) continue;
        const d=new Date(r.time);
        if(d.getDay()!==day.getDay())continue;
        dates.add(roundDate(d));
        if(r.score===1)slots[Math.floor(d.getHours()/2)].add(roundDate(d));
      }
      const hits=Math.max(...slots.map(s=>s.size));
      if(dates.size<3 || hits<2)return;
      const hour=2*slots.findIndex(s=>s.size===hits);
      const start=new Date(day);
      start.setHours(hour,hour?-30:0);
      const covered=visits.some(v=>v.site===site&&!v.cancelled&&v.start<+start+30*minute&&v.due>start);
      rows.push({name,site,hour:String(hour).padStart(2,'0'),start,covered,hits,
        samples:dates.size,score:Math.round(100*hits/dates.size)});
    });
  }
  return rows.sort((a,b)=>a.covered-b.covered||b.score-a.score||a.start-b.start);
}

function preventionPage(){
  const today=new Date();
  today.setHours(0,0,0,0);
  const rows=preventiveRows(today,data,readRounds());
  return `<section class="panel"><h2>Next 7 days · ${rows.filter(r=>!r.covered).length} suggested rounds</h2>
    <p>Recurrence shows how often a two-hour window had poor feedback on matching weekdays over the last 28 full days.</p>
    <details><summary>How times are selected</summary><p>At least three matching dates must have feedback and two must have poor ratings in the same window. Each date counts once. The most frequent window wins, with earlier times first on ties. Check the suggested start before saving.</p></details></section>
    <div class="places">${rows.map(r=>`<section class="panel">
      <span class="pill c${r.covered?3:r.score>=75?1:2}">${r.score}% recurrence</span>
      <h2>${r.name}</h2><strong>${r.start.toLocaleString([], {weekday:'short',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})}</strong>
      <p>${r.hits} of ${r.samples} matching days had poor feedback in the two hours starting at ${r.hour}:00.</p>
      ${r.covered?'<a class="btn" href="#rounds">Existing round overlaps · Review</a>':`<a class="btn go" href="#rounds/${roundDate(r.start)}/${r.hour}/${r.site}/early">Draft round</a>`}
    </section>`).join('')||'<p>No recurring time windows meet the thresholds yet.</p>'}</div>`;
}
