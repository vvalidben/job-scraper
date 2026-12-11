"""Persistence, reminders, restore and browser-boundary regression coverage."""
from contextlib import closing
import http.client
import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from jobspy_capture import CaptureServer, validate_capture
from jobspy_career import calendar_text, detailed_match
from jobspy_i18n import Localizer, Literal
from jobspy_planning import comparison_rows
from jobspy_services import Store


class PlanningTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = Store(self.root / 'workspace.sqlite3')
        self.key = self.store.add_manual_job('SOC Internship', 'Example', 'Rabat', url='https://example.com/1')
        self.other = self.store.add_manual_job('Second role', 'Other')

    def test_tasks_edit_completion_idempotent_starter_and_job_ownership(self):
        self.store.add_default_tasks(self.key)
        self.store.add_default_tasks(self.key)
        self.assertEqual(len(self.store.tasks(self.key)), 4)
        item = self.store.save_task(self.key, 'Préparer le CV', '2026-12-10')
        self.store.save_task(self.key, 'Préparer le CV corrigé', '2026-12-11', True, item)
        saved = next(t for t in self.store.tasks(self.key) if t['id'] == item)
        self.assertEqual((saved['title'], saved['completed'], saved['due_on']), ('Préparer le CV corrigé', 1, '2026-12-11'))
        with self.assertRaises(ValueError):
            self.store.save_task(self.other, 'Wrong owner', identifier=item)
        for due in ('2026-02-30', '2026-1-1', 'tomorrow'):
            with self.assertRaises(ValueError):
                self.store.save_task(self.key, 'Bad', due)
        self.store.remove_task(self.other, item)
        self.assertEqual(len(self.store.tasks(self.key)), 5)
        self.store.remove_task(self.key, item)
        self.assertEqual(len(self.store.tasks(self.key)), 4)

    def test_rounds_are_independent_and_invalid_changes_are_atomic(self):
        first = self.store.save_interview(self.key, 'Recruiter', '2026-12-10 09:30', 'Sam', questions='Why this company?', notes='Keep this', feedback='Good', outcome='Completed')
        second = self.store.save_interview(self.key, 'Technical', '2026-12-11 14:00', 'Alex')
        with self.assertRaises(ValueError):
            self.store.save_interview(self.key, 'Bad edit', '2026-12-11 9:00', identifier=first)
        with self.assertRaises(ValueError):
            self.store.save_interview(self.other, 'Wrong owner', identifier=first)
        self.assertEqual(self.store.interviews(self.key)[0]['notes'], 'Keep this')
        self.assertEqual(self.store.interviews(self.key)[0]['feedback'], 'Good')
        self.store.remove_interview(self.other, second)
        self.assertEqual(len(self.store.interviews(self.key)), 2)
        self.store.remove_interview(self.key, second)
        self.assertEqual(len(self.store.interviews(self.key)), 1)

    def test_reminders_repeat_next_day_reset_on_reschedule_and_ignore_inactive(self):
        today = date(2026, 12, 10)
        task = self.store.save_task(self.key, 'CV', '2026-12-09')
        interview = self.store.save_interview(self.key, 'Technical', '2026-12-11 14:00')
        reminders = self.store.due_planning_reminders(today)
        self.assertEqual(len(reminders), 2)
        for _, _, kind, record in reminders:
            self.store.mark_planning_reminder(kind, record, today)
        self.assertEqual(self.store.due_planning_reminders(today), [])
        self.assertEqual(len(self.store.due_planning_reminders(date(2026, 12, 11))), 2)
        self.store.save_task(self.key, 'CV', '2026-12-10', identifier=task)
        self.assertEqual(len(self.store.due_planning_reminders(today)), 1)
        self.store.save_task(self.key, 'CV', '2026-12-10', True, task)
        self.assertEqual(self.store.due_planning_reminders(today), [])
        self.store.save_interview(self.key, 'Technical', '2026-12-10 14:00', identifier=interview)
        self.assertEqual(len(self.store.due_planning_reminders(today)), 1)
        self.store.annotate(self.key, status='Archived')
        self.assertEqual(self.store.due_planning_reminders(today), [])

    def test_explicit_cancelled_round_overrides_matching_legacy_interview(self):
        self.store.annotate(self.key, interview_at='2026-12-10 14:00')
        self.store.save_interview(self.key, 'Cancelled round', '2026-12-10 14:00', outcome='Cancelled')
        self.assertEqual(self.store.due_reminders(date(2026, 12, 10)), [])
        self.assertEqual(self.store.due_planning_reminders(date(2026, 12, 10)), [])
        _, count = calendar_text(self.store.jobs(), interviews=self.store.interviews())
        self.assertEqual(count, 0)
        self.assertEqual(self.store.progress(date(2026, 12, 10))['upcoming_interviews'], 0)

    def test_reminder_delivery_does_not_mark_new_due_date(self):
        task = self.store.save_task(self.key, 'CV', '2026-12-09')
        record = self.store.tasks(self.key)[0]
        self.store.save_task(self.key, 'CV', '2026-12-10', identifier=task)
        self.store.mark_planning_reminder('task', record, date(2026, 12, 10))
        self.assertEqual(self.store.tasks(self.key)[0]['reminder'], '')

    def test_backup_restore_and_v3_upgrade_preserve_new_records(self):
        task = self.store.save_task(self.key, 'CV', '2026-12-10')
        interview = self.store.save_interview(self.key, 'Technical', '2026-12-11 14:00', questions='Linux?', feedback='Strong')
        self.store.set('language', 'fr')
        self.store.set('capture_token', '')
        backup = self.store.backup(self.root / 'backup.sqlite3')
        self.store.remove_task(self.key, task)
        self.store.remove_interview(self.key, interview)
        self.store.restore(backup)
        self.assertEqual(self.store.tasks(self.key)[0]['id'], task)
        self.assertEqual(self.store.interviews(self.key)[0]['feedback'], 'Strong')
        self.assertEqual(self.store.get('language'), 'fr')
        with self.store.connect() as db:
            db.execute('DROP TABLE application_tasks')
            db.execute('DROP TABLE interview_rounds')
            db.execute('PRAGMA user_version=3')
        upgraded = Store(self.store.path)
        self.assertEqual(len(upgraded.jobs()), 2)
        self.assertEqual(upgraded.tasks(), [])
        self.assertTrue(list((self.root / 'backups').glob('pre-upgrade-v3-*')))

    def test_restore_rejects_invalid_planning_data_and_language(self):
        self.store.save_task(self.key, 'CV')
        for sql in ("UPDATE application_tasks SET due_on='2026-02-30'", "UPDATE application_tasks SET job_key='orphan'", "UPDATE application_tasks SET completed=7"):
            backup = self.store.backup(self.root / 'bad.sqlite3')
            import sqlite3
            with closing(sqlite3.connect(backup)) as db, db:
                db.execute(sql)
            with self.assertRaises(ValueError):
                self.store.restore(backup)
            self.assertEqual(len(self.store.jobs()), 2)
        self.store.set('language', 'unsupported')
        backup = self.store.backup(self.root / 'language.sqlite3')
        with self.assertRaises(ValueError):
            self.store.validate_backup(backup)

    def test_calendar_contains_tasks_and_rounds_with_stable_ids_and_no_duplicates(self):
        task = self.store.save_task(self.key, 'Préparer, CV', '2026-12-10')
        self.store.save_task(self.key, 'Completed', '2026-12-10', True)
        self.store.save_interview(self.key, 'Technical', '2026-12-11 14:00')
        self.store.save_interview(self.key, 'Cancelled', '2026-12-12 14:00', outcome='Cancelled')
        self.store.annotate(self.key, interview_at='2026-12-11 14:00')
        content, count = calendar_text(self.store.jobs(), now=datetime(2026,12,10,tzinfo=timezone.utc), tasks=self.store.tasks(), interviews=self.store.interviews())
        self.assertEqual(count, 2)
        self.assertIn(f'task-{task}@jobspy.local', content.replace('\r\n ', ''))
        self.assertIn('DTSTART;VALUE=DATE:20261210', content)
        self.assertEqual(content.count('DTSTART:20261211T140000'), 1)

    def test_comparison_keeps_salary_units_and_skill_evidence(self):
        jobs = [dict(title='Python role', company='A', min_amount='5000', max_amount='7000', currency='MAD', interval='monthly'), dict(title='Rust role', company='B')]
        rows = dict(comparison_rows(jobs, lambda j: detailed_match(j, 'Python')))
        self.assertIn('monthly', rows['Salary'][0])
        self.assertIn('MAD', rows['Salary'][0])
        self.assertEqual(rows['Salary'][1], 'Not provided')
        self.assertEqual(rows['Skill overlap'], ['100%', 'Add your CV / skills'])


class CaptureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(Path(temp.name) / 'workspace.sqlite3')
        self.bridge = CaptureServer(self.store, port=0)
        self.addCleanup(self.bridge.close)
        self.payload = dict(title='SOC Intern', company='Example', location='Rabat', url='https://example.com/role', description='Python — description capturée', job_type='internship')

    def request(self, path='/capture', data=None, token=None, origin='chrome-extension://' + 'a'*32, headers=None):
        client = http.client.HTTPConnection('127.0.0.1', self.bridge.port, timeout=5)
        try:
            body = json.dumps(self.payload if data is None else data).encode('utf-8')
            request_headers = {'Authorization': 'Bearer ' + (token if token is not None else self.bridge.token), 'Content-Type':'application/json', 'Origin':origin}
            request_headers.update(headers or {})
            client.request('POST', path, body, request_headers)
            result = client.getresponse()
            return result.status, json.loads(result.read())
        finally:
            client.close()

    def test_authenticated_capture_preserves_tracking_and_snapshot(self):
        status, result = self.request()
        self.assertEqual(status, 200)
        key = result['key']
        self.store.annotate(key, status='Applied', notes='Do not lose')
        self.store.save_task(key, 'Prepare')
        status, second = self.request()
        self.assertEqual(second['key'], key)
        self.assertEqual(len(self.store.jobs()), 1)
        job = self.store.jobs()[0]
        self.assertEqual(job['_status'], 'Applied')
        self.assertEqual(job['_notes'], 'Do not lose')
        self.assertEqual(job['capture_description'], self.payload['description'])
        self.assertEqual(len(self.store.tasks(key)), 1)
        self.assertTrue(self.bridge.changed.is_set())

    def test_wrong_keys_web_origins_hosts_and_invalid_data_are_rejected(self):
        for kwargs, expected in ((dict(token='wrong'),401),(dict(origin='https://example.com'),403),
                (dict(headers={'Host':'evil.example'}),403),(dict(data=dict(self.payload,company='')),400),
                (dict(data=dict(self.payload,url='file:///secret')),400),(dict(path='/other'),404),
                (dict(headers={'Content-Type':'text/plain'}),415),(dict(data=dict(self.payload,description='x'*100001)),400)):
            self.assertEqual(self.request(**kwargs)[0], expected)
        self.assertEqual(self.store.jobs(), [])


class LocalizationTests(unittest.TestCase):
    def test_language_templates_and_literal_content(self):
        french = Localizer('fr')
        self.assertEqual(french.tr('Application checklist'), 'Liste de tâches')
        self.assertEqual(french.tr('{count} selected', count=3), '3 sélectionnées')
        self.assertEqual(french.tr('Applied (2)'), 'Candidature envoyée (2)')
        self.assertEqual(Localizer('en').tr('Candidature envoyée'), 'Applied')
        self.assertEqual(french.tr(Literal('Company')), 'Company')
        self.assertEqual(french.tr('My own posting title'), 'My own posting title')


if __name__ == '__main__':
    unittest.main()
