(() => {
 const labels={all:'All screens',online:'Online',attention:'Needs attention',waiting:'Pairing'};
 let current,filter='all',busy=false;
 async function update(){
  const bar=document.querySelector('#screen-health');
  if(!bar||busy)return;
  if(current!==bar){
   current=bar;filter='all';
   bar.innerHTML='<div style="display:flex;flex-wrap:wrap;gap:8px"></div><p role="status"></p>';
   for(const key in labels){
    const button=document.createElement('button');
    button.type='button';button.dataset.key=key;
    button.onclick=()=>{filter=key;apply()};
    bar.firstChild.append(button);
   }
  }
  const cards=[...document.querySelectorAll('[data-screen-id]')];
  const message=bar.lastChild;
  function apply(){
   let visible=0;
   for(const card of cards){
    card.hidden=filter!=='all'&&card.dataset.state!==filter;
    card.style.display=card.hidden?'none':'';
    if(!card.hidden)visible++;
   }
   for(const b of bar.querySelectorAll('button')){
    const key=b.dataset.key,selected=key===filter;
    b.textContent=labels[key]+' · '+cards.filter(c=>key==='all'||c.dataset.state===key).length;
    b.setAttribute('aria-pressed',selected);
    b.style.cssText='border:1px solid #b5cfce;border-radius:12px;padding:12px;font-weight:700;cursor:pointer;'+
     (selected?'background:#10565a;color:white':'background:white;color:#174448');
   }
   message.textContent=(visible?'':'No matching screens. ')+(bar.dataset.note||'');
  }
  busy=true;
  try{
   let rows;
   if(bar.hasAttribute('data-demo')){
    rows=screens().map(d=>({id:d.id,waiting:!!d.code,remaining:d.expires-Date.now(),
     age:Date.now()-Number(localStorage.getItem(deviceKey()+'.seen.'+d.id)||0)}));
   }else{
    const r=await fetch('?health=1',{cache:'no-store',signal:AbortSignal.timeout(8000)});
    if(!r.ok||r.redirected)throw Error();
    rows=await r.json();
   }
   const index=new Map(rows.map(d=>[String(d.id),d]));
   let changed=cards.length!==rows.length;
   for(const card of cards){
    const d=index.get(card.dataset.screenId);
    let state='attention',text='Registration changed · Reload this page';
    if(!d)changed=true;
    else if(d.remaining<=0)text='Expired · Pair again';
    else if(d.inactive)text='Inactive location · Change coverage';
    else if(d.waiting){state='waiting';text='Waiting for pairing · '+Math.ceil(d.remaining/60000)+' min left'}
    else if(d.age==null||d.age>60000)text='No update for over a minute · Check TV power and network';
    else if(d.remaining<=86400000)text='Online · Pairing expires within 24 hours';
    else {state='online';text='Online · Updated '+Math.max(0,Math.floor(d.age/1000))+'s ago'}
    card.dataset.state=state;
    const badge=card.querySelector('[data-health]');
    badge.textContent=text;
    badge.style.color={attention:'#ac4017',online:'#007559',waiting:'#4356ae'}[state];
   }
   bar.dataset.note=changed?'Registrations changed. Reload to see all screens.':'Checked '+new Date().toLocaleTimeString()+' · Updates every 15 seconds';
  }catch{
   bar.dataset.note='Health check failed. Previous results may be stale.';
  }finally{busy=false;apply()}
 }
 update();
 setInterval(()=>{if(!document.hidden)update()},15000);
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)update()});
 window.addEventListener('screen-list',update);
})();
