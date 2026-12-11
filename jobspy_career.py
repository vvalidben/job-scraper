"""Application documents, manual entries, skill evidence, calendar and progress."""
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import hashlib
import re
import uuid
from urllib.parse import quote

from jobspy_exports import export_stream
from jobspy_planning import PlanningStore
from jobspy_productivity import ProductivityStore

DOCUMENT_TYPES = ('CV', 'Cover letter', 'Other')
DOCUMENT_EXTENSIONS = {'.pdf', '.docx', '.txt', '.md'}
MAX_DOCUMENT_BYTES = 20 * 1024 * 1024


def skill_catalog(custom=None):
    from jobspy_services import SKILLS, normalize
    catalog = {name: list(aliases) for name, aliases in SKILLS.items()}
    names = {normalize(name): name for name in catalog}
    for name, aliases in (custom or {}).items():
        label = names.get(normalize(name), name.strip())
        if not label or len(label) > 80 or not isinstance(aliases, (list, tuple)):
            raise ValueError('Use a skill name and a list of synonyms.')
        if len(aliases) > 30 or any(not isinstance(a, str) or not a.strip() or len(a) > 100 for a in aliases):
            raise ValueError('Use up to 30 nonempty synonyms per skill, each at most 100 characters.')
        catalog.setdefault(label, []).extend(aliases)
        names[normalize(label)] = label
    return {name: sorted({normalize(name), *(normalize(a) for a in aliases)})
            for name, aliases in catalog.items()}


def skill_evidence(text, custom=None):
    from jobspy_services import normalize
    normalized = normalize(text)
    return {name: found for name, aliases in skill_catalog(custom).items()
            if (found := [a for a in aliases if re.search(r'(?<!\w)' + re.escape(a) + r'(?!\w)', normalized)])}


def detailed_match(job, profile, custom=None, extra_skills=()):
    from jobspy_services import clean
    catalog = {name: list(aliases) for name, aliases in (custom or {}).items()}
    for name in extra_skills:
        catalog.setdefault(name, [])
    mentioned = skill_evidence(' '.join(clean(job.get(k)) for k in ('title', 'description', 'skills')), catalog)
    evidence = skill_evidence(profile + '\n' + '\n'.join(extra_skills), catalog)
    shared = sorted(set(mentioned) & set(evidence))
    missing = sorted(set(mentioned) - set(evidence))
    score = round(100 * len(shared) / len(mentioned)) if mentioned and (profile.strip() or extra_skills) else None
    explanation = (f'{len(shared)} of {len(mentioned)} recognized listing skills appear in your CV or added skills. '
                   'Each skill counts equally. Keyword overlap does not measure proficiency, eligibility or hiring likelihood.')
    return dict(score=score, matched=shared, missing=missing, mentioned=sorted(mentioned),
                job_evidence=mentioned, profile_evidence=evidence, explanation=explanation)


def parse_synonyms(text):
    result = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        name, separator, aliases = line.partition('=')
        if not separator or not name.strip():
            raise ValueError('Use one line per skill: Skill name = synonym; another synonym')
        values = [v.strip() for v in aliases.split(';') if v.strip()]
        result.setdefault(name.strip(), []).extend(values)
    skill_catalog(result)
    if len(result) > 200:
        raise ValueError('Use at most 200 custom skills.')
    return result


class CareerStore(PlanningStore, ProductivityStore):
    def init_career(self, db):
        self.init_planning(db)
        self.init_productivity(db)
        db.executescript('''
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY, job_key TEXT NOT NULL, kind TEXT NOT NULL,
                filename TEXT NOT NULL, added_at TEXT NOT NULL, sha256 TEXT NOT NULL, content BLOB NOT NULL);
            CREATE INDEX IF NOT EXISTS documents_job ON documents(job_key);
            CREATE TABLE IF NOT EXISTS status_events (
                id INTEGER PRIMARY KEY, job_key TEXT NOT NULL, old_status TEXT,
                new_status TEXT NOT NULL, changed_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS status_events_job ON status_events(job_key);
        ''')

    def add_document(self, key, path, kind='CV'):
        path = Path(path)
        if kind not in DOCUMENT_TYPES or path.suffix.lower() not in DOCUMENT_EXTENSIONS:
            raise ValueError('Choose a PDF, DOCX, TXT or Markdown document and a valid document type.')
        if path.stat().st_size > MAX_DOCUMENT_BYTES:
            raise ValueError('Choose a document smaller than 20 MB.')
        with path.open('rb') as stream:
            content = stream.read(MAX_DOCUMENT_BYTES + 1)
        if not content or len(content) > MAX_DOCUMENT_BYTES:
            raise ValueError('Document must be nonempty and no larger than 20 MB.')
        identifier = uuid.uuid4().hex
        with self.connect() as db:
            if not db.execute('SELECT 1 FROM jobs WHERE key=?', (key,)).fetchone():
                raise ValueError('Job no longer exists.')
            db.execute('INSERT INTO documents VALUES (?,?,?,?,?,?,?)',
                       (identifier, key, kind, path.name, datetime.now(timezone.utc).isoformat(),
                        hashlib.sha256(content).hexdigest(), content))
        return identifier

    def documents(self, key):
        with self.connect() as db:
            return [dict(r) for r in db.execute('''SELECT id,job_key,kind,filename,added_at,sha256,
                length(content) AS size FROM documents WHERE job_key=? ORDER BY added_at DESC''', (key,))]

    def export_document(self, identifier, destination):
        with self.connect() as db:
            row = db.execute('SELECT content,sha256 FROM documents WHERE id=?', (identifier,)).fetchone()
        if not row:
            raise ValueError('Document no longer exists.')
        if hashlib.sha256(row['content']).hexdigest() != row['sha256']:
            raise ValueError('Document failed its integrity check.')
        destination = Path(destination)
        with export_stream(destination, self.path, binary=True) as stream:
            stream.write(row['content'])
        return destination

    def remove_document(self, identifier):
        with self.connect() as db:
            db.execute('DELETE FROM documents WHERE id=?', (identifier,))

    def status_history(self, key):
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT * FROM status_events WHERE job_key=? ORDER BY id', (key,))]

    def add_manual_job(self, title, company, location='', url='', deadline='', description='', job_type=''):
        from jobspy_services import canonical_url
        from jobspy_features import iso_date
        title, company, location, url, deadline = [v.strip() for v in (title, company, location, url, deadline)]
        if not title or not company:
            raise ValueError('Enter a job title and company.')
        if url and not canonical_url(url):
            raise ValueError('Use a complete http:// or https:// posting URL, or leave it empty.')
        if deadline and iso_date(deadline) != deadline:
            raise ValueError('Use YYYY-MM-DD for the deadline.')
        identifier = uuid.uuid4().hex
        self.upsert([dict(title=title, company=company, location=location, job_url=url,
                         site='manual', manual_id=identifier, description=description.strip(),
                         date_posted=date.today().isoformat(), job_type=job_type)])
        job = next((j for j in self.jobs() if j.get('manual_id') == identifier), None)
        if not job:
            raise ValueError('Could not save the manual entry.')
        if deadline:
            self.annotate(job['_key'], deadline=deadline, deadline_origin='manual')
        return job['_key']

    def progress(self, today=None):
        today = today or date.today()
        monday = (today - timedelta(days=today.weekday())).isoformat()
        stamp = today.isoformat()
        jobs = self.jobs()
        statuses = Counter(j['_status'] for j in jobs)
        with self.connect() as db:
            response_keys = {r[0] for r in db.execute("SELECT DISTINCT job_key FROM status_events WHERE new_status IN ('Interview','Offer','Rejected')")}
        applications = [j for j in jobs if j['_applied_on'] or j['_status'] in ('Applied', 'Interview', 'Offer', 'Rejected') or j['_key'] in response_keys]
        responded = sum(j['_status'] in ('Interview', 'Offer', 'Rejected') or j['_key'] in response_keys for j in applications)
        active = [j for j in jobs if j['_status'] not in ('Rejected', 'Archived')]
        rounds = self.interviews()
        represented_rounds = {(r['job_key'], r['scheduled_at']) for r in rounds if r['scheduled_at']}
        interview_dates = {(j['_key'], j['_interview_at']) for j in jobs if j['_interview_at'] and (j['_key'], j['_interview_at']) not in represented_rounds}
        interview_dates.update((r['job_key'], r['scheduled_at']) for r in rounds if r['scheduled_at'] and r['outcome'] != 'Cancelled')
        active_keys = {j['_key'] for j in active}
        upcoming_dates = {(j['_key'], j['_interview_at']) for j in active if j['_interview_at'] and (j['_key'], j['_interview_at']) not in represented_rounds}
        upcoming_dates.update((r['job_key'], r['scheduled_at']) for r in rounds if r['scheduled_at'] and r['outcome'] == 'Scheduled' and r['job_key'] in active_keys)
        tasks = self.tasks()
        active_keys = {j['_key'] for j in active}
        return dict(tasks_due=sum(not t['completed'] and bool(t['due_on']) and t['due_on'] <= stamp and t['job_key'] in active_keys for t in tasks),
                    tasks_completed=sum(bool(t['completed']) for t in tasks), total=len(jobs), statuses=dict(statuses), applications=len(applications),
                    applications_week=sum(monday <= j['_applied_on'] <= stamp for j in applications),
                    interviews_week=sum(monday <= when[:10] <= stamp for _, when in interview_dates),
                    upcoming_interviews=sum(stamp <= when[:10] <= (today + timedelta(days=7)).isoformat() for _, when in upcoming_dates),
                    responses=responded, response_rate=round(100 * responded / len(applications)) if applications else None,
                    overdue_followups=sum(bool(j['_follow_up']) and j['_follow_up'] < stamp for j in active),
                    followups_due=sum(bool(j['_follow_up']) and j['_follow_up'] <= stamp for j in active))


def calendar_text(jobs, now=None, tasks=(), interviews=()):
    """RFC 5545: all-day follow-ups/deadlines and floating local interview times."""
    from jobspy_services import canonical_url
    now = now or datetime.now(timezone.utc)
    def escape(value):
        return str(value).replace('\\', '\\\\').replace('\r\n', '\n').replace('\r', '\n').replace('\n', '\\n').replace(';', '\\;').replace(',', '\\,')
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//JobSpy Studio//Career Workspace//EN', 'CALSCALE:GREGORIAN']
    count = 0
    tasks_by_job, interviews_by_job = {}, {}
    for task in tasks:
        tasks_by_job.setdefault(task['job_key'], []).append(task)
    for interview in interviews:
        interviews_by_job.setdefault(interview['job_key'], []).append(interview)
    for job in jobs:
        if job.get('_status') in ('Rejected', 'Archived'):
            continue
        events = [(kind, job.get(field, ''), label) for kind, field, label in (
            ('interview', '_interview_at', 'Interview'), ('followup', '_follow_up', 'Follow-up'), ('deadline', '_deadline', 'Application deadline'))]
        events += [('task-' + t['id'], t['due_on'], t['title']) for t in tasks_by_job.get(job.get('_key'), ()) if not t['completed']]
        represented = {r['scheduled_at'] for r in interviews_by_job.get(job.get('_key'), ()) if r['scheduled_at']}
        events = [(kind, value, label) for kind, value, label in events if kind != 'interview' or value not in represented]
        events += [('interview-' + r['id'], r['scheduled_at'], r['title']) for r in interviews_by_job.get(job.get('_key'), ())
                   if r['outcome'] != 'Cancelled']
        for kind, value, label in events:
            if not value:
                continue
            if kind.startswith('interview'):
                start = datetime.strptime(value, '%Y-%m-%d %H:%M')
                dates = [f'DTSTART:{start:%Y%m%dT%H%M%S}', f'DTEND:{start + timedelta(hours=1):%Y%m%dT%H%M%S}']
            else:
                start = date.fromisoformat(value)
                dates = [f'DTSTART;VALUE=DATE:{start:%Y%m%d}', f'DTEND;VALUE=DATE:{start + timedelta(days=1):%Y%m%d}']
            identity = job.get('_key') or hashlib.sha256(str(job).encode()).hexdigest()
            lines += ['BEGIN:VEVENT', f'UID:{identity}-{kind}@jobspy.local', f'DTSTAMP:{now:%Y%m%dT%H%M%SZ}',
                      *dates, f'SUMMARY:{escape(label + ": " + job["title"] + " - " + job.get("company", ""))}',
                      f'DESCRIPTION:{escape(job.get("_notes", ""))}', f'LOCATION:{escape(job.get("location", ""))}']
            url = canonical_url(job.get('job_url'))
            if url:
                lines.append('URL:' + quote(url, safe=":/?#[]@!$&'()*+,;=%"))
            lines.append('END:VEVENT')
            count += 1
    lines.append('END:VCALENDAR')
    folded = []
    for line in lines:
        chunk = ''
        for char in line:
            if len((chunk + char).encode('utf-8')) > 75:
                folded.append(chunk)
                chunk = ' '
            chunk += char
        folded.append(chunk)
    return '\r\n'.join(folded) + '\r\n', count
