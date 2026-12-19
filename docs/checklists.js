function tasksFor(site){
 const defaults=[['Check soap supply','Check floor is dry'],['Wipe reception counter','Empty bins'],['Wipe tables'],['Check corridor floor'],['Empty bins']];
 return groupData.tasks?.[unitId]?.[site]??(unitId<2?defaults[site]:[])
}
function checklistPage(){
 return `<section class="panel"><h2>Required cleaning tasks</h2><p>One task per line. Enter up to 12 distinct tasks of 100 characters each. Leave blank to disable. Changes apply to open and future cleaning visits at this hospital.</p></section><div class="places">${sites.map((name,i)=>`<form class="panel" data-checksite="${i}"><h2>${name}</h2><textarea aria-label="${name} tasks" name="tasks" rows="5">${encode(tasksFor(i).join('\n'))}</textarea><label><input type="checkbox" name="proof" ${photoRule(i)?"checked":""}> Require before and after views on new cleaning starts</label><button class="go">Save checklist</button></form>`).join('')}</div>`
}
function saveTasks(e){
 e.preventDefault();if(!session||session.level===3)return;
 const site=e.target.dataset.checksite;
 const items=e.target.elements.tasks.value.split(/\r?\n/).map(s=>s.trim()).filter(Boolean);
 if(items.length>12||items.some(s=>s.length>100)||new Set(items.map(s=>s.toLowerCase())).size!==items.length)return toast('Use up to 12 distinct tasks of 100 characters each');
 ((groupData.tasks??={})[unitId]??={})[site]=items;
 ((groupData.photoRules??={})[unitId]??={})[site]=e.target.elements.proof.checked;
 persist();toast('Saved for '+sites[site])
}
function taskBoxes(site,key){
 const tasks=tasksFor(site);
 return tasks.length?`<fieldset class="tasklist" id="tasks-${key}"><legend>Confirm each task</legend>${tasks.map(t=>`<label><input type="checkbox" value="${encode(t)}"> ${encode(t)}</label>`).join('')}</fieldset>`:''
}
function confirmedTasks(site,key){
 const tasks=tasksFor(site);
 if(tasks.length){
  const checked=Array.from(document.querySelectorAll('#tasks-'+key+' input:checked'),box=>box.value);
  if(JSON.stringify(checked)!==JSON.stringify(tasks)){toast('Confirm every cleaning task first');return null}
 }
 return tasks.slice()
}
function taskHistory(rows=[]){
 return rows.map(({visit,items})=>items.length?`<details class="tasklist"><summary>Visit ${visit} · ${items.length} confirmed</summary>${items.map(t=>`<div>✓ ${encode(t)}</div>`).join('')}</details>`:'').join('')
}
