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
 <label>Demo account<select name="account"><option>${['IT001','HD001','MG001','ST001'][selected]} · ${levels[selected]}</option>${groupData.users.filter(u=>u.level===selected&&u.unit===unitId).map(u=>`<option>${encode(u.name)}</option>`).join('')}</select></label>
 <button class="go">Sign in as ${levels[selected]}</button><small>Fictional accounts only. No password needed. Changes stay in this browser.</small><a href="#rate/0/${unitId}">Open visitor rating</a></form></section></div>`
}
function permitted(k){
 if(k==='group')return session.level===0;
 if(session.level===3)return ['staff','rounds','rate'].includes(k);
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
function insights(){
 const day=new Date();day.setHours(0,0,0,0);
 const tomorrow=(day.getDay()+1)%7,slots=Array.from({length:12},(_,i)=>({label:String(i*2).padStart(2,'0')+':00 – '+String(i*2+2).padStart(2,'0')+':00',total:0,n:0,same:0}));
 let before=0,after=0,pairs=0,ends=[],observed=new Set();
 for(const r of data){
 const dt=new Date(r.time),b=slots[Math.floor(dt.getHours()/2)];
 if(dt<day&&dt>=day-28*86400000){b.total++;if(dt.getDay()===tomorrow)observed.add(dt.toDateString());if(r.score===1){b.n++;if(dt.getDay()===tomorrow)b.same++}}
 for(const t of r.ends||[])if(t<=Date.now()-120*minute&&t>=day-28*86400000)ends.push({t,site:r.site})
 }
 for(const {t,site} of ends){
 const points=data.filter(r=>r.site===site&&Math.abs(r.time-t)<=120*minute).sort((a,b)=>a.time-b.time);
 const a=points.filter(r=>r.time<t).pop(),b=points.find(r=>r.time>t);
 if(!a||!b||ends.some(v=>v.site===site&&v.t!==t&&v.t>=a.time&&v.t<=b.time))continue;
 pairs++;before+=Number(a.score===1);after+=Number(b.score===1)
 }
 const max=Math.max(...slots.map(b=>b.n)),high=Math.max(...slots.map(b=>b.same));
 return `<div class="charts"><section class="panel"><h2>Tomorrow’s likely peak</h2><h1>${observed.size<4||slots.reduce((n,b)=>n+b.same,0)<5?'More history needed':slots.filter(b=>b.same===high).map(b=>b.label).join(', ')}</h1><p>${high/4} Poor ratings per peak slot on average across four matching weekdays.</p></section><section class="panel"><h2>After cleaning · Poor rating share</h2><h1>${pairs?((after-before)*100/pairs).toFixed(1)+' pp':'No pairs'}</h1><p>Before ${before}/${pairs} · After ${after}/${pairs}</p><small>Nearest ratings within two hours at the same location. Negative means fewer Poor ratings. This does not prove cause.</small></section></div>
 <section class="panel"><h2>Poor ratings by time</h2><p>28 complete days · fictional history · browser local time</p>${slots.map(b=>`<div class="slot"><span>${b.label}</span><div class="track"><div style="width:${100*b.n/(max||1)}%"></div></div><b>${b.n} / ${b.total}</b></div>`).join('')}</section>`
}
function changeUnit(i){unitId=i;if(session)session.unit=i;persist();data=loadData();choice=0;render()}
function submitGroup(e){
 e.preventDefault();let f=new FormData(e.target);
 if(e.target.id==='signin'){session={unit:unitId,level:selected,name:f.get('account')};persist();location.hash=location.hash==='#rounds'?'rounds':selected===0?'group':selected===3?'staff':'home';render();return}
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
