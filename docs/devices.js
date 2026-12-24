const deviceKey=()=> 'cleanpulse.tv.'+unitId;
const screens=()=>JSON.parse(localStorage.getItem(deviceKey())||'[]');
const saveScreens=rows=>localStorage.setItem(deviceKey(),JSON.stringify(rows));
function coverageSelector(scope=''){
 return `<label>Coverage<select required name="scope"><option disabled value="" ${scope===''?'selected':''}>Choose coverage</option>
 ${sites.map((name,i)=>`<option value="${i}" ${scope===String(i)?'selected':''}>${encode(name)}</option>`).join('')}
 <option value="all" ${scope==='all'?'selected':''}>Whole hospital</option></select></label>`;
}
function devicePage(){
 queueMicrotask(()=>window.dispatchEvent(new Event('screen-list')));
 return `<section class="panel"><h2>Screen health</h2><div id="screen-health" data-demo></div></section><section class="panel"><h2>Pair a screen</h2>
 <p>Generate a code, then open the TV simulator in a second tab in this browser. The hospital server supports separate physical devices.</p>
 <form class="supply" data-device="new" data-unit="${unitId}"><label>Screen name<input name="screenName" required maxlength="64" placeholder="Staff room"></label>
 ${coverageSelector()}<button class="go">Generate code</button></form>
 <p><a class="btn" target="_blank" rel="noopener" href="#pair/${unitId}">Open TV simulator ↗</a></p></section>
 <h2>Registered screens</h2><div class="places">${screens().map(d=>`<section class="panel" data-screen-id="${encode(d.id)}"><strong data-health></strong><h2>${encode(d.name)}</h2>
 ${d.expires<=Date.now()?'Expired':d.code?`<p>One-time demo code</p><strong class="tvcode">${encode(d.code)}</strong>`:'Paired'}
 <p>Expires ${new Date(d.expires).toLocaleString()}</p>
 <form class="supply" data-device="${encode(d.id)}" data-unit="${unitId}">${coverageSelector(d.scope)}
 <button class="go" value="scope">Update screen</button> <button value="revoke">Revoke access</button></form></section>`).join('')||'No registered screens.'}</div>`;
}
function deviceSubmit(e){
 e.preventDefault();
 const f=e.target,v=f.elements;
 if(f.dataset.device==='pair'){
  const rows=screens(),device=rows.find(d=>d.code&&d.code===v.code.value.trim().toUpperCase()&&d.expires>Date.now());
  if(!device)return toast('Invalid or expired code');
  device.code=null;device.expires=Date.now()+30*86400000;
  sessionStorage.setItem(deviceKey(),device.id);saveScreens(rows);render();return;
 }
 if(!session||session.level===3||unitId!==+f.dataset.unit)return;
 let rows=screens();
 if(f.dataset.device==='new'){
  const name=v.screenName.value.trim();if(!name)return toast('Enter a screen name');
  rows.push({name,id:crypto.randomUUID(),code:crypto.randomUUID().slice(0,8).toUpperCase(),scope:v.scope.value,expires:Date.now()+600000});
 }else{
  const d=rows.find(d=>d.id===f.dataset.device);if(!d)return render();
  if(e.submitter.value==='revoke')rows=rows.filter(r=>r!==d);
  else d.scope=v.scope.value;
 }
 saveScreens(rows);render();
}
function showPair(id){
 if(!Number.isInteger(id)||!groupData.units[id])return;
 unitId=id;
 const token=sessionStorage.getItem(deviceKey());
 function activeDevice(){return screens().find(d=>d.id===token&&!d.code&&d.expires>Date.now())}
 if(!activeDevice()){
  app.innerHTML=`<section class="wall"><div class="pair-card"><h1>Pair TV simulator</h1>
  <p>Enter the code from TV devices in the other tab. Fictional data only.</p>
  <form data-device="pair"><label>Demo code<input name="code" required maxlength="8"></label><button>Connect display</button></form></div></section>`;
  return;
 }
 data=loadData();
 stopWall=mountDisplay(app,()=>{
  const d=activeDevice();if(!d)return null;
  localStorage.setItem(deviceKey()+'.seen.'+d.id,Date.now());
  const sample=wallSample();
  if(d.scope!=='all'){
   const name=sites[d.scope];
   sample.hospital+=' · '+name;
   for(const type of ['jobs','rounds'])sample[type]=sample[type].filter(r=>r.place===name);
  }
  return sample;
 },null,true);
}
window.addEventListener('storage',e=>{
 if(e.key===deviceKey()&&['devices','pair'].includes(route()[0]))render();
});
