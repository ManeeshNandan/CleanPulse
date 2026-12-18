# CleanPulse 1.4 — QR housekeeping feedback

[Open the interactive demo](https://maneeshnandan.github.io/CleanPulse/) · [Try visitor feedback](https://maneeshnandan.github.io/CleanPulse/#rate/0)

The GitHub Pages demo uses fictional data stored in the current browser. Try Poor → Staff queue → Start cleaning → Complete → Inspections. Average goes to the manager. Good updates the charts. Reset demo restores sample data. The demo does not send messages or connect to a hospital database. Deploy Django separately for shared use.

Version 1.4 adds a manager performance report for 7 or 30 days. Each completed cleaning visit counts once against its original deadline, including returned visits. No new database migration is required from 1.3.
A Django application for hospitals, offices or public facilities. Visitors scan a fixed QR code and submit one of three ratings without logging in. Managers and cleaning staff have role-based dashboards.

## Routing

| Rating | Result |
| --- | --- |
| 😞 Poor | New housekeeping cleaning request |
| 😐 Average | New housekeeping manager review request |
| 😊 Good | Feedback recorded for reporting; no work request |

Managers can review both queues and route manager-review requests to housekeeping. Staff can start an open cleaning request and resolve one assigned to them. Managers can start and resolve requests in either queue. Actions are recorded with an actor, timestamp and optional note. Managers can return completed cleaning for another visit before verification. The default resolution target is 30 minutes.

## Local setup

Requires Python 3.10+ (tested with 3.12 and Django 5.2).

```bash
python -m venv .venv
source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
python manage.py migrate
python manage.py setup_roles
python manage.py createsuperuser
python manage.py runserver
```

Open http://127.0.0.1:8000/. The superuser sees the manager dashboard and Django admin. In Django admin, create employees as Django users, set a password, and assign one of these groups:

- **Housekeeping Staff** — operational dashboard; only cleaning-queue requests.
- **Housekeeping Managers** — manager dashboard; all requests, QR locations, feedback CSV.
- **Superuser** — manager dashboard and Django administration.

No general signup or default passwords are included. Role groups are app-level and do not grant Django admin access by themselves. Managers create locations via Locations & QR. To deactivate a QR location, edit Active in Django admin.

Optional fictional demo data (run only on a fresh development database):

```bash
python manage.py seed_demo
```

## QR rollout

1. Set `PUBLIC_BASE_URL` in .env to your final externally reachable HTTPS site URL (or intranet URL accessible to every intended visitor). Do not use localhost for a shared mobile rollout.
2. Sign in as manager, open Locations & QR, and create a location for each washroom, lobby, ward or other area.
3. Open the printable QR poster and print it or download its PNG.
4. Scan using a separate phone connected to the intended network. Confirm the exact location and check that a Poor test appears in housekeeping and an Average test appears in manager review.
5. Set up staff accounts; the visible dashboard checks for changes every 15 seconds and pauses while forms or details are being edited. Reload after discarding unsaved edits. Requests appear in the database immediately after feedback submission; optional email is described below.

## Production checklist

- Use PostgreSQL by configuring DB_NAME, DB_USER, DB_PASSWORD, DB_HOST and DB_PORT.
- Set a random secret, DJANGO_DEBUG=0, ALLOWED_HOSTS and CSRF trusted origins in .env. Keep .env outside source control.
- Run migrations, setup_roles and collectstatic.
- Serve Gunicorn behind Nginx with TLS, proxy headers set by the trusted proxy only, and static files served by Nginx. Example: `gunicorn cleanpulse.wsgi:application --bind 127.0.0.1:8001 --workers 3`.
- Configure rate limiting for anonymous POSTs, monitoring, backups and retention rules. A signed feedback token prevents submission replay but is not an anti-bot system. Review network exposure and staff access with IT before real rollout.
- Do not collect patient names, MRNs, or other sensitive information in comments. Define a process to remove inappropriate submissions before production.
- Currently all staff see the housekeeping queue across locations, and all managers see all locations; unit-level visibility restrictions, external push alerts and hospital AD integration are future enhancements.

## Validation

```bash
DJANGO_DEBUG=1 python manage.py test
```

Includes automated tests for all three rating routes, duplicate form submission prevention, role access, request start and resolve, manager delegation, inactive locations, invalid ratings, QR PNG generation, exports, and authentication.

## Upgrading from 1.0, 1.1 or 1.2

Back up the database. Keep the same .env, database and public URL. Update the application files, install requirements, run the following commands in the application virtual environment, then restart the application server.

```bash
python manage.py migrate
python manage.py setup_roles
python manage.py collectstatic --noinput
```

Existing QR identifiers are preserved. Existing requests use 30 minutes. To change future targets, open Locations & QR and choose Resolution target. The timer starts at feedback submission and continues after delegation. A breach adds an event and appears in the manager's Escalated filter. The cleaning queue retains the work. Dashboard loads and actions check deadlines. For unattended escalation, schedule this command every minute, adjusting paths to your installation.

```cron
* * * * * /opt/cleanpulse/.venv/bin/python /opt/cleanpulse/manage.py process_alerts
```

## Using version 1.1

- Each location can have dated, non-overlapping shifts in TIME_ZONE. Schedule the same person at multiple locations to cover a floor. Only new cleaning requests and newly delegated requests use current coverage. Existing assignments remain until manually changed. Managers can reassign unstarted work.
- My open work shows assignments. All staff can still see the shared cleaning list. Managers see all queues and a seven-day heatmap of Good ratings divided by total ratings for each rated location. Green starts at 80%, amber at 50%, and red is below 50%.
- The QR form and confirmation support English, Malayalam and Hindi. Location names remain as entered.
- Before and after photos are optional on Start and Resolve. Only the assigned worker and managers can retrieve them. Files are re-encoded as JPEG with a longest side up to 1280 pixels and stored in the database. Configure the reverse proxy for multipart uploads above 5 MB. Limit each image to 5 MB and 25 megapixels. Keep people, charts, labels and patient data out of photos. Establish a retention process before enabling operational use. No automated deletion is included.
- Run tests with DJANGO_DEBUG=1. The suite covers shifts, deadlines, visibility, photos, language switching and the original feedback workflow.

## Version 1.2 notifications

Keep the existing database, .env and public URL. Apply the upgrade steps above. The migration creates the alert inbox and worker status. Existing events are not backfilled. Previously open requests can still trigger new escalations.

Open Alerts to see unread items or your history. Opening an item marks it read and filters the dashboard to that request. Use Dashboard to clear the filter. The unread count follows the dashboard refresh interval. Refresh the inbox page to see new items.

- Poor ratings go to the assigned worker or all active housekeeping staff for an uncovered location. Managers receive the alert if there are no matching staff accounts.
- Average ratings and overdue work go to active managers and superusers. Delegating or changing assignments alerts the receiving team. Resolutions notify managers in the app only.
- The database holds each recipient's own read status. Email content includes the location, request reference, target time and authenticated link. Comments and photos stay out of emails.

### Optional email

Copy the email section of .env.example into your existing .env. Set the SMTP host, port, username, password and sender. Use EMAIL_USE_SSL=0 for STARTTLS or 1 for implicit TLS. Set the email on each employee account in Django admin. Set ALERT_EMAIL=1 only when ready to send. Restart application processes. Future alerts then enter the queue. Older disabled alerts stay in the app.

Replace the previous check_deadlines cron job with the process_alerts command in the upgrade section. It checks escalations even with email disabled. Run every minute using the same environment as the application. One run handles up to 100 queued messages. A manual run may send real mail.

Managers can open Alerts > Email activity to preview content and review counts, the last successful run, current account addresses and attempt history counts. A warning appears after three minutes without a completed run. Zero attempts usually means the message has not reached a running worker. Inspect cron logs and application configuration. Accepted indicates SMTP acceptance only. Failed attempts retry after 5 and 10 minutes. After three failures, correct the issue and requeue manually. Missing addresses can be corrected and requeued. Superseded work can be skipped. Interrupted sending is flagged uncertain after ten minutes. Check the mail server before resending to avoid duplicates. SMTP timeouts can also cause duplicates.

Verification uses Django's in-memory email backend and simulated failures. Test with a dedicated staging mailbox before rollout.

## Version 1.3 quality checks

Use the upgrade steps above. Migration 0006 sets all existing requests and evidence to visit 1. All previously completed housekeeping requests enter the pending inspection list. Existing QR codes, visitor ratings and request references stay unchanged. Manager-only reviews do not require inspection unless delegated to housekeeping.

1. Sign in as a manager and open Quality checks. Filter by location or open a single completed cleaning from the dashboard.
2. Check the visitor feedback, staff completion note and any photos. Verification is a manager decision. The system does not analyze images. Verification is final for this visit.
3. If another visit is needed, enter a reason and choose Request repeat cleaning. The same request returns to the current shift worker or the shared queue. The reason is visible to staff. Keep personal information out of inspection notes.
4. The current location target starts again at the return time. The prior worker, deadline, escalation time, completion time, evidence and decision remain in the inspection history. Previous photos are available to managers only. The existing alert worker handles repeat alerts.
5. Verified and returned totals count inspection decisions across all dates. A request can have several returned visits and one final verification. The dashboard and original feedback CSV describe the current request state. Repeat visits do not add visitor ratings.

Automated checks cover role restrictions, mandatory reasons, repeated submissions, out-of-date forms, repeat routing, deadline reset and per-visit photo access. Test with a staging account before operational use.
