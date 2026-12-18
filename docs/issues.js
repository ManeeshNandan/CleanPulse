const reasonNames=['Dirty floor','Bad smell','Full bin','Missing supplies','Wet floor','Dirty surfaces','Other'];
let chosenReasons=new Set(), reasonFilter='', issueSite='';
function reasonPicker(){
 if(!choice||options()[choice-1][2]===3)return '';
 return `<fieldset class="reasons"><legend>What needs attention? (optional)</legend>${reasonNames.map((label,i)=>`<label><input type="checkbox" value="${i}" name="issue" ${chosenReasons.has(i)?'checked':''}><span>${label}</span></label>`).join('')}</fieldset>`
}
function reasonTags(row){
 return (row.issues||[]).map(i=>`<span class="tag">${encode(reasonNames[i])}</span>`).join('')
}
function reasonSelect(){
 return `<select id="reasonFilter" aria-label="Filter by reason"><option value="">All reasons</option>${reasonNames.map((label,i)=>`<option value="${i}" ${String(i)===reasonFilter?'selected':''}>${label}</option>`).join('')}</select>`
}
function issueReport(){
 const time=Date.now(),duration=period*86400000;
 const complaints=data.filter(r=>r.score!==3&&(issueSite===''||r.site===Number(issueSite))&&r.time<time+1&&r.time>=time-duration*2);
 const current=complaints.filter(r=>r.time>=time-duration),old=complaints.filter(r=>r.time<time-duration);
 const tagged=current.filter(r=>r.issues?.length).length;
 const pairs=[];
 const breakdown=reasonNames.map((label,id)=>{
   const taggedWith=r=>r.issues?.includes(id);
   const now=current.filter(taggedWith),previous=old.filter(taggedWith).length;
   sites.forEach((name,site)=>{
     const list=now.filter(r=>r.site===site);
     if(list.length>=2)pairs.push({name,site,label,id,total:list.length,active:list.filter(open).length})
   });
   return {label,id,n:now.length,previous,delta:now.length-previous,pct:current.length?Math.round(100*now.length/current.length):0}
 }).filter(b=>b.n||b.previous).sort((a,b)=>b.n-a.n);
 pairs.sort((a,b)=>b.total-a.total);
 const link=(site,id)=>`<a class="btn" href="#home/${site===''?'all':site}/${id}">Open queue</a>`;
 return `<div class="line"><div class="tabs">${[7,14,28].map(n=>`<button data-action="period" data-id="${n}" class="${period===n?'on':''}">${n} days</button>`).join('')}</div><select id="issueSite" aria-label="Location"><option value="">All locations</option>${sites.map((s,i)=>`<option value="${i}" ${issueSite===String(i)?'selected':''}>${s}</option>`).join('')}</select></div>
 <p class="range">Poor and Average ratings · rolling ${period} days through now</p>
 ${metrics([['Complaints',current.length,'Unique submissions','☷'],['With reasons',tagged,'One or more reasons','✓'],['No reason',current.length-tagged,'Optional field','–'],['Recurring issues',pairs.length,'Repeated at one location','↺']])}
 <section class="panel"><h2>Most reported reasons</h2><p>Share of complaints mentioning each reason. Visitors can choose several. Change compares counts with the previous ${period} days.</p>
 ${breakdown.map(b=>`<article class="comparison"><b>${b.label}</b><div><div class="track reasonbar"><div style="width:${b.pct}%"></div></div><small>${b.n} of ${current.length} · ${b.pct}%</small></div><div>${b.delta>0?'+':''}${b.delta} reports<small>Previously ${b.previous}</small></div>${link(issueSite,b.id)}</article>`).join('')||'<p>No reasons recorded in either period.</p>'}</section>
 <section class="panel"><h2>Recurring issues by location</h2><p>Reasons mentioned at least twice in the same area. Queue links show open requests from all dates.</p>
 ${pairs.map(r=>`<article class="comparison"><b>${r.name}</b><span>${r.label}</span><div>${r.total} reports<small>${r.active} still open from this period</small></div>${link(r.site,r.id)}</article>`).join('')||'<p>No repeated reasons in this period.</p>'}</section>`
}
