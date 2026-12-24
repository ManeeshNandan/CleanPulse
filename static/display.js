function mountDisplay(root, source, back, demo=false){
  root.innerHTML=`<section class="wall">
    <div class="wall-head"><div><div class="wall-brand"></div><h1>Housekeeping</h1></div>
    <div class="wall-sync" role="status">Connecting…</div></div>
    <div class="wall-kpis"></div>
    <div class="wall-heading"><h2>Loading requests</h2><span></span></div>
    <div class="wall-list"></div>
    <div class="wall-controls">
    <select class="wall-mode" aria-label="Queue filter"><option value="all">All work</option><option value="urgent">Overdue &amp; due in 10m</option><option value="jobs">Requests only</option><option value="rounds">Rounds only</option><option value="free">Unassigned requests</option></select>
    <button data-cmd="prev" aria-label="Previous page">←</button>
    <button data-cmd="pause">Pause rotation</button>
    <button data-cmd="next" aria-label="Next page">→</button>
    <select class="wall-delay" aria-label="Page duration"><option value="10">10 seconds</option><option value="20">20 seconds</option><option value="30">30 seconds</option></select>
    <button data-cmd="full">Full screen</button><a class="wall-back">Exit</a></div>
  </section>`;
  const $=s=>root.querySelector(s);
  const wall=$('.wall'),sync=$('.wall-sync'),list=$('.wall-list'),mode=$('.wall-mode');
  if(back)$('.wall-back').href=back;else $('.wall-back').remove();
  const el=(tag,text,cls='')=>{
    const node=document.createElement(tag);
    node.className=cls;node.textContent=text;return node;
  };
  let data=null,index=0,paused=false,delay=10000,advance=Date.now()+delay,loaded=0,ended=false,busy=false;
  function clear(message){
    data=null;index=0;sync.textContent=message;
    $('.wall-brand').textContent='';$('.wall h1').textContent='Housekeeping';
    $('.wall-kpis').replaceChildren();$('.wall-heading h2').textContent='Queue unavailable';
    $('.wall-heading span').textContent='';list.replaceChildren();
  }
  function paint(step=0){
    if(!data)return;
    const now=data.now+(Date.now()-loaded);
    const pages=[];
    const size=window.innerWidth<800?3:window.innerHeight<750?4:5;
    const counts=[['Open requests',data.jobs.length],['In progress',data.jobs.filter(j=>j.status==='In progress').length],
      ['Overdue requests',data.jobs.filter(j=>j.due<=now).length],['Rounds due now',data.rounds.filter(v=>v.start<=now).length]];
    $('.wall-kpis').replaceChildren(...counts.map(([name,n],i)=>{
      const card=el('div','','wall-stat'+(i===2&&n?' urgent':''));
      card.append(el('span',name),el('strong',n));return card;
    }));
    const groups={
      all:[['Request queue',data.jobs],['Cleaning rounds',data.rounds]],
      urgent:[['Urgent work',[...data.jobs,...data.rounds].filter(r=>r.due<=now+600000)]],
      jobs:[['Request queue',data.jobs]],rounds:[['Cleaning rounds',data.rounds]],
      free:[['Unassigned requests',data.jobs.filter(r=>r.status==='Unassigned')]]
    };
    for(const [title,rows] of groups[mode.value]){
      rows.sort((a,b)=>a.due-b.due||a.ref.localeCompare(b.ref));
      for(let i=0;i<Math.max(1,rows.length);i+=size)pages.push({title,rows:rows.slice(i,i+size)});
    }
    index=(index+step+pages.length)%pages.length;
    const page=pages[index];
    $('.wall-heading h2').textContent=page.title;
    $('.wall-heading span').textContent=(paused?'Paused · ':'')+'Page '+(index+1)+' / '+pages.length;
    list.replaceChildren();
    if(!page.rows.length)list.append(el('p','No work in this view','wall-empty'));
    for(const item of page.rows){
      const upcoming=item.start>now,ms=(upcoming?item.start:item.due)-now;
      const late=!upcoming&&ms<=0,soon=!late&&item.due<=now+600000;
      const when=upcoming?'Starts in':late?'Overdue':'Due in';
      const mins=Math.ceil(Math.abs(ms)/60000);
      const row=el('div','','wall-row '+(late?'urgent':soon?'soon':''));
      row.append(el('span',item.ref),el('strong',item.place),el('span',item.status||(upcoming?'Upcoming':'Due now')),
        el('b',when+' '+mins+'m'));
      list.append(row);
    }
  }
  async function refresh(){
    if(ended||busy||document.hidden)return;
    busy=true;
    try{
      const result=await source();
      if(ended||document.hidden)return;
      if(!result){clear('Access changed');stop();if(root.dataset.tv)location.replace('/tv/');return}
      data=result;loaded=Date.now();
      $('.wall-brand').textContent=result.brand+'  /  HOUSEKEEPING';
      $('.wall h1').textContent=result.hospital;
      sync.textContent=(demo?'Demo':'Live')+' · Updated '+new Date(result.now).toLocaleTimeString();
      paint();
    }catch{if(!ended)clear('Offline · retrying automatically')}
    finally{busy=false}
  }
  function visibility(){
    if(document.hidden)clear('Paused while hidden');else refresh();
  }
  function stop(){
    ended=true;clearInterval(poll);clearInterval(timer);
    document.removeEventListener('visibilitychange',visibility);
    window.removeEventListener('pagehide',hide);
    window.removeEventListener('pageshow',visibility);
    window.removeEventListener('resize',resize);
  }
  function hide(){clear('Reconnecting…')}
  function resize(){paint()}
  wall.onclick=async e=>{
    const cmd=e.target.dataset.cmd;
    if(cmd==='full'){
      try{if(document.fullscreenElement)await document.exitFullscreen();else await wall.requestFullscreen()}
      catch{e.target.textContent='Full screen unavailable'}
      return;
    }
    if(cmd==='pause'){paused=!paused;e.target.textContent=paused?'Resume rotation':'Pause rotation'}
    if(cmd){advance=Date.now()+delay;paint(cmd==='next'?1:cmd==='prev'?-1:0)}
  };
  if(!wall.requestFullscreen)$('[data-cmd="full"]').hidden=true;
  $('.wall-delay').onchange=e=>{delay=Number(e.target.value)*1000;advance=Date.now()+delay};
  mode.onchange=()=>{index=0;advance=Date.now()+delay;paint()};
  const poll=setInterval(refresh,15000);
  const timer=setInterval(()=>{
    if(!data||document.hidden)return;
    if(Date.now()-loaded>30000){clear('Refresh delayed · retrying');return}
    if(!paused&&Date.now()>=advance){paint(1);advance=Date.now()+delay}
  },500);
  document.addEventListener('visibilitychange',visibility);
  window.addEventListener('pagehide',hide);
  window.addEventListener('pageshow',visibility);
  window.addEventListener('resize',resize);
  refresh();
  return stop;
}
const displayRoot=document.getElementById('display');
if(displayRoot)mountDisplay(displayRoot,async()=>{
  const response=await fetch(displayRoot.dataset.source,{cache:'no-store',signal:AbortSignal.timeout(8000)});
  if(response.redirected||[401,403].includes(response.status))return null;
  if(!response.ok)throw Error();
  return response.json();
},displayRoot.dataset.back);
