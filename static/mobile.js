(() => {
  const badge = document.querySelector('#liveCount');
  const button = document.querySelector('#pushToggle');
  const status = document.querySelector('#pushStatus');
  let state, busy = false;
  async function sync(body) {
    const options = body ? {method:'POST', headers:{
      'X-CSRFToken':document.querySelector('[name=csrfmiddlewaretoken]').value,
      'Content-Type':'application/json'}, body:JSON.stringify(body)} : {};
    const response = await fetch('/mobile/', {...options, cache:'no-store',redirect:'error'});
    if (!response.ok) throw Error();
    const result = await response.json();
    if (String(result.user)!==badge.dataset.user || String(result.unit)!==badge.dataset.unit) {
      location.reload();
      return;
    }
    state = result;
    badge.textContent = state.unread ? ' · '+state.unread : '';
    if (!button) return;
    const supported = window.isSecureContext && 'PushManager' in window &&
      'serviceWorker' in navigator && 'Notification' in window;
    button.hidden = !(state.active || (supported && state.key));
    button.textContent = state.active ? 'Turn off mobile alerts' : 'Enable mobile alerts';
    status.textContent = state.active ? 'Enabled for this session' :
      !state.key ? 'Mobile push is disabled by IT.' : !supported ?
      'Use a compatible HTTPS browser. On iPhone, open from the Home Screen.' :
      'Only a generic message appears on your lock screen.';
  }
  async function refresh() {
    if (busy || document.hidden) return;
    try { await sync(); } catch { badge.textContent=' · offline'; }
  }
  if (button) button.onclick = async () => {
    busy = button.disabled = true;
    try {
      if (state.active) {
        await sync({disable:true});
        const reg = await navigator.serviceWorker.getRegistration();
        await (await reg?.pushManager.getSubscription())?.unsubscribe();
      } else {
        if (await Notification.requestPermission() !== 'granted') throw Error();
        await navigator.serviceWorker.register('/cleanpulse-worker.js');
        const reg = await navigator.serviceWorker.ready;
        const key = Uint8Array.from(atob(state.key.replace(/-/g,'+').replace(/_/g,'/')), c=>c.charCodeAt(0));
        const sub = await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:key});
        await sync(sub.toJSON());
      }
    } catch { status.textContent='Could not update alerts. Check browser permissions and try again.'; }
    finally { busy = button.disabled = false; }
  };
  refresh();
  setInterval(refresh,15000);
  document.addEventListener('visibilitychange',refresh);
})();
