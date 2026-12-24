const levels=['IT Manager','Head','Manager','Staff'],permissions=[[1,2,3],[2],[3],[]];
const faces=['😡','😠','😞','🙁','😕','😐','🙂','😊','😄','😍','🤩'];
const baseOptions=[['😞','Poor',1],['😐','Average',2],['😊','Good',3],['😄','Very good',3],['🤩','Excellent',3]];
const encode=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
let groupData={units:['Central Hospital','Lakeside Hospital'],users:[],scales:{}},session=null,unitId=0,selected=2;
try{groupData=JSON.parse(localStorage.getItem('cp15group'))||groupData;session=JSON.parse(sessionStorage.getItem('cp15session'));unitId=session?.unit||0}catch{}
function persist(){try{localStorage.setItem('cp15group',JSON.stringify(groupData));sessionStorage.setItem('cp15session',JSON.stringify(session))}catch{}}
const options=()=>groupData.scales[unitId]||baseOptions.slice(0,3);
const hospitals=()=>groupData.units.map((u,i)=>`<option value="${i}" ${unitId===i?'selected':''}>${encode(u)}</option>`).join('');
function login(){
 const choices=levels.map((r,i)=>`<button type="button" data-action="pick" data-id="${i}" class="${i===selected?'chosen':''}">${r}</button>`).join('');
 return `<div class="entry"><section class="art">${brand}<div><h1>Housekeeping<br>across your<br><em>hospital group.</em></h1><p>From the first rating to the final inspection.</p></div><div class="samplecard"><div class="line"><b>Cleanliness check</b><span class="pill c3">Visitor view</span></div><div class="samplefaces">${options().map(([face,label])=>`<div><span>${face}</span>${encode(label)}</div>`).join('')}</div><a href="#rate/0/${unitId}">Try visitor feedback</a></div></section>
 <section class="access"><form id="signin"><small>CleanPulse · Interactive demo</small><h1>Welcome back</h1><p>Choose a demo role to explore its workspace.</p><div class="picks">${choices}</div>
 <label>Hospital<select id="hospital">${hospitals()}</select></label>
 <label>Demo account<select name="account"><option>${['IT001','HD001','MG001','ST001'][selected]} · ${levels[selected]}</option>${selected===3?'<option>ST002 · Staff</option>':''}${groupData.users.filter(u=>u.level===selected&&u.unit===unitId).map(u=>`<option>${encode(u.name)}</option>`).join('')}</select></label>
 <button class="go">Sign in as ${levels[selected]}</button><small>Fictional accounts only. No password needed. Changes stay in this browser.</small><a href="#rate/0/${unitId}">Open visitor rating</a></form></section></div>`
}
function permitted(k){
 if(k==='branding'||k==='group'||k==='digests')return session.level===0;
 if(session.level===3)return ['staff','rounds','handover','rate','inventory','audits'].includes(k);
 if(k==='scale')return session.level<2;
 return true
}
function teamPage(){
 let roles=permissions[session.level];
 return `<section class="panel"><h2>${encode(groupData.units[unitId])}</h2>${session.level===0?`<form class="adminform" id="newunit"><input name="name" placeholder="New hospital name" required maxlength="50"><button class="go">Add hospital</button></form>`:''}
 <form class="adminform" id="newuser"><input name="name" placeholder="Fictional employee ID" maxlength="24" required><select name="level">${roles.map(i=>`<option value="${i}">${levels[i]}</option>`).join('')}</select><button class="go">Create demo account</button></form><small>Sign out and choose the matching role to use a new account.</small></section>
 <section class="panel"><h2>Accounts you manage</h2>${groupData.users.filter(u=>roles.includes(u.level)&&u.unit===unitId).map(u=>`<div class="line site">${encode(u.name)}<b>${levels[u.level]}</b></div>`).join('')||'<p>No additional accounts yet.</p>'}</section>`
}
function scalePage(){
 return `<form class="panel" id="scale"><h2>${encode(groupData.units[unitId])} · Visitor ratings</h2><p>Enable 3–5 distinct smileys and labels. Keep all three routes covered.</p>${baseOptions.map((def,i)=>{
 let [face,label,score]=options()[i]||def;
 return `<div class="adminform"><label><input type="checkbox" name="show${i}" ${i<options().length?'checked':''}> Show</label><select aria-label="Smiley ${i+1}" name="face${i}">${faces.map(f=>`<option ${f===face?'selected':''}>${f}</option>`).join('')}</select><input aria-label="Label ${i+1}" name="label${i}" value="${encode(label)}" maxlength="24"><select aria-label="Route ${i+1}" name="route${i}">${['Cleaning','Manager review','Positive rating'].map((v,j)=>`<option value="${j+1}" ${j+1===score?'selected':''}>${v}</option>`).join('')}</select></div>`
 }).join('')}<button class="go">Save scale</button> <a class="btn" href="#rate/0/${unitId}">Preview rating</a></form>`
}
let insightSite='';
function insights(){
 const now=Date.now(),today=new Date(now);today.setHours(0,0,0,0);
 const dateAt=n=>{const d=new Date(today);d.setDate(d.getDate()+n);return d};
 const start=dateAt(-28).getTime(),windowMs=120*minute;
 const include=s=>insightSite===''||s===Number(insightSite);
 const points=data.filter(r=>include(r.site)&&r.time>=start-windowMs&&r.time<=now).sort((a,b)=>a.time-b.time);
 const slots=Array.from({length:12},(_,i)=>({hour:String(i*2).padStart(2,'0'),total:0,n:0}));
 const history=Array.from({length:7},()=>({dates:new Set(),counts:Array(12).fill(0)}));
 const ends=[];
 for(const r of data)if(include(r.site))for(const t of r.ends||[])ends.push({t,site:r.site,kind:0});
 for(const r of readRounds())if(include(r.site)&&r.done&&!r.cancelled)ends.push({t:r.done,site:r.site,kind:1});
 for(const r of points){
  if(r.time<start||r.time>=today)continue;
  const d=new Date(r.time),index=Math.floor(d.getHours()/2),h=history[d.getDay()];
  h.dates.add(roundDate(d));slots[index].total++;
  if(r.score===1){slots[index].n++;h.counts[index]++}
 }
 const impact=['Complaint resolutions','Scheduled rounds'].map(name=>({name,n:0,pairs:0,before:0,after:0}));
 for(const end of ends){
  const {t,site,kind}=end;if(t<start||t>now-windowMs)continue;
  const row=impact[kind];row.n++;
  const nearby=points.filter(p=>p.site===site&&Math.abs(p.time-t)<=windowMs);
  const a=nearby.filter(p=>p.time<t).pop(),b=nearby.find(p=>p.time>t);
  if(!a||!b||ends.some(v=>v!==end&&v.site===site&&v.t>=a.time&&v.t<=b.time))continue;
  row.pairs++;row.before+=Number(a.score===1);row.after+=Number(b.score===1)
 }
 const week=Array.from({length:7},(_,i)=>{
  const day=dateAt(i+1),{dates,counts}=history[day.getDay()],poor=counts.reduce((a,b)=>a+b),high=Math.max(...counts);
  return {day,dates,counts,poor,high,ready:dates.size===4&&poor>=5}
 });
 const next=week[0],max=Math.max(...slots.map(s=>s.n));
 const range=s=>s.hour+':00 – '+String(+s.hour+2).padStart(2,'0')+':00';
 const pairs=impact[0].pairs+impact[1].pairs,before=impact[0].before+impact[1].before,after=impact[0].after+impact[1].after;
 return `<div class="actions"><label>Location <select id="insightSite"><option value="">All locations</option>${sites.map((s,i)=>`<option value="${i}" ${insightSite===String(i)?'selected':''}>${s}</option>`).join('')}</select></label></div>
 <section class="panel outlook"><h2>Seven-day outlook</h2><p>Expected Poor ratings per two-hour slot · browser local time. Select a highlighted peak to draft a cleaning round.</p>
 <div class="weekscroll" tabindex="0"><table><thead><tr><th>Day</th>${slots.map(s=>`<th>${s.hour}:00</th>`).join('')}<th>Days sampled</th></tr></thead><tbody>
 ${week.map(({day,counts,dates,poor,high,ready})=>`<tr><th>${day.toLocaleDateString('en-GB',{weekday:'short',month:'short',day:'numeric'})}</th>${ready?counts.map((n,i)=>`<td class="heat${Math.round(n*4/high)}">${n===high?`<a href="#rounds/${roundDate(day)}/${slots[i].hour}/${insightSite}" aria-label="Draft round ${roundDate(day)} ${slots[i].hour}:00, ${n/4} expected Poor ratings">${n/4}</a>`:n/4}</td>`).join(''):`<td colspan="12">More history needed · ${poor} Poor ratings</td>`}<td>${dates.size}/4</td></tr>`).join('')}</tbody></table></div>
 <small>Each row uses the last four matching weekdays. Darker cells show busier times within that day. Estimates require feedback on all four days and at least five Poor ratings combined.</small></section>
 ${peakCoverage(week,points,start,today,range,slots)}
 <div class="charts"><section class="panel"><h2>Tomorrow’s likely peak</h2><h1>${next.ready?slots.filter((s,i)=>next.counts[i]===next.high).map(range).join(', '):'More history needed'}</h1>${next.ready?`<p>${next.high/4} Poor ratings per peak slot on average.</p>`:''}</section>
 <section class="panel"><h2>After cleaning · Poor rating share</h2><h1>${pairs?((after-before)*100/pairs).toFixed(1)+' pp':'No pairs'}</h1><p>Before ${before}/${pairs} · After ${after}/${pairs}</p><small>Negative means fewer Poor ratings. This does not prove cause.</small></section></div>
 <section class="panel outlook"><h2>After cleaning by visit type</h2><div class="weekscroll"><table><thead><tr><th>Visit type</th><th>Matched / eligible</th><th>Poor before</th><th>Poor after</th><th>Change</th></tr></thead><tbody>${impact.map(r=>`<tr><th>${r.name}</th><td>${r.pairs} / ${r.n}</td>${r.pairs?`<td>${r.before}/${r.pairs}</td><td>${r.after}/${r.pairs}</td><td>${((r.after-r.before)*100/r.pairs).toFixed(1)} pp</td>`:'<td colspan="3">No matched ratings</td>'}</tr>`).join('')}</tbody></table></div><small>Nearest ratings within two hours on each side at the same location. Pairs crossing another completion are excluded.</small></section>
 <section class="panel"><h2>Poor ratings by time</h2><p>28 complete days · fictional history</p>${slots.map(b=>`<div class="slot"><span>${range(b)}</span><div class="track"><div style="width:${100*b.n/(max||1)}%"></div></div><b>${b.n} / ${b.total}</b></div>`).join('')}</section>`
}
function changeUnit(i){unitId=i;if(session)session.unit=i;persist();data=loadData();choice=0;render()}
function submitGroup(e){
 e.preventDefault();let f=new FormData(e.target);
 if(e.target.id==='signin'){session={unit:unitId,level:selected,name:f.get('account')};persist();location.hash=location.hash==='#devices'&&selected<3?'devices':location.hash==='#display'&&selected<3?'display':location.hash==='#audits'?'audits':location.hash==='#escalations'&&selected<3?'escalations':location.hash==='#handover'?'handover':location.hash==='#digests'&&selected===0?'digests':location.hash==='#outcomes'&&selected<3?'outcomes':location.hash==='#insights'&&selected<3?'insights':location.hash==='#rounds'?'rounds':selected===0?'group':selected===3?'staff':'home';render();return}
 if(e.target.id==='newunit'){
 let name=f.get('name').trim();if(!name||groupData.units.includes(name))return toast('Choose a unique hospital name');
 groupData.units.push(name);changeUnit(groupData.units.length-1);return
 }
 if(e.target.id==='newuser'){
 const name=f.get('name').trim(),level=+f.get('level');
 if(!name||groupData.users.some(u=>u.name===name)||!permissions[session.level].includes(level))return toast('Choose a unique employee ID and permitted role');
 groupData.users.push({name,unit:unitId,level})
 }
 if(e.target.id==='scale'){
 let opts=[];for(let i=0;i<5;i++)if(f.has('show'+i))opts.push([f.get('face'+i),f.get('label'+i).trim(),+f.get('route'+i)]);
 if(opts.some(o=>!o[1])||[0,1].some(i=>new Set(opts.map(o=>o[i].toLowerCase())).size!==opts.length)||new Set(opts.map(o=>o[2])).size!==3)return toast('Use unique faces and labels and include every route.');
 groupData.scales[unitId]=opts
 }
 persist();render();toast('Saved in this demo')
}
