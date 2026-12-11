"""Daily agenda, search feedback, employer watchlist, application packs and skill trends."""
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import re
import uuid
import zipfile

from jobspy_exports import export_stream
from jobspy_planning import checked_text, checked_date

FEEDBACK_REASONS = ('Wrong field', 'Wrong seniority', 'Wrong location', 'Wrong contract type')
REASON_FIELDS = dict(zip(FEEDBACK_REASONS, ('title', 'experience', 'location', 'job_type')))
COMPANY_STAGES = ('Researching', 'Interested', 'Contacted', 'Applied', 'Paused')


def feedback_scope(query, preset=''):
    from jobspy_services import normalize
    return hashlib.sha256(json.dumps([normalize(query), preset.strip()], ensure_ascii=False).encode()).hexdigest()


def contract_label(job):
    from jobspy_services import normalize, internship_evidence
    if internship_evidence(job):
        return 'Internship'
    text = normalize(job.get('job_type', ''))
    for label, expression in (('Part-time', r'part.?time|temps partiel'), ('Full-time', r'full.?time|temps plein'),
                               ('Contract', r'contract|contrat|freelance')):
        if re.search(expression, text):
            return label
    return 'Unknown'


def preference_value(job, field):
    from jobspy_features import experience_level
    return experience_level(job) if field == 'experience' else contract_label(job) if field == 'job_type' else str(job.get(field, ''))


def feedback_allows(job, rules):
    from jobspy_services import normalize
    for rule in rules:
        if rule['job_key'] == job.get('_key'):
            return False
        if rule['field'] != 'job' and rule['value']:
            text, phrase = normalize(preference_value(job, rule['field'])), normalize(rule['value'])
            if re.search(r'(?<!\w)' + re.escape(phrase) + r'(?!\w)', text):
                return False
    return True


class ProductivityStore:
    def init_productivity(self, db):
        db.executescript("""
            CREATE TABLE IF NOT EXISTS search_feedback (
                id TEXT PRIMARY KEY, scope TEXT NOT NULL, job_key TEXT NOT NULL,
                reason TEXT NOT NULL, field TEXT NOT NULL, value TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS search_feedback_scope ON search_feedback(scope);
            CREATE UNIQUE INDEX IF NOT EXISTS search_feedback_job ON search_feedback(scope,job_key);
            CREATE TABLE IF NOT EXISTS watched_companies (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, website TEXT NOT NULL DEFAULT '', careers_url TEXT NOT NULL DEFAULT '',
                contact TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', stage TEXT NOT NULL DEFAULT 'Researching',
                next_action TEXT NOT NULL DEFAULT '', follow_up TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        """)

    def feedback(self, query, preset=''):
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT * FROM search_feedback WHERE scope=? ORDER BY created_at,id', (feedback_scope(query, preset),))]

    def save_feedback(self, key, query, reason, value='', preset=''):
        from jobspy_services import normalize
        if reason not in FEEDBACK_REASONS:
            raise ValueError('Choose a feedback reason.')
        if not isinstance(query, str) or not query.strip():
            raise ValueError('Enter a search focus first.')
        value = checked_text(value, 'Excluded value', 300)
        field = REASON_FIELDS[reason] if value else 'job'
        scope = feedback_scope(query, preset)
        with self.connect() as db:
            self._job_exists(db, key)
            # One reason per job per search; editing feedback replaces the prior choice.
            old = db.execute('SELECT id FROM search_feedback WHERE scope=? AND job_key=?', (scope, key)).fetchone()
            identifier = old['id'] if old else uuid.uuid4().hex
            db.execute('DELETE FROM search_feedback WHERE scope=? AND job_key=?', (scope, key))
            db.execute('INSERT INTO search_feedback VALUES (?,?,?,?,?,?,?)',
                (identifier, scope, key, reason, field, normalize(value), datetime.now(timezone.utc).isoformat()))
        return identifier

    def remove_feedback(self, identifier, query, preset=''):
        with self.connect() as db:
            db.execute('DELETE FROM search_feedback WHERE id=? AND scope=?', (identifier, feedback_scope(query, preset)))

    def copy_feedback(self, db, query, source_preset, target_preset):
        source, target = feedback_scope(query, source_preset), feedback_scope(query, target_preset)
        if source == target or db.execute('SELECT 1 FROM search_feedback WHERE scope=?', (target,)).fetchone():
            return
        for row in db.execute('SELECT * FROM search_feedback WHERE scope=?', (source,)).fetchall():
            db.execute('INSERT INTO search_feedback VALUES (?,?,?,?,?,?,?)',
                (uuid.uuid4().hex, target, row['job_key'], row['reason'], row['field'], row['value'], row['created_at']))

    def companies(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT * FROM watched_companies ORDER BY name COLLATE NOCASE,id')]

    def save_company(self, name, website='', careers_url='', contact='', notes='', stage='Researching', next_action='', follow_up='', identifier=None):
        from jobspy_services import canonical_url, normalize
        values = dict(name=checked_text(name, 'Company name', 300, True), website=checked_text(website, 'Website', 4000),
            careers_url=checked_text(careers_url, 'Careers page', 4000), contact=checked_text(contact, 'Contact', 2000),
            notes=checked_text(notes, 'Research notes', 30000), stage=stage, next_action=checked_text(next_action, 'Next action', 500), follow_up=checked_date(follow_up))
        if stage not in COMPANY_STAGES:
            raise ValueError('Choose a company stage.')
        for field in ('website', 'careers_url'):
            if values[field] and not canonical_url(values[field]):
                raise ValueError('Use a complete http:// or https:// company URL.')
        stamp = datetime.now(timezone.utc).isoformat()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT * FROM watched_companies WHERE id=?', (identifier,)).fetchone() if identifier else None
            if identifier and not old:
                raise ValueError('Company no longer exists.')
            if any(normalize(r['name']) == normalize(values['name']) and r['id'] != identifier for r in db.execute('SELECT id,name FROM watched_companies')):
                raise ValueError('This company is already in your watchlist. Edit its existing entry.')
            identifier = identifier or uuid.uuid4().hex
            db.execute('INSERT OR REPLACE INTO watched_companies VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                (identifier, *values.values(), old['created_at'] if old else stamp, stamp))
        return identifier

    def remove_company(self, identifier):
        with self.connect() as db:
            db.execute('DELETE FROM watched_companies WHERE id=?', (identifier,))

    def today_agenda(self, today=None):
        today = today or date.today()
        stamp, soon = today.isoformat(), (today + timedelta(days=3)).isoformat()
        jobs = {j['_key']: j for j in self.jobs() if j['_status'] not in ('Rejected', 'Archived')}
        items = []
        def add(kind, identifier, due, title, job=None, record=None):
            items.append(dict(kind=kind, id=identifier, due=due, title=title, job_key=job['_key'] if job else '',
                job_title=job['title'] if job else '', company=job.get('company', '') if job else (record or {}).get('name', ''), record=record))
        for task in self.tasks():
            if task['job_key'] in jobs and not task['completed'] and task['due_on'] and task['due_on'] <= stamp:
                add('Task', task['id'], task['due_on'], task['title'], jobs[task['job_key']], task)
        rounds = self.interviews()
        represented = {(r['job_key'], r['scheduled_at']) for r in rounds if r['scheduled_at']}
        for record in rounds:
            if record['job_key'] in jobs and record['outcome'] == 'Scheduled' and record['scheduled_at'][:10] == stamp:
                add('Interview', record['id'], record['scheduled_at'], record['title'], jobs[record['job_key']], record)
        for job in jobs.values():
            if job['_interview_at'][:10] == stamp and (job['_key'], job['_interview_at']) not in represented:
                add('Interview', 'legacy-' + job['_key'], job['_interview_at'], 'Interview', job)
            if job['_follow_up'] and job['_follow_up'] <= stamp:
                add('Follow-up', job['_key'], job['_follow_up'], 'Follow-up due', job)
            if stamp <= job['_deadline'] <= soon:
                add('Deadline', job['_key'], job['_deadline'], 'Application deadline', job)
        for company in self.companies():
            if company['stage'] != 'Paused' and company['follow_up'] and company['follow_up'] <= stamp:
                add('Company action', company['id'], company['follow_up'], company['next_action'] or 'Company follow-up', record=company)
        return sorted(items, key=lambda i: (i['due'], i['kind'], i['title'].casefold(), i['id']))

    def complete_agenda_item(self, item):
        kind, identifier, due = item['kind'], item['id'], item['due']
        stamp = datetime.now(timezone.utc).isoformat()
        with self.connect() as db:
            if kind == 'Task':
                return db.execute("UPDATE application_tasks SET completed=1,reminder='',updated_at=? WHERE id=? AND due_on=? AND completed=0", (stamp, identifier, due)).rowcount == 1
            if kind == 'Interview' and item.get('record'):
                return db.execute("UPDATE interview_rounds SET outcome='Completed',updated_at=? WHERE id=? AND scheduled_at=? AND outcome='Scheduled'", (stamp, identifier, due)).rowcount == 1
            if kind == 'Follow-up':
                return db.execute("UPDATE jobs SET follow_up='',follow_reminder='' WHERE key=? AND follow_up=?", (identifier, due)).rowcount == 1
            if kind == 'Company action':
                return db.execute("UPDATE watched_companies SET follow_up='',updated_at=? WHERE id=? AND follow_up=?", (stamp, identifier, due)).rowcount == 1
        return False

    def export_application_pack(self, key, destination):
        # One read transaction gives documents and tracking a consistent snapshot.
        with self.connect() as db:
            db.execute('BEGIN')
            row = db.execute('SELECT * FROM jobs WHERE key=?', (key,)).fetchone()
            if not row:
                raise ValueError('Job no longer exists.')
            posting = json.loads(row['data'])
            tracking = {k: row[k] for k in row.keys() if k not in ('data', 'fingerprint')}
            tasks = [dict(r) for r in db.execute('SELECT * FROM application_tasks WHERE job_key=? ORDER BY created_at,id', (key,))]
            rounds = [dict(r) for r in db.execute('SELECT * FROM interview_rounds WHERE job_key=? ORDER BY scheduled_at,id', (key,))]
            events = [dict(r) for r in db.execute('SELECT * FROM status_events WHERE job_key=? ORDER BY id', (key,))]
            documents = db.execute('SELECT * FROM documents WHERE job_key=? ORDER BY added_at,id', (key,)).fetchall()
        manifest = dict(format='JobSpy application pack', version=1, exported_at=datetime.now(timezone.utc).isoformat(),
            posting=posting, tracking=tracking, tasks=tasks, interviews=rounds, status_history=events, documents=[])
        def safe_name(name):
            # Imported filenames may contain Windows paths, reserved names or ZIP traversal characters.
            leaf = str(name).replace('\\', '/').split('/')[-1]
            return re.sub(r'[^\w. -]', '_', leaf, flags=re.UNICODE)[:100].strip(' .') or 'document'
        with export_stream(destination, self.path, binary=True) as stream:
            with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as archive:
                for index, doc in enumerate(documents, 1):
                    if hashlib.sha256(doc['content']).hexdigest() != doc['sha256']:
                        raise ValueError('Document failed its integrity check.')
                    # Prefixes make filenames unique and avoid reserved Windows device basenames.
                    member = f'documents/{index:03d}-' + safe_name(doc['filename'])
                    archive.writestr(member, doc['content'])
                    manifest['documents'].append(dict(filename=doc['filename'], kind=doc['kind'], path=member, sha256=doc['sha256'], added_at=doc['added_at']))
                def write_json(name, value):
                    archive.writestr(name, json.dumps(value, ensure_ascii=False, indent=2).encode('utf-8'))
                write_json('application.json', manifest)
                write_json('checklist.json', tasks)
                write_json('interviews.json', rounds)
                archive.writestr('posting.txt', (posting.get('title', '') + '\n' + posting.get('company', '') + '\n' + posting.get('job_url', '') + '\n\n' +
                    (posting.get('capture_description') or posting.get('description', ''))).encode('utf-8'))
                archive.writestr('notes.txt', row['notes'].encode('utf-8'))
                archive.writestr('README.txt', 'Application snapshot exported by JobSpy Studio.\nOriginal attachment bytes are preserved in documents/.\napplication.json includes the posting, tracking, checklist, interview rounds and status history.\nThis ZIP is for reference and sharing; use a full workspace backup to restore Studio.\n')
        return len(documents)


def skill_gap_trends(jobs, match):
    total, analyzed, missing = len(jobs), 0, Counter()
    examples = {}
    for job in jobs:
        result = match(job)
        if result['mentioned']:
            analyzed += 1
        for skill in set(result['missing']):
            missing[skill] += 1
            examples.setdefault(skill, []).append(job)
    return dict(total=total, analyzed=analyzed, rows=[dict(skill=skill, count=count,
        percent=round(100*count/total) if total else 0, jobs=examples[skill])
        for skill, count in sorted(missing.items(), key=lambda pair: (-pair[1], pair[0].casefold()))])
