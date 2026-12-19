const palettes={'#08776c':'Teal','#1857a4':'Blue','#6941a5':'Violet','#973953':'Berry'};
const marks=['✳','♥','◆','✦'];
const widgets={sentiment:'Cleanliness sentiment',trend:'Feedback trend',hotspots:'Areas needing attention'};
function identity(){
 const saved=groupData.appearance?.[unitId]||{};
 return {...saved,mark:marks.includes(saved.mark)?saved.mark:'✳',
   color:Object.hasOwn(palettes,saved.color)?saved.color:'#08776c'};
}
function hospitalBrand(){
 const b=identity();
 return `<div class="brand"><i>${b.mark}</i> ${encode(b.name||'CleanPulse')}</div>`;
}
function applyAppearance(page){
 const b=identity(),active=page==='rate'||(session&&page!=='login');
 app.style.setProperty('--accent',active?b.color:'#08776c');
 for(const key of Object.keys(widgets))app.classList.toggle('hide-'+key,b[key]===false);
}
function attentionPanel(list){
 const rows=sites.map((name,i)=>({name,n:list.filter(r=>r.site===i&&r.score<3).length}))
   .filter(r=>r.n).sort((a,b)=>b.n-a.n);
 return `<section class="panel hotspots"><h2>Areas needing attention</h2><small>Poor and average ratings · 7 days</small>
 ${rows.map(r=>`<p class="line">${encode(r.name)} <b>${r.n}</b></p>`).join('')||'<p>No low ratings this week.</p>'}</section>`;
}
function appearancePage(){
 const b=identity();
 return `<form id="appearance" data-unit="${unitId}">
 <div id="sample" style="background:${b.color}">${b.mark} ${encode(b.name||'CleanPulse')}</div>
 <section class="panel"><h2>Hospital identity</h2><p>Personalise the workspace and visitor pages for ${encode(groupData.units[unitId])}. Demo preferences stay in this browser.</p>
 <label>Display name<input name="display" maxlength="36" placeholder="CleanPulse" value="${encode(b.name||'')}"></label>
 <label>Symbol<select name="mark">${marks.map(m=>`<option ${m===b.mark?'selected':''}>${m}</option>`).join('')}</select></label>
 <label>Accent colour<select name="color">${Object.entries(palettes).map(([k,v])=>`<option value="${k}" ${k===b.color?'selected':''}>${v}</option>`).join('')}</select></label></section>
 <section class="panel"><h2>Manager dashboard</h2>${Object.entries(widgets).map(([k,v])=>`<label><input type="checkbox" name="${k}" ${b[k]===false?'':'checked'}> ${v}</label>`).join('')}</section>
 <div class="actions"><button class="go">Save appearance</button><button value="restore">Restore defaults</button><a class="btn" href="#rate/0/${unitId}">Visitor preview</a></div></form>`;
}
document.addEventListener('input',e=>{
 if(e.target.form?.id!=='appearance')return;
 const f=e.target.form.elements,sample=document.getElementById('sample');
 sample.textContent=f.mark.value+' '+(f.display.value.trim()||'CleanPulse');
 sample.style.backgroundColor=f.color.value;
});
function saveAppearance(e){
 e.preventDefault();
 if(session?.level!==0||Number(e.target.dataset.unit)!==unitId)return;
 const f=e.target.elements;
 const b={name:f.display.value.trim().slice(0,36),mark:f.mark.value,color:f.color.value};
 for(const k of Object.keys(widgets))b[k]=f[k].checked;
 groupData.appearance??={};
 if(e.submitter?.value==='restore')delete groupData.appearance[unitId];
 else groupData.appearance[unitId]=b;
 persist();render();toast('Appearance saved');
}
