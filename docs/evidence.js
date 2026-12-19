function photoRule(site){
 return !!groupData.photoRules?.[unitId]?.[site];
}
function proofControls(r,page,locked){
 if(locked||r.queue!=='staff')return '';
 if(['new','working'].includes(r.state)){
  const before=r.state==='new',required=before?photoRule(r.site):r.proof?.required;
  return `<label class="sample-proof"><input type="checkbox" id="sample-${r.id}"> Attach sample ${before?'before':'after'} view (${required?'required':'optional'})</label>`;
 }
 if(page!=='quality'||!r.proof)return '';
 const pair=r.proof.before&&r.proof.after;
 if(!pair)return `<small>Sample views · ${r.proof.before?'Before only':r.proof.after?'After only':'None'}</small>`;
 return `<details class="sample-proof"><summary>Compare before and after</summary>
 <small>Illustrated demo · no photos uploaded</small>
 <div class="tiles"><div></div></div>
 <label>Before (left) · After (right)<input type="range" value="50" min="0" max="100" aria-label="Before view width"></label>
 ${r.state==='inspect'&&r.proof.required?`<label><input type="checkbox" id="compare-${r.id}"> I compared both views</label>`:''}</details>`;
}
document.addEventListener('input',e=>{
 if(e.target.matches('.sample-proof input[type=range]'))
  e.target.closest('.sample-proof').style.setProperty('--split',e.target.value+'%');
});
