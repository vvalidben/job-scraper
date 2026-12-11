"""Coverage for the unified agenda, reversible feedback, packs, watchlist and trends."""
from contextlib import closing
from datetime import date
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from jobspy_services import Store
from jobspy_productivity import feedback_allows, skill_gap_trends
from jobspy_career import detailed_match
from jobspy_background import run_cycle


class ProductivityTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = Store(self.root / 'workspace.sqlite3')
        self.key = self.store.add_manual_job('SOC Internship', 'Atlas Security', 'Rabat',
            url='https://example.com/role', description='Python, Linux and SIEM', job_type='Internship')

    def test_agenda_is_filter_independent_and_handles_due_dates_and_rounds(self):
        self.store.save_task(self.key,'Overdue CV','2026-12-10')
        self.store.save_task(self.key,'Future','2026-12-12')
        self.store.save_task(self.key,'Done','2026-12-10',True)
        self.store.annotate(self.key,follow_up='2026-12-11',deadline='2026-12-14',interview_at='2026-12-11 09:00')
        self.store.save_interview(self.key,'Technical','2026-12-11 09:00')
        self.store.save_company('Target',follow_up='2026-12-10',next_action='Find recruiter')
        items = self.store.today_agenda(date(2026,12,11))
        self.assertEqual(sorted(i['kind'] for i in items),['Company action','Deadline','Follow-up','Interview','Task'])
        self.assertEqual(next(i['title'] for i in items if i['kind']=='Task'),'Overdue CV')
        self.store.annotate(self.key,status='Rejected')
        self.assertEqual([i['kind'] for i in self.store.today_agenda(date(2026,12,11))],['Company action'])

    def test_agenda_completion_preserves_other_fields_and_rescheduled_followups(self):
        task = self.store.save_task(self.key,'CV','2026-12-11')
        round_id = self.store.save_interview(self.key,'Technical','2026-12-11 09:00',notes='Preserve these notes')
        self.store.annotate(self.key,follow_up='2026-12-11',notes='Keep job notes')
        items = self.store.today_agenda(date(2026,12,11))
        self.store.annotate(self.key,follow_up='2026-12-12')
        for item in items:
            result = self.store.complete_agenda_item(item)
            self.assertEqual(result,item['kind']!='Follow-up')
        self.assertEqual(self.store.tasks(self.key)[0]['completed'],1)
        self.assertEqual(self.store.interviews(self.key)[0]['outcome'],'Completed')
        self.assertEqual(self.store.interviews(self.key)[0]['notes'],'Preserve these notes')
        self.assertEqual(self.store.jobs()[0]['_follow_up'],'2026-12-12')
        self.assertEqual(self.store.jobs()[0]['_notes'],'Keep job notes')

    def test_feedback_is_scoped_reversible_accent_insensitive_and_whole_phrase(self):
        identifier = self.store.save_feedback(self.key,'cybersécurité','Wrong location','Rábat',preset='Rabat stages')
        rules = self.store.feedback('CYBERSECURITE','Rabat stages')
        self.assertFalse(feedback_allows(self.store.jobs()[0],rules))
        self.assertFalse(feedback_allows(dict(_key='other',location='Rabat / Salé'),rules))
        self.assertTrue(feedback_allows(dict(_key='other',location='Rabati'),rules))
        self.assertEqual(self.store.feedback('cybersecurity','Rabat stages'),[])
        self.assertEqual(self.store.feedback('cybersécurité','Another search'),[])
        self.store.remove_feedback(identifier,'cybersécurité','Wrong search')
        self.assertEqual(len(self.store.feedback('cybersécurité','Rabat stages')),1)
        self.store.remove_feedback(identifier,'cybersécurité','Rabat stages')
        self.assertTrue(feedback_allows(self.store.jobs()[0],self.store.feedback('cybersécurité','Rabat stages')))
        self.assertEqual(len(self.store.jobs()),1)

    def test_feedback_all_reason_fields_and_single_posting_mode(self):
        for reason,value,job in (
            ('Wrong field','sales',dict(title='Sales intern')),
            ('Wrong seniority','Senior',dict(title='Senior engineer',experience_level='Senior')),
            ('Wrong contract type','Full-time',dict(title='Engineer',job_type='fulltime'))):
            self.store.save_feedback(self.key,'SOC',reason,value)
            rules = self.store.feedback('SOC')
            self.assertFalse(feedback_allows(dict(job,_key='new'),rules),reason)
            self.assertEqual(len(rules),1)
        self.store.save_feedback(self.key,'SOC','Wrong field')
        rules = self.store.feedback('SOC')
        self.assertTrue(feedback_allows(dict(_key='new',title='Sales intern'),rules))
        with self.assertRaises(ValueError):
            self.store.save_feedback('missing','SOC','Wrong field')

    def test_saving_search_copies_unsaved_feedback_and_keeps_presets_separate(self):
        self.store.save_feedback(self.key,'SOC','Wrong field')
        self.store.save_preset('First',{'query':'SOC'},1)
        self.assertEqual(len(self.store.feedback('SOC','First')),1)
        self.assertEqual(self.store.presets()[0]['settings']['feedback_preset'],'First')
        self.store.save_preset('Second',{'query':'SOC'},0)
        first = self.store.feedback('SOC','First')[0]
        self.store.remove_feedback(first['id'],'SOC','First')
        self.assertEqual(len(self.store.feedback('SOC','Second')),1)
        self.assertEqual(len(self.store.feedback('SOC')),1)

    def test_background_alerts_honor_feedback_but_keep_new_jobs_in_library(self):
        self.store.save_preset('SOC search',{'query':'SOC','internships':True},1)
        self.store.save_feedback(self.key,'SOC','Wrong location','Rabat','SOC search')
        self.store.set('auto_check_listings',False)
        with self.store.connect() as db:
            db.execute('UPDATE presets SET next_run=0')
        class Runner:
            def run(self,settings,emit,stop):
                emit(('batch',[dict(title='SOC Analyst Internship',company='Other',location='Rabat',job_url='https://example.com/new',job_type='internship')]))
                emit(('complete',dict(answered=1,failed=[])))
        calls = []
        self.assertTrue(run_cycle(self.store,runner=Runner(),notify=lambda *args:calls.append(args) or True))
        self.assertEqual(len(self.store.jobs()),2)
        self.assertFalse(any(title=='New opportunities' for title,_ in calls))
        self.assertIn('0 matching',self.store.history()[0]['summary'])

    def test_watchlist_validation_updates_duplicates_and_company_completion(self):
        identifier = self.store.save_company('Atlas Sécurity',website='https://example.com',careers_url='https://example.com/careers',
            contact='Recruiter',notes='Research notes',stage='Contacted',next_action='Follow up',follow_up='2026-12-11')
        with self.assertRaises(ValueError):
            self.store.save_company('ATLAS SECURITY')
        for fields in (dict(website='javascript:alert(1)'),dict(follow_up='2026-02-30'),dict(stage='invalid')):
            with self.assertRaises(ValueError):
                self.store.save_company('Invalid',**fields)
        item = next(i for i in self.store.today_agenda(date(2026,12,11)) if i['kind']=='Company action')
        self.assertTrue(self.store.complete_agenda_item(item))
        self.assertEqual(self.store.companies()[0]['follow_up'],'')
        self.assertEqual(self.store.companies()[0]['notes'],'Research notes')
        self.store.remove_company(identifier)
        self.assertEqual(len(self.store.jobs()),1)

    def test_pack_snapshot_exact_bytes_unique_safe_filenames_and_export_protection(self):
        path = self.root / 'cv.txt'
        path.write_bytes(b'Exact CV bytes')
        first = self.store.add_document(self.key,path,'CV')
        self.store.add_document(self.key,path,'Cover letter')
        self.store.annotate(self.key,notes='My notes',status='Applied')
        self.store.save_task(self.key,'Tailor CV')
        self.store.save_interview(self.key,'Technical',questions='Linux?')
        with self.store.connect() as db:
            db.execute('UPDATE documents SET filename=? WHERE id=?',('../../CON.txt',first))
        pack = self.root / 'application.zip'
        self.assertEqual(self.store.export_application_pack(self.key,pack),2)
        with zipfile.ZipFile(pack) as archive:
            names = archive.namelist()
            attachments = [n for n in names if n.startswith('documents/')]
            self.assertEqual(len(set(attachments)),2)
            self.assertTrue(all('..' not in n.split('/') and len(n.split('/'))==2 for n in attachments))
            self.assertTrue(all(archive.read(n)==b'Exact CV bytes' for n in attachments))
            manifest = json.loads(archive.read('application.json'))
            self.assertEqual(manifest['tracking']['notes'],'My notes')
            self.assertEqual(len(manifest['tasks']),1)
            self.assertEqual(manifest['interviews'][0]['questions'],'Linux?')
            self.assertEqual(archive.read('notes.txt'),b'My notes')
            self.assertIn('Python, Linux and SIEM',archive.read('posting.txt').decode())
        with self.assertRaises(ValueError):
            self.store.export_application_pack(self.key,self.store.path)
        original = pack.read_bytes()
        with self.store.connect() as db:
            db.execute('UPDATE documents SET content=? WHERE id=?',(b'corrupt',first))
        with self.assertRaises(ValueError):
            self.store.export_application_pack(self.key,pack)
        self.assertEqual(pack.read_bytes(),original)
        self.assertEqual(list(self.root.glob('.studio-export-*')),[])

    def test_v4_upgrade_and_backup_restore_preserve_productivity_records(self):
        self.store.save_task(self.key,'Keep task')
        self.store.save_company('Target',notes='Keep company')
        self.store.save_feedback(self.key,'SOC','Wrong field')
        backup = self.store.backup(self.root/'backup.sqlite3')
        self.store.remove_company(self.store.companies()[0]['id'])
        self.store.restore(backup)
        self.assertEqual(self.store.companies()[0]['notes'],'Keep company')
        self.assertEqual(len(self.store.feedback('SOC')),1)
        with self.store.connect() as db:
            db.execute('DROP TABLE search_feedback')
            db.execute('DROP TABLE watched_companies')
            db.execute('PRAGMA user_version=4')
        upgraded = Store(self.store.path)
        self.assertEqual(upgraded.tasks(self.key)[0]['title'],'Keep task')
        self.assertEqual(len(upgraded.jobs()),1)
        self.assertTrue(list((self.root/'backups').glob('pre-upgrade-v4-*')))

    def test_restore_rejects_malformed_productivity_data(self):
        self.store.save_company('Target')
        self.store.save_feedback(self.key,'SOC','Wrong field')
        for index,sql in enumerate(("UPDATE watched_companies SET careers_url='file:///secret'", "UPDATE watched_companies SET follow_up='tomorrow'",
            "UPDATE search_feedback SET field='unknown'", "UPDATE search_feedback SET scope='bad'", "UPDATE search_feedback SET job_key='missing'")):
            backup = self.store.backup(self.root/f'bad{index}.sqlite3')
            with closing(sqlite3.connect(backup)) as db, db:
                db.execute(sql)
            with self.assertRaises(ValueError):
                self.store.restore(backup)
            self.assertEqual(len(self.store.jobs()),1)

    def test_skill_trends_count_postings_not_keyword_occurrences_and_show_evidence(self):
        jobs = [dict(_key='a',title='Python Linux Linux Linux'),dict(_key='b',title='Linux SIEM'),dict(_key='c',title='No recognized keywords')]
        result = skill_gap_trends(jobs,lambda job:detailed_match(job,'Python'))
        self.assertEqual((result['total'],result['analyzed']),(3,2))
        self.assertEqual((result['rows'][0]['skill'],result['rows'][0]['count'],result['rows'][0]['percent']),('Linux',2,67))
        self.assertEqual({j['_key'] for j in result['rows'][0]['jobs']},{'a','b'})
        self.assertEqual(skill_gap_trends([],lambda job:None)['rows'],[])
        custom = skill_gap_trends([dict(title='Rustlang role')],lambda job:detailed_match(job,'Python',{'Rust':['rustlang']}))
        self.assertEqual(custom['rows'][0]['skill'],'Rust')


if __name__ == '__main__':
    unittest.main()
