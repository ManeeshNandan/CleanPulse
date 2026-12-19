const appearanceForm = document.getElementById('appearance');
function showBrand() {
  const fields = appearanceForm.elements;
  const preview = document.getElementById('preview');
  preview.textContent = fields.brand_mark.value + ' ' + (fields.brand_name.value.trim() || 'CleanPulse');
  preview.style.backgroundColor = fields.brand_color.value;
}
appearanceForm.addEventListener('input', showBrand);
showBrand();
