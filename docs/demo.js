const sites=['OPD washroom','Reception lobby','Cafeteria','Ward 3 corridor','Family lounge'],labels=['','Poor','Average','Good'],colors=['','#ed806e','#f1bf5c','#18a78a'],symbols=['','😞','😐','😊'];
const pages={devices:['▣','TV devices'],display:['▣','Live display'],audits:['☑','Audits'],inventory:['▤','Inventory'],branding:['✦','Appearance'],scorecards:['▥','Staff scorecards'],prevention:['◷','Prevention'],reports:['▤','Reports'],group:['▤','Hospital group'],digests:['✉','Inspection emails'],compare:['▥','Compare locations'],home:['▦','Overview'],staff:['✓','Staff queue'],handover:['⇄','Shift handover'],rounds:['◴','Cleaning rounds'],checklists:['☑','Checklists'],quality:['◎','Inspections'],escalations:['↗','Escalations'],outcomes:['▤','Inspection report'],report:['▥','Performance'],insights:['◷','Insights'],issues:['☷','Complaints'],team:['♙','Team access'],scale:['☺','Rating scale'],qr:['▣','QR codes'],rate:['☆','Rate a space']};
const key=(id=unitId)=> 'cleanpulse.demo.16.'+id,app=document.querySelector('#app'),brand='<div class="brand"><i>✳</i> CleanPulse</div>',minute=60000;
let data,choice=0,filter='open',timer;
function seed(index=unitId){
 if(index>1)return [];
 const list=[];
 for(let d=56;d>=0;d--)for(let i=0;i<(d?18+d%6-index*2:12);i++){
 const when=new Date();when.setDate(when.getDate()-d);
 const hour=i===0?10:i===1?11:i===2?15:i===3?16:Math.floor(i*24/24);
 when.setHours(hour,5+d%19,0,0);
 const time=d?when.getTime():Date.now()-(12-i)*5*minute;
 const score=i===0||index===1&&i===8&&d<10||i===2&&d%3===0||i===1&&d%5===0||i===3&&d%7===0||i===11&&!d?1:i%7===0?2:3;
 const site=i===0&&d>0&&d<=21?index:(Math.floor(i/2)+d*3+index)%5;
 const state=score===3?'recorded':d===0?(i===7?'review':i===11?'working':'new'):d===1&&i===0?'inspect':'verified';
 const issues=score===3||d%9===0?[]:Array.from(new Set([site,(d+i)%4===0?(site+2)%6:site]));
 list.unshift({proof:state==='inspect'?{before:true,after:true,required:true}:null,owner:score===1&&d?(d%2?'ST001 · Staff':'ST002 · Staff'):'',began:time+(2+d%6)*minute,issues,ends:score===1&&d&&!(i===1&&d%5===0)?[time+(9+(i*7+d*4)%33)*minute]:[],site,score,time,state,queue:score===2?'manager':'staff',id:list.length+101,visits:['verified','inspect'].includes(state)?[9+(i*7+d*4)%33]:[],start:time})
 }
 return list.sort((a,b)=>b.time-a.time)
}
function loadData(id=unitId){try{return JSON.parse(localStorage.getItem(key(id)))||seed(id)}catch{return seed(id)}}
data=loadData()
function save(){try{localStorage.setItem(key(),JSON.stringify(data))}catch{}}
function toast(s){clearTimeout(timer);document.querySelector('#toast').textContent=s;timer=setTimeout(()=>document.querySelector('#toast').textContent='',3500)}
function route(){return location.hash.slice(1).split('/')}
const count=(list,f)=>list.filter(f).length;
function metrics(items){return '<div class="stats">'+items.map(([name,value,note,icon])=>`<div class="stat"><div class="line"><label>${name}</label><i>${icon}</i></div><strong>${value}</strong><small>${note}</small></div>`).join('')+'</div>'}
function charts(){
 const days=Array.from({length:7},(_,i)=>{let dt=new Date();dt.setDate(dt.getDate()-6+i);return {day:dt.toLocaleDateString('en',{weekday:'short'}),list:data.filter(r=>new Date(r.time).toDateString()===dt.toDateString())}});
 const max=Math.max(...days.map(d=>d.list.length),1),list=days.flatMap(d=>d.list),n=s=>count(list,r=>r.score===s),pct=s=>Math.round(n(s)*100/(list.length||1));
 return `<div class="charts configurable"><section class="panel trend"><h2>Feedback by day</h2><small>Last seven days · ${list.length} ratings</small><div class="bars">${days.map(d=>`<div class="day"><div class="bar" style="height:${d.list.length/max*83}%">${[3,2,1].map(s=>`<div style="background:${colors[s]};height:${count(d.list,r=>r.score===s)*100/(d.list.length||1)}%" title="${labels[s]} · ${count(d.list,r=>r.score===s)}"></div>`).join('')}</div><span>${d.day}</span></div>`).join('')}</div></section>
 <section class="panel sentiment"><h2>Cleanliness ratings</h2><small>Last seven days</small><div class="mix"><div class="ring" style="background:conic-gradient(#18a78a ${pct(3)}%,#f1bf5c 0 ${100-pct(1)}%,#ed806e 0)"><div><strong>${pct(3)}%</strong><small>Good</small></div></div><div class="legend">${[3,2,1].map(s=>`<div class="line"><span><i class="dot" style="background:${colors[s]}"></i>${labels[s]}</span><b>${n(s)}</b></div>`).join('')}</div></div></section>${attentionPanel(list)}</div>`
}
const open=r=>['new','working','review'].includes(r.state),late=r=>open(r)&&Date.now()-r.start>30*minute;
function queue(page){
 const selectedSite=page==='home'&&sites[route()[1]]!==undefined&&Number.isInteger(+route()[1])?Number(route()[1]):null;
 const base=data.filter(r=>(reasonFilter===''||r.issues?.includes(Number(reasonFilter)))&&(selectedSite===null||r.site===selectedSite)&&r.score!==3&&(page!=='staff'||r.queue==='staff'));
 const tabs=page==='quality'?{inspect:'Awaiting inspection',verified:'Verified'}:{open:'Open',...(page==='home'?{manager:'Manager review'}:{}),late:'Overdue',all:'All'};
 if(!tabs[filter])filter=Object.keys(tabs)[0];
 const list=base.filter(r=>filter==='all'||(filter==='open'?open(r):filter==='manager'?open(r)&&r.queue==='manager':filter==='late'?late(r):filter===r.state));
 if(page==='quality'&&filter==='inspect'){
  const focus=reviewFocus?.unit===unitId&&!reviewFocus.round?reviewFocus.id:null;
  list.sort((a,b)=>Number(b.id===focus)-Number(a.id===focus)||(a.ends?.at(-1)||0)-(b.ends?.at(-1)||0))
 }
 return `<section class="panel"><div class="line"><h2>${page==='quality'?'Cleaning visits':'Service requests'}</h2><small>${list.length} results</small></div>${selectedSite===null?'':`<div class="notice">${sites[selectedSite]} · <a href="#home">Clear location</a></div>`}<div class="tabs">${reasonSelect()}${Object.entries(tabs).map(([k,v])=>`<button data-filter="${k}" class="${filter===k?'on':''}">${v}</button>`).join('')}</div>${list.map(r=>{
 const button=(action,title)=>`<button class="go" data-action="${action}" data-id="${r.id}">${title}</button>`;
 const locked=session.level===3&&r.owner&&r.owner!==session.name&&open(r);
 const actions=locked?'Assigned to another worker':r.state==='inspect'?(session.level===3?'Awaiting check':page==='quality'?button('verify','Verify')+button('return','Repeat'):'<a href="#quality" class="btn">Inspect</a>'):r.state==='verified'?'Verified':r.queue==='manager'?button('delegate','Send to staff'):r.state==='working'?button('resolve','Complete'):button('start','Start cleaning');
 return `<div class="row"><div><b>${sites[r.site]}</b><small>CP-${r.id} · ${new Date(r.time).toLocaleString('en',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})}</small>${r.owner?`<small>Assigned to ${encode(r.owner)}</small>`:''}${transferHistory(r)}${reasonTags(r)}${taskHistory(r.confirmations)}${proofControls(r,page,locked)}${!locked&&r.state==='working'?taskBoxes(r.site,'ticket'+r.id):''}${r.reason?`<small>${r.reason}</small>`:''}</div><div><span class="pill c${r.score}">${labels[r.score]}</span></div><div>${({new:r.queue==='manager'?'Manager review':'New',working:'In progress',inspect:'Awaiting check',verified:'Closed',review:'Manager review'})[r.state]}<small>${late(r)?'Overdue':open(r)?'Due '+new Date(r.start+30*minute).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}):r.visits.length+' visit(s)'}</small></div><div class="actions">${actions}</div></div>`
 }).join('')||'<p>No requests in this view.</p>'}</section>`
}
function report(){
 const visits=data.flatMap(r=>r.visits),met=visits.filter(v=>v<=30).length;
 return metrics([['Completed',visits.length,'All visits','✓'],['On time',met,'Within 30 minutes','◷'],['Late',visits.length-met,'Over target','!'],['Repeat visits',data.reduce((a,r)=>a+Math.max(0,r.visits.length-1),0),'Completed again','↺']])+`<section class="panel"><h2>On-time completion by location</h2>${sites.map((s,i)=>{let v=data.filter(r=>r.site===i).flatMap(r=>r.visits),n=v.filter(x=>x<=30).length,p=Math.round(n*100/(v.length||1));return `<div class="site"><div class="line"><b>${s}</b><b>${v.length?p+'%':'—'}</b></div><div class="track"><div style="width:${p}%"></div></div><small>${n} of ${v.length} within target</small></div>`}).join('')}</section>`
}
function rate(index){
 return `<div class="form">${hospitalBrand()}<section class="panel"><small>Visitor demo · ${encode(groupData.units[unitId])}</small><select aria-label="Location" id="site">${sites.map((s,i)=>`<option value="${i}" ${i===index?'selected':''}>${s}</option>`).join('')}</select><h1>How clean is this space?</h1><div class="faces">${options().map(([face,label,v],j)=>`<button class="c${v} ${choice===j+1?'chosen':''}" data-score="${j+1}" aria-pressed="${choice===j+1}"><span>${face}</span>${encode(label)}</button>`).join('')}</div>${reasonPicker()}<button class="go" data-action="submit" ${choice?'':'disabled'}>Submit feedback</button><small>Demo only. Ratings stay in this browser and do not contact housekeeping.</small></section><br><a href="#home">Manager dashboard</a></div>`
}
let stopWall;
function wallSample(){
 const now=Date.now();
 const jobs=(localStorage.getItem(key())?loadData():data).filter(open).map(r=>({
  place:sites[r.site],ref:'CP-'+r.id,due:r.start+30*minute,
  status:r.state==='working'?'In progress':r.queue==='manager'?'Manager review':r.owner?'Assigned':'Unassigned'
 }));
 const rounds=readRounds().filter(r=>!r.done&&!r.cancelled&&r.start<=now+120*minute&&r.due>=now-1440*minute)
   .map(r=>({place:sites[r.site],ref:'R-'+r.id,start:r.start,due:r.due}));
 return {now,hospital:groupData.units[unitId],brand:identity().name||'CleanPulse',jobs,rounds};
}
function render(){
 if(stopWall){stopWall();stopWall=null}
 let [page,id,h]=route();
 if(page==='pair'){showPair(+id);return}
 const desired=page==='rate'?(Number.isInteger(+h)&&groupData.units[+h]?+h:0):session?.unit??unitId;
 if(desired!==unitId){unitId=desired;data=loadData()}
 applyAppearance(page);
 if(page!=='rate'&&(!session||page==='login')){app.innerHTML=login();return}
 if(!Object.hasOwn(pages,page))page='home';
 if(page==='rate'){
  const index=sites[+id]?+id:0;
  if(qrPaused(index)){app.innerHTML=pausedForm(index);return}
  if(!visitRecorded){recordOpen(index);visitRecorded=true}
  app.innerHTML=rate(index);return
 }
 if(!permitted(page))page=session.level===3?'staff':'home';
 if(page==='display'){stopWall=mountDisplay(app,wallSample,'#home',true);return}
 checkWaiting();
 const rows=data.filter(r=>page!=='staff'||r.queue==='staff'),pending=count(rows,r=>r.state==='inspect');
 const stats=metrics([['Open requests',count(rows,open),'Awaiting resolution','↗'],['In progress',count(rows,r=>r.state==='working'),'Cleaning underway','◷'],['Overdue',count(rows,late),'Over 30 minutes','!'],['To inspect',pending,'Completed visits','✓']]);
 app.innerHTML=`<aside>${hospitalBrand()}<nav>${Object.entries(pages).filter(([k])=>permitted(k)).map(([k,[icon,name]])=>`<a href="#${k==='rate'?'rate/0/'+unitId:k}" class="${page===k?'on':''}"><b>${icon}</b>${name}</a>`).join('')}</nav><footer>CleanPulse v5.1<a href="https://github.com/ManeeshNandan/CleanPulse">View source on GitHub</a></footer></aside><main><header><div><h1>${page==='home'?'Manager overview':pages[page][1]}</h1><p>${encode(session.name)} · ${page==='group'?'All hospitals':encode(groupData.units[unitId])} · Demo</p></div><div class="actions">${session.level===0&&page!=='group'?`<select id="hospital" aria-label="Hospital">${hospitals()}</select>`:''}<button data-action="logout">Sign out</button>${session.level===0&&page!=='group'?'<button data-action="reset">Reset demo</button>':''}<a class="btn go" href="#rate/0/${unitId}">Try a rating</a></div></header>${page!=='group'?`<div id="receiptMount" aria-live="polite">${receiptBanner()}</div>`:''}${session.level<3&&!['group','outcomes'].includes(page)?`<div id="reminderMount" aria-live="polite">${reminderBanner()}</div>`:''}${page==='group'||page==='compare'?comparison(page==='group'):page==='checklists'?checklistPage():page==='handover'?handoverPage():page==='rounds'?roundPage():page==='digests'?digestLog():page==='escalations'?escalationPage():page==='outcomes'?outcomeReport():page==='issues'?issueReport():page==='insights'?insights():page==='team'?teamPage():page==='scale'?scalePage():page==='qr'?qrPage():page==='branding'?appearancePage():page==='devices'?devicePage():page==='audits'?auditPage():page==='inventory'?inventoryPage():page==='scorecards'?staffCards():page==='prevention'?preventionPage():page==='reports'?managementReports():page==='report'?report():auditReminder()+auditBanner()+stockBanner()+stats+`<details class="panel"><summary>Mobile alerts · Preview</summary>
<p>CleanPulse</p><strong>New housekeeping activity. Open Alerts to review.</strong>
<p>On your hospital server, enable alerts for this device in the Alerts menu. This demo sends no notifications.</p></details>`+(page==='home'?charts():'')+queue(page)}</main>`
}
app.onsubmit=e=>e.target.dataset.device!==undefined?deviceSubmit(e):e.target.id==='newAuditPlan'?saveAuditPlan(e):e.target.dataset.audit!==undefined?saveAudit(e):e.target.dataset.stock!==undefined?saveStock(e):e.target.id==='appearance'?saveAppearance(e):e.target.id==='reportPrefs'?saveReportPrefs(e):e.target.id==='dispatchRules'?saveDispatch(e):e.target.id==='escalationRules'?updateEscalations(e):e.target.id==="receiptTarget"?saveReceiptTarget(e):e.target.dataset.transfer?transferRequest(e):e.target.id==='handoverNote'?postHandover(e):e.target.id==="reviewTarget"?saveReviewTarget(e):e.target.dataset.checksite!==undefined?saveTasks(e):e.target.id==='roundplan'?savePlan(e):submitGroup(e);
app.onchange=e=>{
 if(e.target.id==='auditSite'){auditSite=+e.target.value;render();return}
 if(e.target.id==='digestDays'){digestDays=Number(e.target.value);render();return}
 if(e.target.id==='digestState'){digestState=e.target.value;render();return}
 if(e.target.id==='outcomeDays'){outcomeDays=Number(e.target.value);render();return}
 if(e.target.id==='outcomeKind'){outcomeKind=e.target.value;render();return}
 if(e.target.id==='insightSite'){insightSite=e.target.value;render();return}
 if(e.target.name==='issue'){if(e.target.checked)chosenReasons.add(+e.target.value);else chosenReasons.delete(+e.target.value);return}
 if(e.target.id==='issueSite'){issueSite=e.target.value;render();return}
 if(e.target.id==='reasonFilter'){reasonFilter=e.target.value;render();return}
 if(e.target.id==='hospital')changeUnit(+e.target.value);if(e.target.id==='site')location.hash='rate/'+e.target.value+'/'+unitId};
app.onclick=e=>{
 const b=e.target.closest('button');if(!b)return;
 let {action,id,score,filter:f}=b.dataset;
 if(action?.startsWith('qr-'))return qrAction(action,+id);
 if(action==='toggle-plan')return togglePlan(+id);
 if(action==='audit-export')return auditExport();
 if(action==='refresh-load'){render();return}
 if(action?.startsWith('handover-'))return handoverAction(action,id)
 if(action==='reminder-open'){outcomeKind='all';overdueOnly=true;location.hash='outcomes';return}
 if(action==='late-only'){overdueOnly=!overdueOnly;render();return}
 if(action==='focus-round'||action==='focus-request'){
  const round=action==='focus-round';reviewFocus={unit:unitId,id:+id,round};
  if(round){roundView='inspect';roundMine=false}
  location.hash=round?'rounds':'quality';return
 }
 if(action==='outcome-csv' &&session?.level<3)return exportOutcomes();
 if(action==='inspect-rounds'){roundView='inspect';roundMine=false;location.hash='rounds';return}
 if(action?.startsWith('round-')){roundAction(action,id);return}
 if(action==='exec-slot'&&session.level===0){executiveSlot=id;const x=b.closest('.weekscroll').scrollLeft;render();const selected=document.querySelector('#executive [aria-pressed=true]');if(selected){selected.closest('.weekscroll').scrollLeft=x;selected.focus({preventScroll:true})}return}
 if(action==='period'){executiveSlot=null;period=Number(id);render();return}
 if(action==='csv'){downloadReport(route()[0]==='group');return}
 if(action==='unitview'&&session.level===0){changeUnit(Number(id));location.hash='compare';return}
 if(action==='siteview'){location.hash='home/'+id;return}
 if(action==='pick'){selected=+id;render();return}
 if(action==='logout'){selected=session.level;session=null;persist();location.hash='login';render();return}
 if(score){choice=+score;if(options()[choice-1][2]===3)chosenReasons.clear();render();return}
 if(f){filter=f;render();return}
 if(action==='reset'&&session.level===0){if(!confirm('Replace your demo changes with fresh sample data?'))return;if(groupData.dispatch){delete groupData.dispatch[unitId];persist()}if(groupData.escalations){delete groupData.escalations[unitId];persist()}if(groupData.tasks){delete groupData.tasks[unitId];persist()}if(groupData.receiptMinutes){delete groupData.receiptMinutes[unitId];persist()}if(groupData.reviewMinutes){delete groupData.reviewMinutes[unitId];persist()}localStorage.removeItem('cp-plans-'+unitId);localStorage.removeItem('cp-audit-'+unitId);localStorage.removeItem('cp-inventory-'+unitId);localStorage.removeItem('cp-handover-'+unitId);writeRounds(null);data=seed();filter='open'}
 else if(action==='submit'){
 if(qrPaused(+document.querySelector('#site').value)){render();return}
 choice=options()[choice-1][2];const site=+document.querySelector('#site').value,time=Date.now();
 data.unshift({issues:choice===3?[]:[...chosenReasons],id:Math.max(100,...data.map(r=>r.id))+1,site,score:choice,time,start:time,state:choice===3?'recorded':'new',queue:choice===2?'manager':'staff',visits:[]});save();
 app.innerHTML=`<div class="form">${hospitalBrand()}<section class="panel"><h1>Thank you!</h1><p>${sites[site]}</p><p>${['','A cleaning request was added to the staff queue.','A request was added for manager review.','Your positive rating was recorded.'][choice]}</p><small>Demo only · saved on this device</small><a class="btn go" href="#${choice===1?'staff':'home'}">${choice===1?'View staff queue':'View dashboard'}</a></section></div>`;choice=0;return
 }else{
 let r=data.find(r=>r.id===+id);if(!r)return;
 if(action==='delegate'){r.waitingSince=Date.now();r.queue='staff';r.state='new';toast('Sent to staff')}
 if(['start','resolve'].includes(action)&&session.level===3&&r.owner&&r.owner!==session.name)return;
 if(action==='start'){
 const before=!!document.getElementById('sample-'+id)?.checked,required=photoRule(r.site);
 if(required&&!before)return toast('Attach the sample before view first');
 r.proof={before,required};r.began=Date.now();r.owner=session.name;r.state='working';toast('Cleaning started')}
 if(action==='resolve'){
 if(r.state!=='working')return;
 const items=confirmedTasks(r.site,'ticket'+r.id);if(!items)return;
 const after=!!document.getElementById('sample-'+id)?.checked;
 if(r.proof?.required&&!after)return toast('Attach the sample after view first');
 (r.proof??={}).after=after;
 (r.confirmations??=[]).push({visit:r.visits.length+1,items});r.state='inspect';(r.ends??=[]).push(Date.now());r.visits.push(Math.ceil((Date.now()-r.start)/minute));toast('Ready for manager inspection')}
 if(action==='verify'){
 if(session.level===3||r.state!=='inspect')return;
 if(r.proof?.required&&(!r.proof.before||!r.proof.after||!document.getElementById('compare-'+id)?.checked))return toast('Compare and confirm both views');
 r.state='verified';toast('Inspection passed')}
 if(action==='return'){if(session.level===3||r.state!=='inspect')return;let reason=prompt('Reason for repeat cleaning');if(!reason?.trim())return;r.reason=reason.trim().slice(0,150).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');r.proof=null;r.owner='';r.autoAt=null;r.waitingSince=null;r.state='new';r.start=Date.now();toast('Returned to staff')}
 }
 save();render()
};
window.onhashchange=()=>{visitRecorded=false;if(!["quality","rounds"].includes(route()[0]))reviewFocus=null;chosenReasons.clear();reasonFilter=route()[0]==='home'&&/^[0-6]$/.test(route()[2])?route()[2]:'';filter='open';choice=0;render();if(location.hash==="#insights/coverage"&&session?.level<3)document.querySelector("#coverage")?.scrollIntoView();else window.scrollTo(0,0)};
render();
