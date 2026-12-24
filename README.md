# CleanPulse 5.2 — QR housekeeping feedback

[Open the interactive demo](https://maneeshnandan.github.io/CleanPulse/) · [Try visitor feedback](https://maneeshnandan.github.io/CleanPulse/#rate/0)

Select IT Manager, Head, Manager or Staff on the demo sign-in page. The GitHub Pages demo uses fictional data stored in the current browser. Try Poor → Staff queue → Start cleaning → Complete → Inspections. Average goes to the manager. Good updates the charts. Reset demo restores sample data. The demo does not send messages or connect to a hospital database. Deploy Django separately for shared use.

Version 1.4 added a manager performance report for 7 or 30 days. Each completed cleaning visit counts once against its original deadline, including returned visits. No new database migration is required from 1.3.
A Django application for hospitals, offices or public facilities. Visitors scan a fixed QR code and submit one of three to five ratings without logging in. Managers and cleaning staff have role-based dashboards.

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
- Staff share the cleaning queue within their own hospital. Heads and managers have operational access within that hospital. External push and hospital AD are not configured.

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

## Version 1.5 · hospital groups

Back up the database and keep the existing .env and PUBLIC_BASE_URL. Run these commands from the project root before restarting the Django server.

```bash
python manage.py migrate
python manage.py setup_roles
python manage.py collectstatic --noinput
```

Existing locations and legacy role accounts without a membership belong to Main Hospital (ID 1). Existing QR identifiers remain unchanged. Use a Django superuser as IT Manager. Rename Main Hospital from Team access and add additional hospitals. IT switches the active hospital at the top of the dashboard. Check that selection before making changes. New locations and team accounts belong to the selected hospital. Use Team access for delegated provisioning. Employee IDs are globally unique. Keep Django admin access restricted to IT. Review old accounts and memberships before granting access.

| Role | Can provision | Access |
| --- | --- | --- |
| IT Manager | Head, Manager, Staff | All hospitals, one selected at a time, plus Django admin |
| Head | Manager | Own hospital, operations and rating setup |
| Manager | Staff | Own hospital operations and reporting |
| Staff | None | Own hospital cleaning queue |

Use /login/manager/ for management, /login/staff/ for employees or /login/ for automatic role routing. The demo sign-in only simulates these roles. Never enter real staff or patient information on GitHub Pages.

IT and Heads can configure 3–5 smileys under Rating scale. Choose one route per option. All three routes must remain represented. Custom labels appear across all languages. Restore defaults to use translated labels. Historical ratings retain the selected label and face from version 1.5 onward. Reports use the underlying Poor, Average and Good categories.

Insights uses hospital local time (TIME_ZONE) and can be filtered by location. It counts Poor submissions in two-hour slots over 28 complete days. The estimate for tomorrow takes the average count in each slot over the last four matching weekdays. It shows tied peaks and withholds the estimate when any matching day lacks feedback or they contain fewer than five Poor ratings combined. Counts reflect submission volume and may vary with footfall.

For each eligible completed cleaning visit, the comparison uses the nearest visitor rating strictly before and after completion, within two hours at the same location. It excludes visits missing either rating and pairs crossing another eligible completion. The latest two hours are excluded from completion eligibility. A rating between consecutive visits may inform both visits. The change is the after share of Poor ratings minus the before share in percentage points. This is descriptive and cannot establish causation.

## Version 1.6 · hospital and location comparisons

IT Managers can open /group/ to compare every hospital. Select Compare locations to switch the active hospital and keep the reporting period. Heads and managers have /compare/ for their assigned hospital only. Choose View queue to see open work for a location. Staff cannot open these aggregate reports or download them.

- Select 7, 14 or 28 complete calendar days in the configured time zone. The comparison uses the preceding period of equal length. Today's partial ratings are excluded.
- Poor share is the number of ratings routed to cleaning divided by all ratings. The group percentage uses all submissions, so larger hospitals contribute proportionately. Change is measured in percentage points. Empty periods show no comparison.
- Open now includes all unresolved requests across both queues regardless of the selected period. Overdue now checks the current resolution deadline directly, even when the alert worker has not yet run.
- CSV downloads include the reporting dates, counts, prior-period sample sizes and snapshot timestamp. Visitor comments and employee details are excluded.
- No new database migration is required from 1.5. Refresh collected static files and restart the Django application. The public demo starts a new fictional rating history for v1.6 with 56 complete days for its two sample hospitals. Demo unit names and account settings are retained.

## Version 1.7 · complaint patterns

Back up the database, keep your existing environment settings and run the following from the Django project directory. Restart the application after upgrading.

```bash
python manage.py migrate
python manage.py collectstatic --noinput
```

Migration 0008 adds an issue table. Existing ratings stay untagged. No QR reprints are needed.

Visitors choosing a cleaning or manager-review option may select any combination of seven reasons. Labels on the Django feedback page follow English, Malayalam or Hindi. Selecting a positive option discards reasons. Routing still follows the rating, so one visitor submission creates at most one request. Staff can filter requests by reason and managers can see the reasons during inspection. The feedback CSV includes one row per submission and a pipe-separated Reasons field.

Open Complaints as a manager, Head or IT Manager. This report covers the selected hospital and optionally one location. Its rolling 7, 14 and 28 day periods include the current day through the time of viewing. Change is the count difference against the preceding equal period. Reason percentages use all Poor and Average submissions as the denominator, including those with no reason. Percentages can sum to more than 100% because one submission may mention multiple reasons.

The recurrence list counts each location and reason combination with at least two submissions in the period. A repeat cleaning visit on one request does not add a new complaint. The linked queue shows matching open requests from all dates. This is a frequency report, not an assessment of cleaning staff performance.

The Pages demo uses English sample reasons. Existing browser data is retained. Use Reset demo from the IT Manager's hospital overview to replace that hospital's local demo feedback with newly tagged fictional examples.

## Version 1.8 · scheduled cleaning rounds

Open **Cleaning rounds** as an IT Manager, Head or Manager. Choose a location, optional staff member, weekdays and a start time. The default window is 30 minutes. A schedule creates future visits for up to 90 days within the coming year. Duplicate active starts at the same location reject the entire plan. Cancel one upcoming visit or the remaining series from a chosen date.

Staff can complete shared visits and their own assignments from the scheduled start. Managers can complete any visit at their hospital. Completion after the deadline counts as late. Unfinished visits become missed after a 24-hour grace period. Refresh the page for current status. No background job is required. Scheduled visits stay separate from QR complaints and their response metrics.

The 28-day history includes today. Django managers can download the filtered list as CSV. Django uses the configured time zone. The [interactive demo](https://maneeshnandan.github.io/CleanPulse/#rounds) uses browser time and local sample data.

For an existing 1.7 deployment, back up the database, run `python manage.py migrate` and `python manage.py collectstatic --noinput`, then restart the application.

## Version 1.9 · seven-day outlook and cleaning outcomes

Open [Insights](https://maneeshnandan.github.io/CleanPulse/?v=19#insights) as a manager, head or IT manager. Select a location or use the hospital total. Each two-hour slot shows the mean Poor count for that weekday across the last four complete weeks of data (28 complete days). A day needs feedback on all four matching dates and at least five Poor submissions in total. Colours compare times within each row. The darkest links include all tied peaks. These estimates reflect feedback volume and can vary with footfall.

Select a peak to open a single-day draft at the start of that slot. Check the location, time and assignment, then choose **Create visits** to save. An all-locations forecast requires an explicit location choice.

The overall before/after figure now includes completed scheduled rounds as well as complaint-related cleaning. The breakdown gives matched and eligible counts separately for each. Ratings crossing any other completion at the same location are excluded, including completions near the boundaries of the reporting window. A change in percentage points describes an association only.

Upgrading from 1.8 requires no database changes. Refresh static files with `python manage.py collectstatic --noinput` and restart Django.

## Version 2.0 · peak coverage

Open [Insights](https://maneeshnandan.github.io/CleanPulse/?v=20#insights) and scroll to **Peak coverage**. For each highlighted peak, this lists active locations that contributed at least one Poor rating in that slot on the four matching weekdays. Historical counts are location contributions to the selected forecast, not separate predictions for each location.

- **Unscheduled** means no active visit starts at the location during that two-hour slot. Use **Plan visit** to review a draft with the location, date and time filled in.
- **Shared only** means all matching rounds are in the shared queue.
- **Assigned** means at least one matching round has a named worker. Expand scheduled visits to see times and owners.

Each location counts once per peak. The start is inclusive and the end exclusive. A booking indicates a planned visit only. It does not guarantee continuous staffing or completion. After saving or cancelling a visit, use **Check peak coverage** to see the updated plan. Reapply a location filter if needed.

No migration is needed from 1.9. Collect static files and restart Django.

## Version 2.1 · cleaning checklists

IT Managers, Heads and Managers can open **Locations & QR** in Django and expand **Cleaning checklist** for a location. Enter one task per line, up to 12 unique tasks of 100 characters each. Save an empty list to disable. Existing locations start empty. The [GitHub Pages demo](https://maneeshnandan.github.io/CleanPulse/?v=21) has a separate **Checklists** menu and sample tasks.

Open and future housekeeping requests and scheduled rounds require confirmation of every current task before completion. Refresh if the list changes during work. Manager-only reviews are exempt. Repeat visits require fresh confirmation. Confirmations describe what the person completing the visit reported. Managers can review the original task text in inspections, round history and the scheduled rounds CSV.

To upgrade from 2.0, back up the database, run `python manage.py migrate` and `python manage.py collectstatic --noinput`, then restart Django.

## Version 2.2 · scheduled round inspections

Open **Cleaning rounds → Awaiting inspection** as a Manager, Head or IT Manager. The queue includes all completed rounds without a decision in the selected hospital, oldest first in Django. This includes earlier completions after upgrading. Use **Show all visits** if My assignments is active.

Review the completion time, notes and confirmed tasks. Approve the visit or enter a reason of up to 200 characters and request repeat cleaning. Decisions are final. A repeat creates one linked visit immediately in the shared staff queue with the original time allowance. Staff see the reason and confirm the current checklist again. A repeat is independent of the original recurring schedule. It requires its own inspection after completion.

The 28-day history shows the reviewer, decision time, notes and visit references. The Django CSV includes inspection and follow-up fields. The public demo uses sample data and browser storage.

Back up the database before upgrading from 2.1. Run `python manage.py migrate` and `python manage.py collectstatic --noinput`, then restart the Django service.

## Version 2.3 · inspection report

Open the [inspection report](https://maneeshnandan.github.io/CleanPulse/?v=23#outcomes) as IT Manager, Head or Manager. Select a rolling 7, 14 or 28 days and choose complaint cleaning, scheduled rounds or both. The default is 14 days. Results and CSV are scoped to the selected hospital.

The first visit pass rate divides approved original visits by reviewed original visits completed in the period. Follow-ups count towards reviewed visits and repeat decisions but never change the original result. A dash means there are no reviewed first visits. Each request for repeat cleaning counts once, including a repeat requested on a follow-up.

The waiting count and oldest wait include all pending inspections, even those completed before the selected period. Locations with pending inspections appear first. Use the queue links to review work. CSV contains aggregate location figures without staff names or visitor comments.

No migration is needed from 2.2. Collect static files and restart Django.

## Version 2.4 · inspection deadlines

Open the [inspection report](https://maneeshnandan.github.io/CleanPulse/?v=24#outcomes) and select **Change review target**. Managers, Heads and IT Managers can set 1–1440 minutes for the selected hospital. The default is 60 minutes. This is separate from the cleaning deadline.

The inspection clock starts at completion. The current target applies to all pending and future inspections. Refresh the report to recalculate overdue status. The queue covers all dates, follows the visit type filter and lists oldest completions first. Use **Overdue only** and **Review visit** to go to the selected work. The demo places the selected visit first. The location table and CSV include overdue counts. This feature does not send reminders.

Back up the database before upgrading from 2.3. Run `python manage.py migrate` and `python manage.py collectstatic --noinput`, then restart Django.

## Version 2.5 · overdue inspection reminders

Hospital management screens display one combined reminder for overdue complaint visits and scheduled rounds. Counts refresh every minute while visible. Open **Review overdue visits** for the queue. The group overview and the inspection report itself omit the banner. The demo shows simulated reminders only.

Back up the database, run `python manage.py migrate` and `python manage.py collectstatic --noinput`, then restart Django.

### Optional daily email

Configure SMTP and PUBLIC_BASE_URL as described above. Set ALERT_EMAIL=1 and INSPECTION_DIGEST=1 in the environment used by the command. Run `python manage.py inspection_digest --dry-run` to see overdue totals and eligible account counts without sending or reserving deliveries. Schedule the command separately from process_alerts. Example for 9 AM server time, adjusting paths for your installation:

```cron
0 9 * * * cd /srv/cleanpulse && /srv/cleanpulse/.venv/bin/python manage.py inspection_digest
```

Each run checks current deadlines. Active managers and heads with email addresses receive their hospital summary. Active IT superusers receive a separate summary for each affected hospital. No email is sent for empty queues. Messages contain hospital name, counts, target and a report link, without photos, comments or employee details.

The database reserves one attempt per account, hospital and Django local day before SMTP submission. A failed or interrupted attempt is not retried automatically that day. Monitor command errors and check ReviewDigest records with a blank accepted timestamp against SMTP logs. Acceptance does not guarantee inbox delivery.

## Version 2.6 · inspection email log

Sign in as IT Manager and open **Inspection emails** or use the link in Alerts. Select the hospital, then filter by status and the last 7 or 30 calendar days, including today. Counts cover the selected period across all statuses. The demo uses fictional sample records.

- **Accepted** means the mail backend returned success. This does not confirm inbox delivery.
- **Failed** indicates a rejection or a zero send count.
- **Sending** indicates a reserved attempt without an outcome for up to five minutes.
- **Uncertain** includes interrupted connections and attempts without an outcome after five minutes. Check mail server logs before considering another send.

New records store the destination address, subject and message body as submitted to the mail backend. Errors show the exception class and available SMTP status code. Older records show the account name and cannot reconstruct the original message. The log contains attempted deliveries only. A skipped or unscheduled job does not create a record. No automatic resend is introduced.

Back up the database and run `python manage.py migrate` before restarting Django and the digest job. Retain access restrictions and include message records in the hospital's retention policy.

## Version 2.7 · shift handover

Open **Shift handover** as staff or management. The selected hospital’s board shows unfinished housekeeping requests and rounds currently eligible for completion, including overdue work within the 24-hour grace period. Manager-only reviews, upcoming rounds and missed rounds stay in their respective queues. Refresh to update the list.

Post a team note of up to 400 characters describing the location and next action. Never include patient or personal information. Notes are visible to the hospital housekeeping team. One colleague other than the author can acknowledge receipt. The Acknowledged tab shows who received it and when. Receipt does not transfer assignments or complete work. Notes are retained until removed through database administration. Include them in your retention policy.

The [demo](https://maneeshnandan.github.io/CleanPulse/?v=27#handover) stores fictional notes locally. Sign out and select another role in the same browser and hospital to try receipt.

Back up the database and run `python manage.py migrate` and `python manage.py collectstatic --noinput` before restarting Django.

## Version 2.8 · shift transfers

Open [Shift handover](https://maneeshnandan.github.io/CleanPulse/?v=28#handover) as a Manager, Head or IT Manager. Under **Unfinished work**, choose **Transfer request**, select an active housekeeping employee at the same hospital and enter a reason (up to 150 characters). Keep personal information out of the reason. The employee list is hospital-wide, so confirm availability before transferring.

New and in-progress housekeeping requests keep their status, start time, escalation and deadline. The new worker receives an in-app alert in Django. Email follows existing alert settings. Request history records the manager, time, previous and incoming owners and reason. Staff can only complete their own active requests. Scheduled rounds and manager reviews are outside the transfer workflow. Acknowledging a team note still has no effect on ownership.

The browser demo supports two built-in staff accounts for testing transfers. Use the same browser and hospital when changing roles. The demo does not send email.

No database migration is needed from 2.7. Collect static files and restart Django.

## Version 2.9 · round transfers

Managers, Heads and IT Managers can open **Cleaning rounds** and select **Transfer round** for an upcoming, due or overdue visit. Due and overdue rounds are also available on **Shift handover**. Choose an active housekeeping worker from this hospital and enter a reason of up to 150 characters. Check availability before transferring. The list includes staff outside the current shift.

The transfer updates only the selected visit. It preserves the scheduled time, deadline, instructions and location checklist. The new owner sees the visit in **My assignments**. This release does not send a separate notification for transferred rounds. Other staff cannot complete that assigned visit. Managers retain completion access.

Transfer history shows the manager, previous and new assignments, timestamp and reason. The Django round CSV includes that history. Do not include patient or personal details in reasons.

Back up the database, run `python manage.py migrate` and restart Django. The [demo](https://maneeshnandan.github.io/CleanPulse/?v=29#rounds) uses fictional browser-local accounts and visits.

## Version 3.0 · round transfer notifications

Open **Cleaning rounds → Awaiting receipt**. Staff see transfers awaiting their own acknowledgement. Managers, Heads and IT Managers see the selected hospital's pending transfers. A dashboard banner refreshes every minute on visible hospital workspaces. These are in-app notifications only.

Only the latest assigned recipient can acknowledge. Receipt is optional and does not complete the visit or change its deadline. Reassignment, cancellation, completion and missed visits remove the old reminder. Transfer history records the receipt time, also included in the Django rounds CSV. Earlier transfers remain in history without new notifications because they did not store a recipient account ID.

To test the [public demo](https://maneeshnandan.github.io/CleanPulse/?v=30#rounds), transfer a round to ST002 as Manager, sign out and choose Staff and ST002 at the same hospital in the same browser. Select Review transfers, then Acknowledge transfer.

Back up the database, run `python manage.py migrate` and `python manage.py collectstatic --noinput`, then restart Django.

## Version 3.1 · transfer acknowledgement deadlines

Open [Cleaning rounds](https://maneeshnandan.github.io/CleanPulse/?v=31#rounds) and expand **Transfer receipt target**. IT Managers, Heads and Managers can choose 1–1440 minutes for the selected hospital. The default is 15 minutes from the most recent transfer, including future rounds. Changes immediately apply to pending and future transfers. The cleaning deadline stays unchanged.

**Overdue receipts** lists late acknowledgements still outstanding, oldest transfer first. Staff see their own queue. Managers see the hospital queue and can transfer the visit again if needed. A new transfer restarts the acknowledgement clock. The reminder banner refreshes every minute. Refresh the queue to update individual waiting times. Django CSV includes the receipt deadline, waiting minutes and overdue flag for pending transfers. No automatic reassignment or email escalation is enabled.

Back up the database, run `python manage.py migrate` and `python manage.py collectstatic --noinput`, then restart Django.

## Version 3.2 · escalation matrix

Open [Escalations](https://maneeshnandan.github.io/CleanPulse/?v=32#escalations) as IT Manager, select a hospital and expand **Configure escalation**. Existing hospitals keep the single management broadcast by default. Enabling staged escalation replaces that broadcast for newly overdue visits. Managers and Heads can view the rules and history. The public demo simulates the highest level due using the current settings and fictional requests.

| Level | Recipient | Default time |
| --- | --- | --- |
| L1 | Hospital managers | Resolution deadline |
| L2 | Hospital housekeeping heads | 30 minutes past deadline |
| L3 | Group IT superusers | 90 minutes past deadline |

Delays are measured from the original resolution deadline for the current visit. Choose increasing offsets from 1 to 1440 minutes. The same rules cover both queues. When a level has no eligible account, the active management group receives a fallback alert. No recipient is possible if the whole group is inactive. An escalation records the in-app recipients. See Alerts for optional email status.

Run `python manage.py process_alerts` every minute for unattended checks and configured email delivery. Dashboard and request actions also check deadlines. A delayed check can trigger multiple levels together. Edits affect outstanding levels on open visits. Disabling staged mode stops further levels on already escalated visits. A prior broadcast is never repeated. Resolution ends escalation and a repeat cleaning cycle starts fresh. This feature does not reassign work.

Back up the database, run `python manage.py migrate` and restart Django and any alert workers.

## Version 3.3 · automatic reassignment

IT Managers can open [Escalations](https://maneeshnandan.github.io/CleanPulse/?v=33#escalations) to enable reassignment separately for each hospital. It starts disabled. The default waiting time is 10 minutes, configurable from 1 to 1440 minutes. Enabling it also affects existing unstarted housekeeping requests. Starting work removes a request from consideration. A manual assignment, transfer or delegation restarts the wait if the automatic check has not yet handled this visit.

Schedule `python manage.py process_alerts` every minute for unattended operation and optional email. The existing `check_deadlines` command also runs the reassignment check. Dashboard refresh alone does not run the Django reassignment worker.

The worker checks oldest eligible requests first. It prefers a different worker covering the location, then another active staff member on shift at an active location in the same hospital. Workers with open cleaning requests are excluded. Version 3.4 also checks scheduled rounds. If no backup qualifies, work is available in the shared queue and management gets a notice. Review shift coverage before enabling hospital-wide reassignment.

Each visit receives at most one automatic decision. The original deadline is unchanged. A repeat cleaning cycle is eligible again. Request history and Escalations record the outcome and recipients. The browser demo uses two fictional workers, checks on navigation or refresh and sends no messages.

Back up the database, run `python manage.py migrate` and restart Django and the alert workers.

## Version 3.4 · staff workload balancing

Open [Escalations](https://maneeshnandan.github.io/CleanPulse/?v=34#escalations) as a Manager, Head or IT Manager to review current shift coverage, open cleaning requests, blocking rounds and recent completions. Refresh for a new snapshot. The demo simulates two workers.

When automatic reassignment is enabled, the worker excludes the outgoing employee and anyone with open cleaning requests or assigned rounds currently due, overdue within the 24-hour grace period, or starting within the configured buffer. IT Managers can set the buffer separately for each hospital from 0 to 120 minutes. The default is 15 minutes. Zero still blocks due and overdue rounds.

Among eligible workers, the same location takes priority. Within a coverage group, the lowest count of resolved cleaning requests currently marked done (by assignee) plus completed scheduled rounds (by cleaner) in the preceding eight hours wins. Remaining ties use the lowest employee account ID. The count does not measure effort, hours worked or performance. Shared rounds do not block a specific employee. This affects automatic backups only. Initial routing and manual transfers stay unchanged.

Back up the database, run `python manage.py migrate`, then restart Django and any alert workers.

## 3.5 · Optional WhatsApp gateway

Run `python manage.py migrate` before starting Django and its workers. Existing alerts stay disabled. In the demo, sign in as IT Manager and expand WhatsApp preview under Escalations.

To enable new request notifications, configure the web and worker environments with WA_GATEWAY (hospital HTTPS endpoint without query parameters), WA_TOKEN (bearer secret) and WA_USERS (comma-separated Django user IDs with recorded opt-in). Restart both after changes. Schedule `python manage.py process_whatsapp` every minute, independently of email. Each run claims up to 100 alerts and rechecks membership, opt-in and request eligibility.

The hospital must supply a gateway that maps user IDs to verified WhatsApp destinations, checks consent and uses its approved templates. It receives JSON POST fields user_id, hospital_id, request_id (UUID), reference, title and due_at (ISO timestamp). Deduplicate by Idempotency-Key per installation. No free-text comments or patient details are included.

Notification centre shows gateway status. HTTP 2xx means accepted by the gateway only. Redirects and 4xx are rejected. Timeout, worker interruption and 5xx require reconciliation with gateway logs before any manual resend. No automatic retries. Removing a user from WA_USERS skips their pending alerts on the next configured run. Disabling the gateway pauses the queue.

## 3.6 · Mobile alerts

The dashboard refreshes the Alerts badge every 15 seconds while visible. Open Alerts to enable background Web Push for the current login and hospital. Use HTTPS with a compatible browser. On iPhone, add the site to the Home Screen and launch it there. The public Pages demo only previews the generic notification.

1. Install requirements, run `python manage.py migrate` and `python manage.py collectstatic --noinput`. Keep Django database sessions enabled. Serve the worker at /cleanpulse-worker.js on the same origin.
2. Run `python manage.py create_push_key /absolute/private/directory/push.pem` once outside the web root. Save the two printed settings in .env, add PUSH_CONTACT as a mailto address for IT and restart Django. Keep the private file readable only by the service account. Push stays off without configuration.
3. Schedule a single non-overlapping `python manage.py process_push` job every minute. Allow outbound HTTPS to supported push services listed in feedback/mobile.py. Keep the WhatsApp and email jobs separate.
4. Enable alerts, submit new feedback from another browser and check the relevant signed-in device. Existing history is skipped. New unread actionable alerts are grouped per run. A successful submission advances the cursor. Temporary failures retry on later runs and expired endpoints are removed. A crash after submission can repeat a notification.
5. Sign-out deletes the server subscription via Django sessions. Switching hospitals requires enabling alerts for the new hospital. Delivery depends on network connectivity, browser permissions and device settings.

## 3.7 · Scheduled management reports

Run `python manage.py migrate`. Managers, heads and IT managers can open Reports for their selected hospital and subscribe their account email to any combination of daily, weekly and monthly summaries. Clear the selections to stop. Changing the account email pauses delivery until the user saves again.

Configure SMTP and ALERT_EMAIL=1 as for request alerts. Run `python manage.py management_reports` to preview pending reports without sending. Schedule `python manage.py management_reports --send` once daily, for example at 07:00 in the application time zone. The first run includes the latest completed period for each subscription. Subsequent runs send each period once. Missed older periods are not backfilled. Weeks start Monday. Monthly periods follow calendar months.

The peak hour is the earliest hour tied for the most poor ratings. Resolutions count events during the period regardless of the original request date. Reports exclude visitor text. The last 12 delivery records include the original report. Accepted means SMTP acceptance only. Check server logs for failed, uncertain or interrupted sends before manual follow-up. These records block automatic resends.

The Pages demo uses browser-local dates and sample ratings. It stores schedule preferences locally and sends no email.

## 3.8 · Preventive cleaning

Open Prevention as a manager, head or IT manager. The planner ranks the next seven days by how often poor ratings recurred at a location on matching weekdays in the previous 28 complete local days. Each date with feedback counts once in the denominator. A two-hour window needs poor ratings on at least two dates and the weekday needs feedback on at least three dates. The earliest window wins a tie. This historical score does not estimate clinical risk or a calibrated probability.

Draft round opens the existing scheduler 30 minutes before the window, or at midnight for a midnight window. Review the draft and save to create a visit. Overlapping non-cancelled rounds are flagged instead. No new database migration or external service is required. The Pages demo uses local sample history. Existing demo users may need to reset fictional data to see the new sample patterns.

## 3.9 · Staff scorecards

Managers, heads and IT managers can open Staff scorecards for the selected hospital. The rolling 7 and 30 day views cover active housekeeping staff. Each currently resolved staff request counts once under its latest assignee. Scheduled rounds count under the cleaner who finished them. On-time counts include the exact deadline. Median wait uses valid start times on completed requests and includes time spent waiting in the shared queue. Use these figures with shift length, assignment complexity and coverage in mind.

Balance work now suggests available on-shift staff for unstarted requests in deadline order. Shared work, off-shift assignments and workers with multiple commitments are considered. Local coverage takes priority, followed by fewer recent completions. Each available worker appears once. Review the request and save an assignment on the dashboard to make a change. No new migration is needed. Existing browser demos may lack employee names on old sample records.

## 4.0 · Executive command centre

Sign in as IT Manager and open Hospital group. Choose 7, 14 or 28 complete local days. Select any populated two-hour window to see location counts and poor rating shares. The default selection has the highest poor count. Darker cells reflect higher counts across the displayed grid. Zero indicates feedback without poor ratings and a dash indicates no ratings.

The benchmark is hospital poor share minus combined group poor share in percentage points. Each rating has equal weight. Check response volumes before interpreting differences. Open and overdue counts are live across all dates. The existing CSV exports the hospital summary. The public demo uses fictional data and browser local time. No new migration is required.

## 4.1 · Hospital appearance

Run `python manage.py migrate` and refresh static assets with `python manage.py collectstatic --noinput`. Existing hospitals start with CleanPulse branding and all three charts enabled.

As IT Manager select a hospital, open Appearance and choose a display name, symbol and accent colour. Save to apply the identity to the workspace and that hospital’s QR feedback and thank-you pages. The public demo stores settings in this browser. The shared sign-in screen, installation manifest and outgoing notifications retain CleanPulse branding.

Dashboard switches control cleanliness sentiment, feedback trend and areas needing attention for managers at the selected hospital. Alerts, queue controls, core metrics and the staff workload view remain available. Restore defaults resets appearance only. Public QR addresses and official hospital names remain unchanged.

## 4.2 · QR activity and branded posters

Run `python manage.py migrate`. Under Locations & QR, managers can pause and resume feedback independently of operational schedules. Existing QR links stay valid. New codes include ?src=qr. Counts reflect page loads, including refreshes and automated visits. Older codes and ordinary links count as direct. Language links are excluded. Activity is stored as daily counts per location without visitor identifiers. The demo stores pause settings and opens in each browser.

## 4.3 · Batch QR printing and activity exports

In Locations & QR, choose Print active posters for one branded poster per active, feedback-enabled location in the selected hospital. Check print preview before distributing. Activity CSV includes active, paused and inactive locations, dates, open counts, submissions and public form links for the selected 7 or 30 days including today. Visitor comments are excluded. The demo reports browser-local activity with fictional submissions. No further migration is needed after 4.2.

## 4.4 · Visit photo requirements and comparisons

Run `python manage.py migrate` and refresh collected static files. Managers can open Locations & QR → Visit photos to require both photos for housekeeping requests at selected locations. The default remains optional. Only enable in spaces where a photo can be taken safely. Keep people, screens and records out of frame. Photos remain in the Django database, so include them in hospital retention and backup planning.

The policy is captured on Start. Existing work and scheduled rounds are unaffected. Each repeat visit starts with the current location policy. Staff submit the before photo when starting and the after photo when resolving. Quality checks shows the two photos for that visit and a comparison slider. Required pairs need explicit confirmation to verify. A manager can request repeat cleaning with a reason without confirming the pair.

In the public demo use Checklists for the sample requirement and Inspections for an illustrated comparison. The demo does not upload or store real photos.

## 4.5 · Housekeeping inventory

Run `python manage.py migrate` and refresh collected static files. Inventory starts empty for each hospital. A manager, head or IT manager adds materials with their unit, opening balance and low-stock threshold. Use whole units such as rolls, bottles or millilitres.

Staff can record usage against a location or general use and request replenishment. Each item permits one pending request. Management confirms the full quantity only after physical receipt or declines the request. A request alone does not change stock. Refresh after a stale form warning. No external purchasing system is contacted.

Dashboard alerts count distinct materials at or below threshold or awaiting receipt. Inventory shows usage over the last seven days and the latest 30 ledger entries with time, operator and resulting balance. The Django database retains the full ledger. The public demo uses fictional stock stored locally in the browser.

## 4.6 · Housekeeping audits

Run `python manage.py migrate`. Under Audits, managers record the department and check each task at a selected location. Locations without a checklist use three basic checks. Failed audits require instructions and one staff owner. Staff submit corrective work for review. Managers can return it with a reason or verify it. The original results remain unchanged. The 30-day department score divides passed checks by all checks. CSV includes one row per check.

## 4.7 · Corrective action deadlines

Run `python manage.py migrate` before deploying. Managers can set a verification target of 1 to 720 hours for failed audits. The suggested default is 24 hours. Older audits have no retroactive deadline. The deadline runs until manager verification, including time awaiting review. The dashboard links to overdue actions. Staff see only their own assigned work.

Managers can reassign open work to another active staff member in the same hospital with a reason. The original deadline remains in force after a transfer or return. The 30-day CSV includes deadline, verification time, timing outcome and transfer history. The public demo stores sample actions in the browser.

## 4.8 · Recurring audits and compliance trends

Run `python manage.py migrate`. Managers can add daily, weekly or monthly schedules under Audits. Choose the location, department and first date. In-app reminders appear on the manager dashboard when a schedule is due. No email job is required or triggered. Select Start audit on the schedule to load the current location checklist. An ad hoc audit does not change a schedule.

Completion advances the due date to the next future occurrence, even when a finding needs corrective work. Missed periods are not backfilled. Monthly schedules keep their starting day and use the last day in shorter months. Pause hides reminders and resume restores the original due date. The CSV records the scheduled date alongside the actual submission time.

The trend compares all checks passed against all checks recorded in two consecutive 30-day periods. Missing data appears as a dash. IT managers see the comparison for all hospitals. Other managers see only their hospital. Staff retain access to their own corrective actions.

## 5.0 · Live housekeeping display

Sign in as a manager, head or IT manager and choose Live display. The screen refreshes every 15 seconds. It rotates through open requests and unfinished rounds starting within two hours, excluding rounds more than 24 hours overdue. Choose a 10, 20 or 30 second rotation. Pause stops rotation while refresh continues. The urgent view includes overdue items and deadlines within 10 minutes. The four headline counts always describe the full hospital feed.

The feed is read-only and limited to the current account and hospital. It displays location names, references, timing and status. Keep the device in a staff-only area with input controls secured because the browser is still signed into a management account. Exit returns to the dashboard. Loss of access or a failed refresh clears the queue. The GitHub Pages demo uses fictional browser-local records.

Refresh Django static assets with `python manage.py collectstatic --noinput`. There is no schema change from 4.8.

## 5.1 · Paired TV displays

Sign in as Manager, Head or IT Manager and open **TV devices**. Name a screen, select a hospital or location and generate a code. Open `/tv/` on the screen in a signed-out browser and enter the single-use code within 10 minutes. The TV receives a display-only session for up to 30 days. Managers can check last contact, change the location or revoke access. An online display checks for changes every 15 seconds.

On GitHub Pages, try pairing in two tabs of the same browser profile. This simulation uses browser storage. Separate physical devices require the Django deployment.

For Django upgrades from 5.0 run `python manage.py migrate` and `python manage.py collectstatic --noinput`, then restart the app. Use HTTPS and persistent database sessions.

## 5.2 · Screen health

Open **TV devices** and select **Needs attention** to find screens with no update in the last minute, inactive locations, expired registrations or paired sessions expiring within 24 hours. The Online count excludes screens with warnings. Pairing shows unused codes with time remaining. The visible page checks every 15 seconds. A missing update can also mean a hidden browser tab or a network interruption. Check the TV before replacing a registration.

Upgrade from 5.1 by collecting static assets and restarting Django. No migration is required.
