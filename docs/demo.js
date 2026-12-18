const sites=['OPD washroom','Reception lobby','Cafeteria','Ward 3 corridor','Family lounge'],labels=['','Poor','Average','Good'],colors=['','#ed806e','#f1bf5c','#18a78a'],symbols=['','😞','😐','😊'];
const pages={home:['▦','Overview'],staff:['✓','Staff queue'],quality:['◎','Inspections'],report:['▥','Performance'],qr:['▣','QR codes'],rate:['☆','Rate a space']};
const key='cleanpulse.demo.14',app=document.querySelector('#app'),brand='<div class="brand"><i>✳</i> CleanPulse</div>',minute=60000;
let data,choice=0,filter='open',timer;
function seed(){
 const list=[];
 for(let d=6;d>=0;d--)for(let i=0;i<[16,23,15,21,12,18,14][d];i++){
 const score=i%11===0?1:i%5===0?2:3,site=(i+d*3)%5,when=new Date();
 when.setDate(when.getDate()-d);when.setHours(0,0,0,0);
 const time=when.getTime()+Math.floor((Date.now()-new Date().setHours(0,0,0,0))*i/24);
 const state=score===3?'recorded':d===0?(i===10?'review':i===11?'working':'new'):d===1&&i===0?'inspect':'verified';
 list.unshift({site,score,time,state,queue:score===2?'manager':'staff',id:list.length+101,visits:['verified','inspect'].includes(state)?[9+(i*7+d*4)%33]:[],start:time})
 }
 return list
}
try{data=JSON.parse(localStorage.getItem(key))||seed()}catch{data=seed()}
function save(){try{localStorage.setItem(key,JSON.stringify(data))}catch{}}
function toast(s){clearTimeout(timer);document.querySelector('#toast').textContent=s;timer=setTimeout(()=>document.querySelector('#toast').textContent='',3500)}
function route(){return location.hash.slice(1).split('/')}
const count=(list,f)=>list.filter(f).length;
function metrics(items){return '<div class="stats">'+items.map(([name,value,note,icon])=>`<div class="stat"><div class="line"><label>${name}</label><i>${icon}</i></div><strong>${value}</strong><small>${note}</small></div>`).join('')+'</div>'}
function charts(){
 const days=Array.from({length:7},(_,i)=>{let dt=new Date();dt.setDate(dt.getDate()-6+i);return {day:dt.toLocaleDateString('en',{weekday:'short'}),list:data.filter(r=>new Date(r.time).toDateString()===dt.toDateString())}});
 const max=Math.max(...days.map(d=>d.list.length),1),list=days.flatMap(d=>d.list),n=s=>count(list,r=>r.score===s),pct=s=>Math.round(n(s)*100/(list.length||1));
 return `<div class="charts"><section class="panel"><h2>Feedback by day</h2><small>Last seven days · ${list.length} ratings</small><div class="bars">${days.map(d=>`<div class="day"><div class="bar" style="height:${d.list.length/max*83}%">${[3,2,1].map(s=>`<div style="background:${colors[s]};height:${count(d.list,r=>r.score===s)*100/(d.list.length||1)}%" title="${labels[s]} · ${count(d.list,r=>r.score===s)}"></div>`).join('')}</div><span>${d.day}</span></div>`).join('')}</div></section>
 <section class="panel"><h2>Cleanliness ratings</h2><small>Last seven days</small><div class="mix"><div class="ring" style="background:conic-gradient(#18a78a ${pct(3)}%,#f1bf5c 0 ${100-pct(1)}%,#ed806e 0)"><div><strong>${pct(3)}%</strong><small>Good</small></div></div><div class="legend">${[3,2,1].map(s=>`<div class="line"><span><i class="dot" style="background:${colors[s]}"></i>${labels[s]}</span><b>${n(s)}</b></div>`).join('')}</div></div></section></div>`
}
const open=r=>['new','working','review'].includes(r.state),late=r=>open(r)&&Date.now()-r.start>30*minute;
function queue(page){
 const base=data.filter(r=>r.score!==3&&(page!=='staff'||r.queue==='staff'));
 const tabs=page==='quality'?{inspect:'Awaiting inspection',verified:'Verified'}:{open:'Open',...(page==='home'?{manager:'Manager review'}:{}),late:'Overdue',all:'All'};
 if(!tabs[filter])filter=Object.keys(tabs)[0];
 const list=base.filter(r=>filter==='all'||(filter==='open'?open(r):filter==='manager'?open(r)&&r.queue==='manager':filter==='late'?late(r):filter===r.state));
 return `<section class="panel"><div class="line"><h2>${page==='quality'?'Cleaning visits':'Service requests'}</h2><small>${list.length} results</small></div><div class="tabs">${Object.entries(tabs).map(([k,v])=>`<button data-filter="${k}" class="${filter===k?'on':''}">${v}</button>`).join('')}</div>${list.map(r=>{
 const button=(action,title)=>`<button class="go" data-action="${action}" data-id="${r.id}">${title}</button>`;
 const actions=r.state==='inspect'?(page==='quality'?button('verify','Verify')+button('return','Repeat'):'<a href="#quality" class="btn">Inspect</a>'):r.state==='verified'?'Verified':r.queue==='manager'?button('delegate','Send to staff'):r.state==='working'?button('resolve','Complete'):button('start','Start cleaning');
 return `<div class="row"><div><b>${sites[r.site]}</b><small>CP-${r.id} · ${new Date(r.time).toLocaleString('en',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})}</small>${r.reason?`<small>${r.reason}</small>`:''}</div><div><span class="pill c${r.score}">${labels[r.score]}</span></div><div>${({new:r.queue==='manager'?'Manager review':'New',working:'In progress',inspect:'Awaiting check',verified:'Closed',review:'Manager review'})[r.state]}<small>${late(r)?'Overdue':open(r)?'Due '+new Date(r.start+30*minute).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}):r.visits.length+' visit(s)'}</small></div><div class="actions">${actions}</div></div>`
 }).join('')||'<p>No requests in this view.</p>'}</section>`
}
function report(){
 const visits=data.flatMap(r=>r.visits),met=visits.filter(v=>v<=30).length;
 return metrics([['Completed',visits.length,'All visits','✓'],['On time',met,'Within 30 minutes','◷'],['Late',visits.length-met,'Over target','!'],['Repeat visits',data.reduce((a,r)=>a+Math.max(0,r.visits.length-1),0),'Completed again','↺']])+`<section class="panel"><h2>On-time completion by location</h2>${sites.map((s,i)=>{let v=data.filter(r=>r.site===i).flatMap(r=>r.visits),n=v.filter(x=>x<=30).length,p=Math.round(n*100/(v.length||1));return `<div class="site"><div class="line"><b>${s}</b><b>${v.length?p+'%':'—'}</b></div><div class="track"><div style="width:${p}%"></div></div><small>${n} of ${v.length} within target</small></div>`}).join('')}</section>`
}
function rate(index){
 return `<div class="form">${brand}<section class="panel"><small>Visitor demo · sample locations</small><select aria-label="Location" id="site">${sites.map((s,i)=>`<option value="${i}" ${i===index?'selected':''}>${s}</option>`).join('')}</select><h1>How clean is this space?</h1><div class="faces">${[1,2,3].map(i=>`<button class="c${i} ${choice===i?'chosen':''}" data-score="${i}" aria-pressed="${choice===i}"><span>${symbols[i]}</span>${labels[i]}</button>`).join('')}</div><button class="go" data-action="submit" ${choice?'':'disabled'}>Submit feedback</button><small>Demo only. Ratings stay in this browser and do not contact housekeeping.</small></section><br><a href="#home">Manager dashboard</a></div>`
}
function render(){
 let [page,id]=route();if(!Object.hasOwn(pages,page))page='home';
 if(page==='rate'){app.innerHTML=rate(sites[+id]?+id:0);return}
 const rows=data.filter(r=>page!=='staff'||r.queue==='staff'),pending=count(rows,r=>r.state==='inspect');
 const stats=metrics([['Open requests',count(rows,open),'Awaiting resolution','↗'],['In progress',count(rows,r=>r.state==='working'),'Cleaning underway','◷'],['Overdue',count(rows,late),'Over 30 minutes','!'],['To inspect',pending,'Completed visits','✓']]);
 app.innerHTML=`<aside>${brand}<nav>${Object.entries(pages).map(([k,[icon,name]])=>`<a href="#${k}" class="${page===k?'on':''}"><b>${icon}</b>${name}</a>`).join('')}</nav><footer>CleanPulse v1.4<a href="https://github.com/ManeeshNandan/CleanPulse">View source on GitHub</a></footer></aside><main><header><div><h1>${page==='home'?'Manager overview':pages[page][1]}</h1><p>Interactive demo · Sample data saved in this browser</p></div><div class="actions"><button data-action="reset">Reset demo</button><a class="btn go" href="#rate/0">Try a rating</a></div></header>${page==='qr'?`<p class="notice">Scan to try a location on your phone. Each device has its own demo data.</p><div class="places">${sites.map((s,i)=>`<section class="panel"><h2>${s}</h2><img src="qr${i}.png" alt="${s} feedback QR"><div class="actions"><a class="btn go" href="#rate/${i}">Open form</a><a class="btn" download href="qr${i}.png">Save QR</a></div></section>`).join('')}</div>`:page==='report'?report():stats+(page==='home'?charts():'')+queue(page)}</main>`
}
app.onchange=e=>{if(e.target.id==='site')location.hash='rate/'+e.target.value};
app.onclick=e=>{
 const b=e.target.closest('button');if(!b)return;
 let {action,id,score,filter:f}=b.dataset;
 if(score){choice=+score;render();return}
 if(f){filter=f;render();return}
 if(action==='reset'){if(!confirm('Replace your demo changes with fresh sample data?'))return;data=seed();filter='open'}
 else if(action==='submit'){
 const site=+document.querySelector('#site').value,time=Date.now();
 data.unshift({id:data[0].id+1,site,score:choice,time,start:time,state:choice===3?'recorded':'new',queue:choice===2?'manager':'staff',visits:[]});save();
 app.innerHTML=`<div class="form">${brand}<section class="panel"><h1>Thank you!</h1><p>${sites[site]}</p><p>${['','A cleaning request was added to the staff queue.','A request was added for manager review.','Your positive rating was recorded.'][choice]}</p><small>Demo only · saved on this device</small><a class="btn go" href="#${choice===1?'staff':'home'}">${choice===1?'View staff queue':'View dashboard'}</a></section></div>`;choice=0;return
 }else{
 let r=data.find(r=>r.id===+id);if(!r)return;
 if(action==='delegate'){r.queue='staff';r.state='new';toast('Sent to staff')}
 if(action==='start'){r.state='working';toast('Cleaning started')}
 if(action==='resolve'){r.state='inspect';r.visits.push(Math.ceil((Date.now()-r.start)/minute));toast('Ready for manager inspection')}
 if(action==='verify'){r.state='verified';toast('Inspection passed')}
 if(action==='return'){let reason=prompt('Reason for repeat cleaning');if(!reason?.trim())return;r.reason=reason.trim().slice(0,150).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');r.state='new';r.start=Date.now();toast('Returned to staff')}
 }
 save();render()
};
window.onhashchange=()=>{filter='open';choice=0;render();window.scrollTo(0,0)};
render();
