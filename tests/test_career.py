import hashlib
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

from jobspy_services import Store
from jobspy_career import calendar_text, detailed_match, parse_synonyms, MAX_DOCUMENT_BYTES
from jobspy_background import task_xml


class CareerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = Store(self.root / 'studio.sqlite3')
        self.key = self.store.add_manual_job('SOC Intern', 'Example', 'Rabat', job_type='Internship')

    def test_manual_entry_and_validation_without_partial_records(self):
        for fields in (dict(title='', company='X'), dict(title='X', company=''),
                       dict(title='X', company='X', url='file:///etc/passwd'),
                       dict(title='X', company='X', deadline='2026-02-30')):
            with self.assertRaises(ValueError):
                self.store.add_manual_job(**fields)
        self.assertEqual(len(self.store.jobs()), 1)
        key = self.store.add_manual_job('Engineer', 'Other', deadline='2027-01-20', description='Details')
        job = next(j for j in self.store.jobs() if j['_key'] == key)
        self.assertEqual(job['_deadline_origin'], 'manual')
        self.assertEqual(job['_deadline'], '2027-01-20')
        self.assertEqual(job['description'], 'Details')

    def test_manual_url_dedup_retains_tracking_and_documents(self):
        key = self.store.add_manual_job('Analyst', 'Company', 'Rabat', url='https://example.com/1')
        self.store.annotate(key, notes='Keep this', status='Applied')
        second = self.store.add_manual_job('Analyst', 'Company', 'Rabat', url='https://example.com/1?utm_source=a')
        self.assertEqual(key, second)
        self.assertEqual(next(j for j in self.store.jobs() if j['_key'] == key)['_notes'], 'Keep this')

    def test_documents_are_independent_copies_and_survive_backup_restore(self):
        source = self.root / 'cv.txt'
        source.write_bytes(b'Original CV')
        identifier = self.store.add_document(self.key, source)
        source.write_bytes(b'New CV')
        self.store.annotate(self.key, status='Interview')
        self.store.set('extra_skills', ['Rust'])
        self.store.set('skill_synonyms', {'Rust': ['rustlang']})
        backup = self.store.backup(self.root / 'backup.sqlite3')
        self.store.remove_document(identifier)
        self.assertEqual(self.store.documents(self.key), [])
        self.store.restore(backup)
        self.store.export_document(identifier, self.root / 'copy.txt')
        self.assertEqual((self.root / 'copy.txt').read_bytes(), b'Original CV')
        self.assertEqual(source.read_bytes(), b'New CV')
        self.assertEqual(self.store.status_history(self.key)[0]['new_status'], 'Interview')
        self.assertEqual(self.store.get('extra_skills'), ['Rust'])
        self.assertEqual(self.store.get('skill_synonyms'), {'Rust': ['rustlang']})
        self.assertEqual(self.store.documents(self.key)[0]['sha256'], hashlib.sha256(b'Original CV').hexdigest())

    def test_document_validation_and_database_protection(self):
        source = self.root / 'cv.txt'
        source.write_bytes(b'CV')
        for key, kind in (('missing', 'CV'), (self.key, 'invalid')):
            with self.assertRaises(ValueError):
                self.store.add_document(key, source, kind)
        invalid = self.root / 'unsafe.exe'
        invalid.write_bytes(b'unsafe')
        with self.assertRaises(ValueError):
            self.store.add_document(self.key, invalid)
        source.write_bytes(b'')
        with self.assertRaises(ValueError):
            self.store.add_document(self.key, source)
        source.write_bytes(b'CV')
        identifier = self.store.add_document(self.key, source)
        with self.assertRaises(ValueError):
            self.store.export_document(identifier, self.store.path)
        with self.store.connect() as db:
            db.execute('UPDATE documents SET content=? WHERE id=?', (b'damaged', identifier))
        with self.assertRaises(ValueError):
            self.store.export_document(identifier, self.root / 'bad.txt')
        damaged = self.store.backup(self.root / 'damaged.sqlite3')
        with self.assertRaises(ValueError):
            self.store.validate_backup(damaged)

    def test_document_size_limit(self):
        source = self.root / 'large.txt'
        with source.open('wb') as stream:
            stream.truncate(MAX_DOCUMENT_BYTES + 1)
        with self.assertRaises(ValueError):
            self.store.add_document(self.key, source)

    def test_status_history_records_only_changes_and_rolls_back_invalid(self):
        self.store.annotate(self.key, status='Applied')
        self.store.annotate(self.key, status='Applied', notes='Note')
        with self.assertRaises(ValueError):
            self.store.annotate(self.key, status='Interview', follow_up='invalid')
        self.store.annotate(self.key, status='Interview')
        self.store.annotate(self.key, status='Archived')
        history = self.store.status_history(self.key)
        self.assertEqual([r['new_status'] for r in history], ['Applied', 'Interview', 'Archived'])
        self.assertEqual(history[1]['old_status'], 'Applied')
        self.assertEqual(self.store.progress()['responses'], 1)

    def test_progress_week_boundaries_and_active_followups(self):
        self.store.annotate(self.key, status='Applied', applied_on='2026-11-09', follow_up='2026-11-14', interview_at='2026-11-15 10:00')
        other = self.store.add_manual_job('Other', 'Other')
        self.store.annotate(other, status='Rejected', applied_on='2026-11-08', follow_up='2026-11-01')
        result = self.store.progress(date(2026, 11, 15))
        self.assertEqual(result['applications_week'], 1)
        self.assertEqual(result['interviews_week'], 1)
        self.assertEqual(result['upcoming_interviews'], 1)
        self.assertEqual(result['overdue_followups'], 1)
        self.assertEqual(result['response_rate'], 50)
        self.assertEqual(result['applications'], 2)

    def test_v2_migration_and_restore(self):
        with self.store.connect() as db:
            db.execute('DROP TABLE documents')
            db.execute('DROP TABLE status_events')
            db.execute('PRAGMA user_version = 2')
        backup = self.store.backup(self.root / 'v2.sqlite3')
        self.assertEqual(self.store.validate_backup(backup), 1)
        self.store.restore(backup)
        self.assertEqual(len(self.store.jobs()), 1)
        self.assertEqual(self.store.documents(self.key), [])
        with self.store.connect() as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 5)

    def test_incomplete_v3_backup_rejected(self):
        with self.store.connect() as db:
            db.execute('DROP TABLE documents')
        with self.assertRaises(ValueError):
            Store.validate_backup(self.store.path)

    def test_frozen_scheduled_task_dispatches_executable(self):
        with patch('jobspy_background.sys.frozen', True, create=True):
            xml = task_xml(self.store.path, 'S-1-5-21', executable=self.root / 'JobSpyStudio.exe')
        self.assertIn('--background --once --database', xml)
        self.assertNotIn('jobspy_background.py', xml)


class SkillAndCalendarTests(unittest.TestCase):
    def test_custom_synonyms_accents_and_added_skills(self):
        custom = parse_synonyms('Incident response = incident handling; réponse aux incidents\nRust = rustlang')
        result = detailed_match(dict(title='Analyst', description='Incident handling, rustlang, SQL'),
                                'Réponse aux incidents', custom, ['Rust'])
        self.assertEqual(result['score'], 67)
        self.assertEqual(result['matched'], ['Incident response', 'Rust'])
        self.assertEqual(result['missing'], ['SQL'])
        self.assertIn('incident handling', result['job_evidence']['Incident response'])
        self.assertIn('2 of 3', result['explanation'])

    def test_added_skill_is_recognized_without_synonym_definition(self):
        result = detailed_match({'title': 'Rust developer'}, '', extra_skills=['Rust'])
        self.assertEqual(result['score'], 100)

    def test_skill_unknown_empty_profile_and_boundaries(self):
        self.assertIsNone(detailed_match({'title': 'Unrecognized'}, 'Python')['score'])
        self.assertIsNone(detailed_match({'title': 'Python'}, '')['score'])
        self.assertEqual(detailed_match({'title': 'JavaScript'}, 'Java')['score'], 0)
        with self.assertRaises(ValueError):
            parse_synonyms('missing separator')

    def test_custom_skill_case_variants_count_once(self):
        custom = parse_synonyms('Rust = rustlang\nrust = rust language')
        result = detailed_match({'title': 'rustlang SQL'}, 'rust language', custom)
        self.assertEqual(result['score'], 50)
        self.assertEqual(result['matched'], ['Rust'])

    def test_calendar_dates_stable_ids_escaping_and_utf8_folding(self):
        job = dict(_key='test', _status='Applied', title='É' * 100 + ', Analyst', company='Example;Co',
                   _notes='First\nSecond, third; last\\', _interview_at='2026-11-20 23:30',
                   _follow_up='2026-11-21', _deadline='2026-11-22', job_url='https://example.com/1')
        content, count = calendar_text([job], datetime(2026, 11, 15, tzinfo=timezone.utc))
        self.assertEqual(count, 3)
        self.assertTrue(all(len(line.encode()) <= 75 for line in content.split('\r\n')))
        unfolded = content.replace('\r\n ', '')
        self.assertIn('DTSTART:20261120T233000', unfolded)
        self.assertIn('DTEND:20261121T003000', unfolded)
        self.assertIn('DTSTART;VALUE=DATE:20261121', unfolded)
        self.assertIn('DESCRIPTION:First\\nSecond\\, third\\; last\\\\', unfolded)
        self.assertIn('UID:test-interview@jobspy.local', unfolded)
        self.assertIn('DTSTAMP:20261115T000000Z', unfolded)
        self.assertNotIn('TZID', unfolded)
        content2, _ = calendar_text([job], datetime(2026, 11, 16, tzinfo=timezone.utc))
        self.assertIn('UID:test-interview@jobspy.local', content2)

    def test_calendar_ignores_archived_and_rejected(self):
        content, count = calendar_text([dict(_status=status, _follow_up='2026-11-20') for status in ('Rejected', 'Archived')])
        self.assertEqual(count, 0)
        self.assertNotIn('VEVENT', content)

    def test_calendar_url_is_uri_encoded_without_text_escaping(self):
        content, _ = calendar_text([dict(_key='url', title='Job', _deadline='2027-01-01',
                                        job_url='https://example.com/café,job;1')])
        self.assertIn('URL:https://example.com/caf%C3%A9,job;1', content)
        self.assertNotIn('\\,', content)


if __name__ == '__main__':
    unittest.main()
