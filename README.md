# JobSpy Studio

A local Windows desktop workspace for finding and tracking opportunities in Morocco.
Double-click **Open JobSpy.cmd** to run this source checkout, or run `jobspy_desktop.py`
with the project virtual environment. The existing **Open JobSpy.lnk** shortcut opens the
installed copy; use the updated installer below to update that copy.

## Version 1.3.1 fix

- Bayt searches with **Internships** enabled no longer return zero results. Bayt rarely tags
  Moroccan postings as internships, so its contract-type filter is skipped and Studio's local
  internship and topic checks decide what appears in Search matches.

## Version 1.3.0 additions

- **Today** in the top bar opens a workspace-wide agenda, independent of search filters:
  overdue/due tasks, today's interviews, due job and company follow-ups, and deadlines within
  3 days. Open an action to edit it. **Mark done** completes a task or interview round, or clears
  its follow-up date. Deadlines and older tracker interviews open their tracker for review.
  Rejected/archived jobs and paused companies are excluded. Refresh to update the agenda.
- **Not relevant** in a job's Overview tab, or **Search relevance feedback** in Workspace tools,
  records a reason for hiding a posting: field, seniority, location or contract type. This affects
  Search matches, New / unread and new-job alerts; the posting stays in your library and tracking.
  To exclude similar future postings, enable the switch and review the exact phrase/value. A field
  preference matches whole phrases in titles; other preferences match the displayed experience,
  location or inferred contract category. No model is trained. Remove a feedback row to undo it.
  Feedback belongs to the loaded saved-search name and focus, or just the focus for an unsaved
  search. Different saved searches stay separate. Saving a new preset copies the current search's
  feedback if the new preset has none. Changing a focus starts a separate feedback scope.
- **Export application pack** in a job's Application tab or Workspace tools saves one ZIP containing
  the posting snapshot, notes, checklist, interview rounds, status history, tracking fields and all
  attached documents in their original bytes. `application.json` contains the full manifest;
  `posting.txt`, `notes.txt`, `checklist.json` and `interviews.json` are readable separately.
  Missing attachments are not generated from your profile. The latest captured description is
  used when available. Archives replace their destination only after a successful export and
  cannot overwrite the active database. Use a full backup, rather than a pack, to restore Studio.
- **Company watchlist** in Workspace tools, or **Watch company** in a job's Overview tab, stores
  employer websites, career pages, contacts, research notes, stage and next action. Optional
  follow-up dates appear in Today until cleared. Matching saved-job counts use exact company
  names with case/accent normalization. Opening a website is manual; pages are not monitored.
- **Skill-gap trends** in Workspace tools or a job's Skills tab ranks missing profile skills across
  all pages of the current filtered view. Select a skill to see example postings. Each posting
  counts once per skill; percentages use all postings in the view as the denominator. The panel
  also reports how many postings contain recognized skills. Add a CV or skills profile first.
  Keywords are not verified requirements or assessments of your abilities; postings with sparse
  descriptions can omit skills. Custom skill synonyms are included.

These tools support English and French. Company records and relevance preferences are included
in full backups. Version 1–4 workspaces upgrade to version 5 with a pre-upgrade safety backup.

## Version 1.2.0 additions

- **Application checklist**: open a job’s Application tab or Workspace tools to add, edit,
  complete or remove tasks with optional due dates. **Add starter checklist** creates CV,
  cover letter, recruiter and document tasks without duplicating existing starter tasks.
  Unfinished tasks due today or earlier use the existing daily reminder system. Completed
  tasks and tasks on rejected/archived jobs do not generate reminders.
- **Compare opportunities**: in Workspace tools, select 2–4 jobs from the entire library.
  Use Ctrl/Shift to select multiple rows. Compare salaries, work arrangement, experience,
  deadlines, application stages, skill overlap and your notes side by side. Scroll horizontally
  for all columns. Salaries retain their source currency and period without conversion.
- **Interview workspace**: in a job’s Application tab, save multiple rounds with local date/time,
  interviewer, contact, meeting location/link, preparation questions, notes, feedback and outcome.
  Scheduled rounds generate reminders today/tomorrow; cancelled rounds do not. Undated rounds
  are allowed for preparation. This does not send invitations or change application status.
- **English / Français**: switch language in the top bar. Labels, controls, instructions and
  messages change locally without an online translation service. The preference is saved.
  Your posting text, notes, CV, search queries and stored status values stay unchanged.
- **Save from browser**: the included Chrome/Edge extension captures the current posting for
  review before saving it to Studio. See the one-time pairing instructions below.

Checklist due dates and interview rounds are included in calendar exports, progress totals and
full backups. A round at the exact same time as the older tracker interview date is represented
once in reminders, calendar export and progress totals. Re-import calendar files to reflect edits;
calendar exports remain snapshots.

### Browser capture setup

1. Open **Workspace tools → Save from browser** in Studio. Enable capture and apply the settings.
2. In Chrome, open `chrome://extensions`; in Edge, open `edge://extensions`. Enable Developer
   mode, choose **Load unpacked**, and select the `browser-extension` folder shown by Studio.
   The installer includes this folder. You can also extract `release/JobSpyStudio-Capture-1.3.1.zip`.
3. Pin **JobSpy Studio Capture** to the toolbar. Copy Studio’s connection key into the extension’s
   connection settings, use the same port (default `52731`), and choose **Save and test connection**.
4. Browse to an http(s) job posting and click the extension. Review the title, company, location,
   description, job type and deadline, then choose **Save to Studio**. Selecting text on the page
   captures that text as the description. Fill in missing company/title fields before saving.

Studio must remain open with capture enabled. The extension uses temporary `activeTab` access,
reads the selected page when invoked, and communicates only with the paired loopback service.
No applications are submitted. Reset the connection key to disconnect paired extensions.
Disabling capture or closing Studio stops the listener. Restore disables capture and clears its
pairing key; pair again if needed. Jobs matching an existing URL preserve their application tracking,
checklist and interview records. The latest captured description is kept as a local snapshot even
if a later board refresh enriches the listing. Posting extraction varies by site; review the fields.

Extension development references: [Chrome activeTab](https://developer.chrome.com/docs/extensions/develop/concepts/activeTab),
[script injection](https://developer.chrome.com/docs/extensions/reference/api/scripting), and
[cross-origin requests](https://developer.chrome.com/docs/extensions/develop/concepts/network-requests).

## Version 1.1.2 improvements

- Refreshed workspace with a green navigation rail, a focused search bar, resizable results
  and details panes, and Overview, Application and Skills tabs. Open **Search settings** for
  locations, boards and saved searches, or **Workspace tools** for imports, exports, backups
  and background mode. Icons work offline and are included in the installer.
- Use **Ctrl+F** to find saved jobs, **Ctrl+Enter** to search, and **Ctrl+,** for search settings.
  The **Motion** switch immediately finishes active transitions when turned off.
- Search the application board by title, company, city, notes or recruiter. Search ignores
  case and accents; each column shows its matching and total counts while searching.
- Open **Status history** beside a job's application documents, or **History** on the board,
  to see recorded status changes in local time. Changes from older versions cannot be reconstructed.
- Corrected repeat deadline reminders, date rescheduling, and cross-board deduplication after
  a listing's title, company or location changes.
- Improved CSV and structured-data imports, Atom posting links, and URL handling. Listing
  checks keep recommended jobs and unrelated redirected pages from confirming the original posting.
- CSV, calendar, document and backup exports protect the active database and its working files.
  Exports replace their destination only after the entire file has been written successfully.
- Restore rejects malformed profile and search settings before replacing the workspace.

## Career workspace tools

The navigation rail and **Workspace tools** menu include:

- **Application board**: see every saved opportunity across Interested, Applied, Interview,
  Offer, Rejected and Archived. Select a card and use **Move to status** for a quick change.
  This board shows all jobs independently of search filters. Open a card to view its full title,
  tracking details or documents. Choosing Applied fills an empty application date.
- **Application documents**: select a job, then attach its exact CV or cover letter. PDF, DOCX,
  TXT and Markdown files up to 20 MB each are copied into the database. Later changes to the
  original file do not change the saved copy. **Save copy** exports an attachment; **Remove**
  removes only the stored copy. Full backups and restore include these documents.
- **Export calendar (current view)**: export interviews, follow-ups and deadlines as an `.ics`
  file for import into your calendar. It includes all pages of the filtered view and excludes
  rejected and archived jobs. Interviews use floating local time and a default duration of one
  hour; dates without times become all-day events. Calendar exports are snapshots: editing a
  date in Studio does not update an already imported calendar. Re-import behavior depends on
  the calendar app, even though event IDs are stable.
  Calendar files use the [iCalendar format](https://www.rfc-editor.org/rfc/rfc5545).
- **CV & skills profile**: use the Skills & synonyms tab to add skills missing from imported
  CV text or define synonyms (`Skill name = synonym; another synonym`). Custom aliases extend
  the built-in catalog. Matching ignores case and accents. The detail view explains the score
  and shows the matching phrases. Skills count equally; the percentage is keyword overlap,
  not a measure of proficiency or hiring likelihood.
- **Add a job manually**: enter title, company, optional location, URL, deadline and description.
  A URL is optional; matching URLs reuse existing jobs and preserve tracking. Choose Internship
  for stage opportunities. Search filters still apply after saving; the board always shows it.
- **Progress dashboard**: applications and interviews this week, upcoming interviews, follow-ups,
  stage totals and a recorded response rate. Weeks start Monday. Response rate counts tracked
  applications that reached Interview, Offer or Rejected, based on current status or recorded
  changes. Earlier changes cannot be reconstructed and unrecorded replies are not counted.

Version 1, 2, 3 and 4 workspaces upgrade automatically to version 5 with a pre-upgrade safety backup.
All existing jobs, notes, preferences and tracking are preserved. Status changes are recorded
from this version onward. Backups contain attached documents as well as CV text and contacts.

## Windows installer

The built installer is `release/JobSpyStudio-Setup-1.3.1.exe`. It installs for the current user,
creates a Start menu entry, offers a desktop shortcut and includes Python and dependencies.
The installed app stores data under `%LOCALAPPDATA%\JobSpy Studio\data`, separately from
program files. Uninstall disables its scheduled background task and preserves workspace data.
The source checkout continues to use this folder's `data` directory. To move your existing
workspace to the installed app, save a full backup here and restore it in the installed app.
Enable background mode separately in the installed copy after moving your data.

To rebuild on Windows x64 with Python 3.11 or later and Inno Setup installed:

```powershell
.\build_windows.ps1 -InnoCompiler 'C:\path\to\ISCC.exe'
```

The build script installs build dependencies, bundles the application with
[PyInstaller](https://pyinstaller.org/en/stable/usage.html), checks the packaged desktop against
temporary data, then compiles the per-user installer with
[Inno Setup](https://jrsoftware.org/is6help/topic_setup_privilegesrequired.htm).
Release executables are unsigned; Windows may show a publisher warning.

## Setup

Use Python 3.11 or newer with Tk support. From this folder in PowerShell:

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\pythonw.exe .\jobspy_desktop.py
```

Dependencies pin the existing JobSpy, Requests and Beautiful Soup versions. PDF CV import uses
`pypdf`; DOCX and text import work locally. Windows notifications use the built-in Windows
notification API through PowerShell; no separate notification package is needed.

## Search and filters

Select search terms, cities, boards and posting age. Separate search terms with `;`.
**Advanced filters** adds work arrangement, experience level, annual salary limits, excluded
keywords/phrases and company names, and an option to hide confirmed closed postings.
Filters affect the shortlist and new-job alerts; fetched jobs remain in the library.
Filters are saved with search presets.

**Search matches** (the default) and **New / unread** also check the posting against your
current search focus. Cybersecurity searches require evidence in the role title, required
skills or described responsibilities; an internship label or security company name alone
does not qualify. French cybersecurity labels and SOC, SIEM, pentesting and related security
roles are recognized. Commercial and sales roles are excluded from a general cybersecurity
focus unless explicitly requested. AI roles with actual cybersecurity duties can still match.
Queries such as `cybersecurity internships` and `cybersecurity interships` use the same topic
check. Multiple focuses separated with `;` are alternatives. Editing the focus refreshes the
shortlist locally; click **Search opportunities** to fetch new postings.

**Saved library** skips the search-focus check and preserves all fetched postings; internship
and advanced filters still apply. Favorites, tracked applications and reminder views remain
accessible independently of the focus. Unclear postings may be hidden from Search matches;
enable **Fetch full descriptions** on your next search to provide more evidence. The
unverified-internship toggle does not bypass topic relevance. New-job alerts use the same
topic check, and search summaries distinguish relevant new matches from all newly saved jobs.

Work mode and experience use source labels and keyword clues. Missing information appears
as **Unknown**. A false remote flag alone does not prove a job is on-site. Internship matching
still follows the internship and unverified-match toggles.

Salary filtering compares overlapping ranges in the selected currency. Monthly amounts are
multiplied by 12. No currency conversion or hourly-to-yearly estimate is made. Missing salary,
hourly/daily/weekly pay and other currencies count as unknown. Turn off **Include salaries that
cannot be compared** for strict filtering. Salaries display in their original units.

## Applications and reminders

Select a job and choose **Track / notes**. Save status, favorite, notes, application date,
recruiter name/contact, interview date/time and follow-up date. Applied status fills an empty
application date with today. Dates use `YYYY-MM-DD`; interviews use `YYYY-MM-DD HH:MM`
in the computer's local time. The view menu includes follow-ups due and upcoming interviews.

Notifications remind you of deadlines within 3 days, interviews today/tomorrow, and follow-ups
due or overdue. Each reminder is delivered at most once per local day; changing its date resets
it. Archived and rejected applications are excluded. Clear completed follow-up dates to stop
their reminders. CSV export includes the new tracking and verification fields.

## Background searches and notifications

Save a search with an interval of at least 1 hour, then open **Background & notifications** and
choose **Enable background mode**. This registers a task for the current Windows user and starts
it immediately. The task checks every 5 minutes and at sign-in. It works with Studio closed,
while the user is signed in and the computer is awake. Internet is required for searches and
verification. It does not wake the computer. Missed searches run once when next available.

An OS file lock and atomic schedule claims prevent overlapping searches. Logs and history
include failures; failed source tasks remain available through **Retry failed sources**.
Windows notification/Focus settings can suppress toast display. If native delivery fails while
Studio is open, Studio shows a local alert. Disable background mode to stop and remove this
project's scheduled task. The dialog shows the last run and offers a test notification and
automatic listing-check toggle.

```powershell
& .\.venv\Scripts\python.exe .\jobspy_background.py --enable
& .\.venv\Scripts\python.exe .\jobspy_background.py --status
& .\.venv\Scripts\python.exe .\jobspy_background.py --disable
```

## Listing checks and deadlines

Use **Check posting** for a selected job, or **Check visible postings (25)** for the first 25
jobs in the current filtered/sorted view. Checks are paced and stop on HTTP 403/429 responses.
Background mode optionally checks up to 5 listings per run after 7 days without verification.

Each listing shows **Open**, **Closed** or **Unknown**, last check time and a reason. A 404/410,
explicit closure message or matching structured posting with a past `validThrough` date confirms
closure. Blocks, CAPTCHA pages, failures, generic redirects and unverifiable content remain
unknown. Open means matching structured posting data was found; review the original before
applying. Source deadlines are extracted during import or verification. Manually entered dates
take precedence over source updates.

RSS/Atom and pages containing JobPosting JSON-LD can be imported under **Sources & imports**.
JSON-LD imports retain deadlines, remote labels and base salary fields. Other pages can be
imported using CSV. Board coverage varies; sources may block requests or return no results.

## Backup and restore

**Backup & restore** saves the entire SQLite workspace: jobs and URL aliases, tracking, notes,
CV text, settings, saved searches, history and reminders. This is more complete than CSV export.
Automatic snapshots live under `data/backups`; the latest 7 daily snapshots from days of use
are retained. Copy backups to a separate drive for protection against disk loss.

Restore validates the database, shows the number of jobs for confirmation, and creates a
`pre-restore-...sqlite3` safety copy first. It replaces the workspace rather than merging it.
Finish active operations before restoring. Backups contain CV text and contact details.
Restoring background preferences does not register a Windows task on another computer;
enable background mode there separately.

The database is `data/studio.sqlite3`. Version 1 databases migrate automatically, preserving notes
and manually entered deadlines. Original CSV files remain untouched. Logs rotate in `data/studio.log`.

## Verification

Tests use temporary databases and mocked responses without live board requests:

```powershell
& .\.venv\Scripts\python.exe -m unittest discover -s tests -v
& .\.venv\Scripts\python.exe .\tests\smoke_ui.py
& .\.venv\Scripts\python.exe .\tests\smoke_ui.py --preview
node --test tests/extension.test.cjs
```

Tests cover deduplication, tracking preservation, migration, backup/restore, reminders, locking,
filters, imports, availability, cancellation, retries, cooldowns and background scheduling.
Regression tests also check malformed backup settings, source redirects, URL edge cases,
rescheduled reminders, and export protection. The Tk smoke check exercises navigation counts, search settings, window resizing, reduced motion,
board search, status history, export dialogs and other workflows using temporary sample data.
Desktop checks fail on Tk callback errors; the packaged check also loads every bundled icon.

References: [Windows Task Scheduler](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/schtasks-create)
and [JobPosting structured data](https://developers.google.com/search/docs/appearance/structured-data/job-posting).

The extension tests use offline DOM/browser API fixtures. Browser installation and pairing are manual;
use the extension connection test after setup. No live job-site requests are needed by the test suites.

Productivity regression tests cover agenda completion, relevance scope and undo, alert filtering,
company validation, application-pack integrity and filename safety, skill trends, and version 4 upgrades.
The desktop smoke check exercises these workflows in both languages using temporary data.
