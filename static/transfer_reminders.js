(()=>{
 const box=document.getElementById('transferReminder');
 let busy=false;
 async function refresh(){
  if(document.hidden||busy)return;
  busy=true;
  try{
   const res=await fetch('/round-transfer-count/',{cache:'no-store'});
   if(!res.ok||res.redirected)throw Error();
   const data=await res.json();
   if(String(data.hospital)!==box.dataset.unit||String(data.user)!==box.dataset.user)throw Error();
   const label='Round transfers awaiting receipt · '+data.count+' · Overdue '+data.overdue;
   if(box.firstElementChild.textContent!==label)box.firstElementChild.textContent=label;
   box.hidden=!data.count;
  }catch{box.hidden=true}
  finally{busy=false}
 }
 refresh();setInterval(refresh,60000);document.addEventListener('visibilitychange',refresh);
})();
