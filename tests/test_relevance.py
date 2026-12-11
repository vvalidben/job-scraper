import tempfile
import threading
import unittest
from pathlib import Path

from jobspy_relevance import matches_query, relevance_evidence
from jobspy_services import Store, SearchRunner, expand_queries
from jobspy_background import run_cycle


class RelevanceTests(unittest.TestCase):
    def test_rejects_the_unrelated_internships_in_report(self):
        for title in ('Delivery AI Science Intern', 'Camunda - Stage PFE',
                      'Offre PFE – Business Developer / Commercial'):
            with self.subTest(title=title):
                self.assertFalse(matches_query({'title': title, 'job_type': 'internship'}, 'cybersecurity'))
                self.assertFalse(matches_query({'title': title}, 'cybersecurity interships'))

    def test_cybersecurity_roles_and_french_synonyms(self):
        for title in ('Cybersecurity Intern', 'Cyber Security Internship', 'Stage cybersécurité',
                      'Stagiaire sécurité informatique', 'Analyste SOC N1', 'SOC Analyst Internship',
                      'Stage Réseaux et Sécurité', 'Stage sécurité réseau', 'Pentester Intern',
                      'Information Security Intern', 'Blue Team Internship', 'CyberDéfense - Stage PFE'):
            with self.subTest(title=title):
                self.assertTrue(matches_query({'title': title}, 'cybersecurity internships'))

    def test_role_requirements_in_description_can_establish_relevance(self):
        for description in ('You will monitor our SIEM and support incident response.',
                            'Vos missions : participer à la cybersécurité de nos systèmes.',
                            'Requirements: experience with network security.',
                            'Cybersecurity internship. Learn with our team.'):
            with self.subTest(description=description):
                job = {'title': 'Stage PFE', 'description': description}
                self.assertTrue(matches_query(job, 'cybersecurity'))
                self.assertIn('description', relevance_evidence(job, 'cybersecurity'))

    def test_company_marketing_and_search_metadata_are_not_role_evidence(self):
        for description in ('About us: our company provides cybersecurity, AI and consulting services.',
                            'We provide cybersecurity solutions. Your role is to build AI models.',
                            'Our clients work in network security. Requirements: Python, TensorFlow.'):
            job = dict(title='Delivery AI Science Intern', company='Cybersecurity SOC SIEM Ltd',
                       description=description, search_term='cybersecurity', site='cybersecurity')
            self.assertFalse(matches_query(job, 'cybersecurity'))

    def test_ai_roles_with_real_cybersecurity_duties_are_allowed(self):
        self.assertTrue(matches_query({'title': 'AI Security Internship'}, 'cybersecurity'))
        self.assertTrue(matches_query({'title': 'AI Intern', 'description': 'You will develop cybersecurity threat detection models.'}, 'cybersecurity'))

    def test_commercial_jobs_at_security_companies_require_explicit_sales_focus(self):
        for title in ('Offre PFE – Business Developer / Commercial',
                      'Assistantes Avant-Vente (#PreSalesSupport)',
                      'Business Development & Prospection Commerciale Internship'):
            job = dict(title=title, description='Vos missions : développer les offres commerciales en cybersécurité. Profil recherché : école de commerce.')
            self.assertFalse(matches_query(job, 'cybersecurity'))
        self.assertTrue(matches_query(dict(title='Cybersecurity Sales Intern'), 'cybersecurity sales'))

    def test_unknown_and_empty_posting_content_cannot_confirm_a_focus(self):
        self.assertFalse(matches_query({'title': 'Internship', 'description': None}, 'cybersecurity'))
        self.assertFalse(matches_query({}, 'cybersecurity'))

    def test_other_queries_and_multiple_focuses(self):
        job = {'title': 'Delivery AI Science Intern'}
        self.assertTrue(matches_query(job, 'AI internships'))
        self.assertFalse(matches_query(job, 'Python internship'))
        self.assertTrue(matches_query(job, 'cybersecurity; AI internships'))
        self.assertTrue(matches_query(job, 'internships'))
        self.assertTrue(matches_query(job, ''))
        self.assertFalse(matches_query({'title': 'Social media intern'}, 'SOC'))

    def test_expansion_uses_words_and_does_not_expand_social_or_associate(self):
        for query in ('social media', 'associate', 'association stage'):
            self.assertEqual(expand_queries(query), [query])
        self.assertIn('sécurité informatique', expand_queries('cybersecurity interships'))
        self.assertEqual(expand_queries('cybersecurity', False), ['cybersecurity'])

    def test_specific_query_qualifiers_are_still_required(self):
        self.assertFalse(matches_query({'title': 'SOC Internship'}, 'cybersecurity Python'))
        self.assertTrue(matches_query({'title': 'SOC Internship', 'description': 'Python'}, 'cybersecurity Python'))

    def test_linkedin_internship_or_group_is_constrained_to_topic(self):
        import pandas as pd
        calls, events = [], []
        def scrape(**params):
            calls.append(params)
            return pd.DataFrame([{'title': 'Delivery AI Science Intern'}, {'title': 'SOC Internship'}])
        settings = dict(query='cybersecurity', expand=False, cities=['Rabat'], sites=['linkedin'],
                        limit=10, internships=True)
        SearchRunner(scrape=scrape, pacing=0).run(settings, events.append, threading.Event())
        self.assertEqual(calls[0]['search_term'], '(cybersecurity) AND (stage OR internship OR stagiaire OR PFE)')
        self.assertEqual(len(next(e[1] for e in events if e[0] == 'batch')), 2)

    def test_internship_board_filter_skips_bayt(self):
        # Bayt's employment-type filter drops nearly all Moroccan postings (verified live:
        # 0 results with job_type=internship vs 7 without), so rely on local internship checks.
        import pandas as pd
        calls = []
        def scrape(**params):
            calls.append(params)
            return pd.DataFrame([{'title': 'SOC Internship'}])
        settings = dict(query='cybersecurity', expand=False, cities=['Rabat'], sites=['indeed', 'bayt'],
                        limit=10, internships=True)
        SearchRunner(scrape=scrape, pacing=0).run(settings, [].append, threading.Event())
        by_site = {c['site_name'][0]: c for c in calls}
        self.assertEqual(by_site['indeed']['job_type'], 'internship')
        self.assertNotIn('job_type', by_site['bayt'])
        self.assertEqual(by_site['bayt']['search_term'], 'cybersecurity')

    def test_background_alert_counts_relevant_jobs_while_preserving_library(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / 'workspace.sqlite3')
            store.set('auto_check_listings', False)
            store.save_preset('Cybersecurity', {'query': 'cybersecurity', 'internships': True}, 1)
            with store.connect() as db:
                db.execute('UPDATE presets SET next_run=0')
            class Runner:
                def run(self, settings, emit, stop):
                    emit(('batch', [dict(title=title, company='Example', job_url=f'https://example.com/{i}')
                                    for i, title in enumerate(('Delivery AI Science Intern', 'Camunda - Stage PFE',
                                                              'SOC Analyst Internship'))]))
                    emit(('complete', {'answered': 1, 'failed': [], 'cancelled': False}))
            notices = []
            run_cycle(store, Runner(), lambda *args: notices.append(args) or True)
            self.assertEqual(len(store.jobs()), 3)
            self.assertEqual(len(notices), 1)
            self.assertIn('1 new matching jobs', notices[0][1])


if __name__ == '__main__':
    unittest.main()
