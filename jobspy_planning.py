"""Local application tasks, interview rounds, and comparison data."""
from datetime import date, datetime, timedelta, timezone
import uuid

DEFAULT_TASKS = ('Tailor CV', 'Write cover letter', 'Contact recruiter', 'Prepare documents')
INTERVIEW_OUTCOMES = ('Scheduled', 'Completed', 'Cancelled')


def checked_text(value, label, maximum, required=False):
    if not isinstance(value, str) or len(value) > maximum or (required and not value.strip()):
        raise ValueError(f'{label}: enter {"1–" if required else "up to "}{maximum} characters.')
    return value.strip()


def checked_date(value, timed=False):
    value = checked_text(value, 'Date', 16 if timed else 10)
    if value:
        fmt = '%Y-%m-%d %H:%M' if timed else '%Y-%m-%d'
        try:
            parsed = datetime.strptime(value, fmt)
            if parsed.strftime(fmt) != value:
                raise ValueError()
        except ValueError:
            raise ValueError('Use YYYY-MM-DD HH:MM in local time.' if timed else 'Use YYYY-MM-DD for the due date.') from None
    return value


class PlanningStore:
    def init_planning(self, db):
        db.executescript("""
            CREATE TABLE IF NOT EXISTS application_tasks (
                id TEXT PRIMARY KEY, job_key TEXT NOT NULL, title TEXT NOT NULL,
                due_on TEXT NOT NULL DEFAULT '', completed INTEGER NOT NULL DEFAULT 0,
                reminder TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS application_tasks_job ON application_tasks(job_key);
            CREATE TABLE IF NOT EXISTS interview_rounds (
                id TEXT PRIMARY KEY, job_key TEXT NOT NULL, title TEXT NOT NULL,
                scheduled_at TEXT NOT NULL DEFAULT '', interviewer TEXT NOT NULL DEFAULT '',
                contact TEXT NOT NULL DEFAULT '', location TEXT NOT NULL DEFAULT '',
                questions TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', feedback TEXT NOT NULL DEFAULT '',
                outcome TEXT NOT NULL DEFAULT 'Scheduled', reminder TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS interview_rounds_job ON interview_rounds(job_key);
        """)

    @staticmethod
    def _job_exists(db, key):
        if not db.execute('SELECT 1 FROM jobs WHERE key=?', (key,)).fetchone():
            raise ValueError('Job no longer exists.')

    def tasks(self, key=None):
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT * FROM application_tasks' +
                (' WHERE job_key=?' if key is not None else '') +
                " ORDER BY completed, CASE WHEN due_on='' THEN '9999' ELSE due_on END, created_at, id",
                (key,) if key is not None else ())]

    def save_task(self, key, title, due_on='', completed=False, identifier=None):
        title = checked_text(title, 'Task title', 240, True)
        due_on = checked_date(due_on)
        if not isinstance(completed, bool):
            raise ValueError('Choose whether the task is complete.')
        stamp = datetime.now(timezone.utc).isoformat()
        with self.connect() as db:
            self._job_exists(db, key)
            old = db.execute('SELECT * FROM application_tasks WHERE id=? AND job_key=?', (identifier, key)).fetchone() if identifier else None
            if identifier and not old:
                raise ValueError('Task no longer exists.')
            identifier = identifier or uuid.uuid4().hex
            reminder = old['reminder'] if old and old['due_on'] == due_on and bool(old['completed']) == completed else ''
            db.execute('INSERT OR REPLACE INTO application_tasks VALUES (?,?,?,?,?,?,?,?)',
                (identifier, key, title, due_on, int(completed), reminder, old['created_at'] if old else stamp, stamp))
        return identifier

    def add_default_tasks(self, key):
        stamp = datetime.now(timezone.utc).isoformat()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._job_exists(db, key)
            existing = {r[0].casefold() for r in db.execute('SELECT title FROM application_tasks WHERE job_key=?', (key,))}
            for title in DEFAULT_TASKS:
                if title.casefold() not in existing:
                    db.execute('INSERT INTO application_tasks VALUES (?,?,?,?,?,?,?,?)',
                        (uuid.uuid4().hex, key, title, '', 0, '', stamp, stamp))

    def remove_task(self, key, identifier):
        with self.connect() as db:
            db.execute('DELETE FROM application_tasks WHERE id=? AND job_key=?', (identifier, key))

    def interviews(self, key=None):
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT * FROM interview_rounds' +
                (' WHERE job_key=?' if key is not None else '') +
                " ORDER BY CASE WHEN scheduled_at='' THEN '9999' ELSE scheduled_at END, created_at, id",
                (key,) if key is not None else ())]

    def save_interview(self, key, title, scheduled_at='', interviewer='', contact='', location='',
                       questions='', notes='', feedback='', outcome='Scheduled', identifier=None):
        values = dict(title=checked_text(title, 'Round title', 240, True), scheduled_at=checked_date(scheduled_at, True),
            interviewer=checked_text(interviewer, 'Interviewer', 500), contact=checked_text(contact, 'Contact', 1000),
            location=checked_text(location, 'Location', 2000), questions=checked_text(questions, 'Questions', 30000),
            notes=checked_text(notes, 'Notes', 30000), feedback=checked_text(feedback, 'Feedback', 30000))
        if outcome not in INTERVIEW_OUTCOMES:
            raise ValueError('Choose a valid interview outcome.')
        values['outcome'] = outcome
        stamp = datetime.now(timezone.utc).isoformat()
        with self.connect() as db:
            self._job_exists(db, key)
            old = db.execute('SELECT * FROM interview_rounds WHERE id=? AND job_key=?', (identifier, key)).fetchone() if identifier else None
            if identifier and not old:
                raise ValueError('Interview round no longer exists.')
            identifier = identifier or uuid.uuid4().hex
            reminder = old['reminder'] if old and old['scheduled_at'] == values['scheduled_at'] and old['outcome'] == outcome else ''
            db.execute('INSERT OR REPLACE INTO interview_rounds VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (identifier, key, *values.values(), reminder, old['created_at'] if old else stamp, stamp))
        return identifier

    def remove_interview(self, key, identifier):
        with self.connect() as db:
            db.execute('DELETE FROM interview_rounds WHERE id=? AND job_key=?', (identifier, key))

    def due_planning_reminders(self, today=None):
        today = today or date.today()
        stamp, tomorrow = today.isoformat(), (today + timedelta(days=1)).isoformat()
        jobs = {j['_key']: j for j in self.jobs() if j['_status'] not in ('Rejected', 'Archived')}
        reminders = []
        for task in self.tasks():
            if task['job_key'] in jobs and not task['completed'] and task['due_on'] and task['due_on'] <= stamp and task['reminder'] != stamp:
                reminders.append(('Application task due', jobs[task['job_key']], 'task', task))
        for interview in self.interviews():
            job = jobs.get(interview['job_key'])
            if (job and interview['outcome'] == 'Scheduled' and stamp <= interview['scheduled_at'][:10] <= tomorrow
                    and interview['reminder'] != stamp):
                reminders.append(('Interview coming up', job, 'interview', interview))
        return reminders

    def mark_planning_reminder(self, kind, record, today=None):
        table, field = ('application_tasks', 'due_on') if kind == 'task' else ('interview_rounds', 'scheduled_at')
        # Do not mark a record that was rescheduled while notification delivery was in progress.
        extra = ' AND completed=0' if kind == 'task' else " AND outcome='Scheduled'"
        with self.connect() as db:
            db.execute(f'UPDATE {table} SET reminder=? WHERE id=? AND {field}=?' + extra,
                ((today or date.today()).isoformat(), record['id'], record[field]))


def comparison_rows(jobs, match):
    from jobspy_features import work_mode, experience_level
    rows = []
    def row(label, values):
        rows.append((label, values))
    row('Job title', [j.get('title', '') for j in jobs])
    row('Company', [j.get('company', '') for j in jobs])
    row('Location', [j.get('location') or 'Not provided' for j in jobs])
    row('Work arrangement', [work_mode(j) for j in jobs])
    row('Experience', [experience_level(j) for j in jobs])
    row('Salary', [(' – '.join(str(j.get(k) or '?') for k in ('min_amount', 'max_amount')) + ' ' +
        j.get('currency', '') + ' / ' + (j.get('interval') or 'Unspecified')) if j.get('min_amount') or j.get('max_amount') else 'Not provided' for j in jobs])
    row('Application deadline', [j.get('_deadline') or 'Not provided' for j in jobs])
    row('Application status', [j.get('_status', 'Interested') for j in jobs])
    results = [match(j) for j in jobs]
    row('Skill overlap', [str(r['score']) + '%' if r['score'] is not None else 'Add your CV / skills' for r in results])
    row('Matching skills', [', '.join(r['matched']) or 'None identified' for r in results])
    row('Missing skills', [', '.join(r['missing']) or 'None identified' for r in results])
    row('Posting availability', [j.get('_availability', 'Unknown') for j in jobs])
    row('Your notes', [j.get('_notes') or 'No notes yet' for j in jobs])
    return rows
