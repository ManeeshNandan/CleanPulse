(()=>{
 const box=document.getElementById('reviewReminder');
 let loading=false;
 async function refresh(){
  if(loading||document.hidden)return;
  loading=true;
  try{
   const response=await fetch('/inspection-reminders/',{cache:'no-store'});
   if(!response.ok||response.redirected)throw Error();
   const data=await response.json();
   if(String(data.hospital)!==box.dataset.unit)throw Error();
   const count=data.complaints+data.rounds;
   const message=count+' overdue inspections · Complaint visits '+data.complaints+' · Scheduled rounds '+data.rounds;
   if(box.firstElementChild.textContent!==message)box.firstElementChild.textContent=message;
   box.hidden=!count;
  }catch{box.hidden=true}
  finally{loading=false}
 }
 refresh();setInterval(refresh,60000);document.addEventListener('visibilitychange',refresh)
})();
