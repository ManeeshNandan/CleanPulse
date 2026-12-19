document.addEventListener('input', event => {
  if (!event.target.matches('.compare-visit input[type="range"]')) return;
  const box = event.target.closest('.compare-visit');
  box.style.setProperty('--split', event.target.value + '%');
});
