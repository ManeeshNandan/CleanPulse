let busy=false, dirty=false;
document.addEventListener('input',()=>dirty=true);
const paused=()=>dirty||document.hidden||document.querySelector('details[open], input:focus, select:focus, button:focus');
setInterval(async()=>{
 const status=document.getElementById('sync');
 if(busy)return;
 if(paused()){status.textContent='Updates paused while editing';return}
 busy=true;
 try{
  const response=await fetch(location.href,{cache:'no-store'});
  if(response.redirected){location.reload();return}
  if(!response.ok)throw Error();
  const next=new DOMParser().parseFromString(await response.text(),'text/html');
  if(!next.querySelector('.metrics'))throw Error();
  if(paused())return;
  const changed=next.querySelector('.metrics').textContent!==document.querySelector('.metrics').textContent;
  for(const selector of ['.metrics','.charts','.requests','.heat','.live']){
   const previous=document.querySelector(selector),fresh=next.querySelector(selector);
   if(previous&&fresh)previous.replaceWith(fresh);
   else if(fresh)document.querySelector('.requests').before(fresh);
   else previous?.remove();
  }
  const message=document.getElementById('sync');
  message.textContent=(changed?'Queue changed · ':'Updated · ')+new Date().toLocaleTimeString();
  if(changed)message.classList.add('green');
 }catch{status.textContent='Update failed · retrying in 15 seconds'}
 finally{busy=false}
},15000);
