function stockBook(){
 const saved=localStorage.getItem('cp-inventory-'+unitId);
 if(saved)return JSON.parse(saved);
 const rows=unitId<2?[['Paper towels','rolls',8,12,24],['Hand soap','bottles',20,5,0],['Bin liners','packs',0,3,0]]:[];
 return {version:0,items:rows.map(([name,unit,balance,threshold,pending])=>({name,unit,balance,threshold,pending})),log:[]};
}
function stockBanner(){
 const n=stockBook().items.filter(i=>i.balance<=i.threshold||i.pending).length;
 return n?`<p class="notice"><a href="#inventory">${n} stock alert${n===1?'':'s'} · Review inventory</a></p>`:'';
}
function inventoryPage(){
 const {items,log,version}=stockBook(),manager=session.level<3;
 const form=i=>`<form class="supply" data-stock="${i}" data-version="${version}" data-unit="${unitId}">`;
 const number=(name,label,min=0)=>`<label>${label}<input type="number" name="${name}" min="${min}" max="999999" required></label>`;
 return metrics([['Materials',items.length,'This hospital','▤'],['Low or empty',items.filter(i=>i.balance<=i.threshold).length,'At or below threshold','!'],['Requested',items.filter(i=>i.pending).length,'Awaiting receipt','↗'],['Available',items.filter(i=>i.balance>0).length,'With stock','✓']])+
 `${manager?`<details class="panel"><summary>Add material</summary>${form('new')}
 <label>Material<input required name="material" maxlength="80"></label><label>Unit<input required name="unit" maxlength="24"></label>
 ${number('balance','Opening stock')}${number('threshold','Low-stock threshold')}<button class="go" value="create">Add material</button></form></details>`:''}
 <p>Record whole units. Stock changes only on usage or confirmed receipt.</p>
 <div class="places">${items.map((i,k)=>{
 const used=log.filter(e=>e.index===k&&e.action==='use'&&e.time>=Date.now()-7*86400000).reduce((n,e)=>n+e.qty,0);
 return `<section class="panel"><span class="pill c${!i.balance?1:i.balance<=i.threshold?2:3}">${!i.balance?'Empty':i.balance<=i.threshold?'Low stock':'In stock'}</span>
 <h2>${encode(i.name)}</h2><strong>${i.balance} ${encode(i.unit)} on hand</strong><p>Alert at ${i.threshold} · ${used} used in 7 days</p>
 ${form(k)}${i.pending?`<p class="notice">${i.pending} requested</p>${manager?'<div class="actions"><button formnovalidate value="receive" class="go">Confirm full receipt</button><button formnovalidate value="decline">Decline</button></div>':''}`:''}
 ${i.balance||!i.pending?number('qty','Quantity',1):''}
 ${i.balance?`<label>Usage location<select name="place"><option value="">General use</option>${sites.map(s=>`<option>${encode(s)}</option>`).join('')}</select></label>`:''}
 <div class="actions">${i.balance?'<button class="go" value="use">Record use</button>':''}${!i.pending?'<button value="request">Request stock</button>':''}</div></form></section>`
 }).join('')}</div>
 <section class="panel"><h2>Latest 30 entries</h2>${log.slice(0,30).map(e=>`<p><b>${encode(items[e.index].name)} · ${encode(e.action)} ${e.qty}</b> · Balance ${e.balance}<br><small>${new Date(e.time).toLocaleString()} · ${encode(e.actor)} · ${encode(e.place)}</small></p>`).join('')||'No activity recorded yet.'}</section>`;
}
function saveStock(e){
 e.preventDefault();
 const book=stockBook(),form=e.target,f=form.elements,action=e.submitter?.value;
 if(!session||+form.dataset.unit!==unitId||book.version!==+form.dataset.version)return toast('Inventory changed. Refresh first.');
 if(session.level===3&&!['use','request'].includes(action))return;
 let index=+form.dataset.stock,item=book.items[index],qty=Number(f.qty?.value);
 const valid=n=>Number.isInteger(n)&&n>=0&&n<=999999;
 if(action==='create'){
  const name=f.material.value.trim(),unit=f.unit.value.trim(),balance=+f.balance.value,threshold=+f.threshold.value;
  if(!name||!unit||!valid(balance)||!valid(threshold)||book.items.some(i=>i.name===name))return toast('Check material name and opening quantities');
  item={name,unit,balance,threshold,pending:0};index=book.items.push(item)-1;qty=balance;
 }else if(item&&['receive','decline'].includes(action)&&item.pending){
  qty=item.pending;if(action==='receive')item.balance+=qty;item.pending=0;
 }else if(item&&valid(qty)&&qty>0){
  if(action==='use'&&item.balance>=qty)item.balance-=qty;
  else if(action==='request'&&!item.pending)item.pending=qty;
  else return toast('Check available stock and pending requests');
 }else return toast('Enter a positive quantity');
 book.log.unshift({index,action,qty,balance:item.balance,time:Date.now(),actor:session.name,place:action==='use'?f.place.value||'General use':'—'});
 book.version++;
 localStorage.setItem('cp-inventory-'+unitId,JSON.stringify(book));render();toast('Inventory updated');
}
