self.addEventListener('push', event => event.waitUntil((async () => {
  const payload = event.data.json();
  const response = await fetch('/mobile/', {cache:'no-store', redirect:'error'});
  if (!response.ok) return;
  const state = await response.json();
  if (state.active && state.unread && payload.user === state.user && payload.unit === state.unit) {
    await self.registration.showNotification('CleanPulse', {
      body:'New housekeeping activity. Open Alerts to review.', tag:'cleanpulse'
    });
  }
})()));
self.addEventListener('notificationclick', event => {
  event.notification.close();
  event.waitUntil(self.clients.openWindow('/alerts/'));
});
