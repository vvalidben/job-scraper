"""Regression checks for imported data, reminder delivery and export safety."""
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path

from jobspy_features import inspect_listing
from jobspy_services import Store, canonical_url, parse_source
from jobspy_exports import export_stream


class WorkspaceRegressions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = Store(self.root / 'studio.sqlite3')
        self.posting = dict(title='SOC Intern', company='Example', location='Rabat',
                            job_url='https://example.com/jobs/1', site='linkedin')
        self.key = self.store.upsert([self.posting])[0]

    def test_unchanged_verified_deadline_does_not_repeat_reminder(self):
        self.store.upsert([dict(self.posting, valid_through='2026-12-11')])
        self.store.annotate(self.key, reminder='2026-12-10')
        self.store.apply_check(self.key, dict(availability='Open', checked_at='2026-12-10',
            availability_note='Verified', detected_deadline='2026-12-11'))
        self.assertEqual(self.store.due_reminders(date(2026, 12, 10)), [])

    def test_rescheduling_resets_only_the_changed_reminder(self):
        self.store.annotate(self.key, deadline='2026-12-11', follow_up='2026-12-10',
                            interview_at='2026-12-11 10:00')
        self.store.annotate(self.key, reminder='2026-12-10', follow_reminder='2026-12-10',
                            interview_reminder='2026-12-10')
        self.store.annotate(self.key, follow_up='2026-12-09')
        due = self.store.due_reminders(date(2026, 12, 10))
        self.assertEqual([r[2] for r in due], ['follow_reminder'])
        self.store.annotate(self.key, deadline='2026-12-12', interview_at='2026-12-11 11:00')
        self.assertEqual(len(self.store.due_reminders(date(2026, 12, 10))), 3)

    def test_csv_extra_cells_do_not_crash_import(self):
        # DictReader uses None as the key for cells beyond the header.
        self.store.upsert([dict(self.posting, **{'description': 'Details'}) | {None: ['extra']}])
        self.assertEqual(len(self.store.jobs()), 1)
        self.assertEqual(self.store.jobs()[0]['description'], 'Details')

    def test_enriched_identity_is_used_for_later_cross_board_dedup(self):
        self.store.upsert([dict(self.posting, title='SOC Analyst Intern', date_posted='2026-12-10')])
        added = self.store.upsert([dict(self.posting, title='SOC Analyst Intern', site='indeed',
            job_url='https://indeed.com/viewjob?jk=xyz', date_posted='2026-12-10')])
        self.assertEqual(added, [])
        self.assertEqual(len(self.store.jobs()), 1)

    def test_exports_and_backups_cannot_replace_database_or_working_files(self):
        for suffix in ('', '-wal', '-shm', '-journal', '.work.lock'):
            target = Path(str(self.store.path) + suffix)
            with self.assertRaises(ValueError):
                with export_stream(target, self.store.path) as stream:
                    stream.write('unsafe')
            with self.assertRaises(ValueError):
                self.store.backup(target)
        self.assertEqual(len(self.store.jobs()), 1)

    def test_failed_export_preserves_existing_file_and_cleans_temporary(self):
        target = self.root / 'jobs.csv'
        target.write_text('Original export', encoding='utf-8')
        with self.assertRaises(RuntimeError):
            with export_stream(target, self.store.path) as stream:
                stream.write('Partial export')
                raise RuntimeError('Write interrupted')
        self.assertEqual(target.read_text(encoding='utf-8'), 'Original export')
        self.assertEqual(list(self.root.glob('.studio-export-*')), [])
        with export_stream(target, self.store.path) as stream:
            stream.write('Complete export')
        self.assertEqual(target.read_text(encoding='utf-8'), 'Complete export')

    def test_restore_rejects_settings_that_would_crash_the_desktop(self):
        for name, payload in (('settings', []), ('profile', 123),
                              ('skill_synonyms', {'Rust': 'rustlang'}), ('extra_skills', [1])):
            with self.subTest(name=name):
                backup = self.store.backup(self.root / f'bad-{name}.sqlite3')
                with closing(sqlite3.connect(backup)) as db:
                    db.execute('INSERT OR REPLACE INTO meta VALUES (?,?)', (name, json.dumps(payload)))
                    db.commit()
                with self.assertRaises(ValueError):
                    self.store.restore(backup)
                self.assertEqual(len(self.store.jobs()), 1)
                self.assertIsNone(self.store.get(name))


class SourceRegressions(unittest.TestCase):
    def test_lookalike_linkedin_host_is_not_rewritten(self):
        self.assertEqual(canonical_url('https://notlinkedin.com/jobs/view/test-123'),
                         'https://notlinkedin.com/jobs/view/test-123')

    def test_ipv6_url_keeps_its_brackets(self):
        self.assertEqual(canonical_url('http://[2606:4700:4700::1111]:8080/job'),
                         'https://[2606:4700:4700::1111]:8080/job')

    def test_recommended_posting_without_url_cannot_confirm_original(self):
        text = '<script type="application/ld+json">' + json.dumps({
            '@type': 'JobPosting', 'title': 'Different role',
            'hiringOrganization': {'name': 'Other company'}}) + '</script>'
        job = dict(title='SOC Intern', company='Example', job_url='https://example.com/jobs/1')
        result = inspect_listing(job, lambda _: (200, text, job['job_url']))
        self.assertEqual(result['availability'], 'Unknown')

    def test_redirected_error_does_not_confirm_original_closed(self):
        job = dict(title='SOC Intern', company='Example', job_url='https://example.com/jobs/1')
        result = inspect_listing(job, lambda _: (404, '', 'https://example.com/login'))
        self.assertEqual(result['availability'], 'Unknown')

    def test_redirected_careers_page_closure_text_is_not_original_evidence(self):
        job = dict(title='SOC Intern', company='Example', job_url='https://example.com/jobs/1')
        result = inspect_listing(job, lambda _: (200, 'This job is no longer available',
                                                'https://example.com/careers'))
        self.assertEqual(result['availability'], 'Unknown')

    def test_atom_uses_alternate_link_instead_of_self_link(self):
        text = '''<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>SOC Intern</title>
        <link rel="alternate" href="/jobs/1"/><link rel="self" href="/feed/entries/1"/>
        </entry></feed>'''
        self.assertEqual(parse_source(text, 'https://example.com/feed')[0]['job_url'],
                         'https://example.com/jobs/1')

    def test_malformed_optional_structured_fields_do_not_abort_import(self):
        text = '<script type="application/ld+json">' + json.dumps({
            '@type': 'JobPosting', 'title': 'SOC Intern', 'jobLocation': 1}) + '</script>'
        self.assertEqual(parse_source(text, 'https://example.com/jobs/1')[0]['title'], 'SOC Intern')


if __name__ == '__main__':
    unittest.main()
