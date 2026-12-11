"""Offline Tk smoke check. --preview leaves sample data open for inspection."""
import argparse
import sys
import tempfile
import traceback
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jobspy_services import Store
from jobspy_workspace import WorkspaceApp


class PreviewWorkspace(WorkspaceApp):
    def __init__(self, *args, **kwargs):
        self.callback_errors = []
        super().__init__(*args, **kwargs)

    def callback_error(self, exc_type, exc, tb):
        self.callback_errors.append(''.join(traceback.format_exception(exc_type, exc, tb)))

    def load_previous(self):
        self.reload_jobs()
        self.status.set('Feature preview using temporary sample data; no live searches scheduled.')

    def schedule_tick(self):
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--preview', action='store_true')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='studio-ui-') as directory:
        database = Path(directory) / 'preview.sqlite3'
        store = Store(database)
        store.set('notifications', False)
        store.upsert([
            dict(title='SOC Analyst Internship', company='Atlas Security', location='Rabat',
                 job_url='https://example.com/1', site='sample', date_posted='2026-11-13',
                 description='Python, Linux and SIEM. Hybrid internship with incident response training.',
                 work_mode='Hybrid', min_amount='5000', max_amount='7000', currency='MAD', interval='monthly', valid_through='2026-12-01'),
            dict(title='Cybersecurity Intern', company='Example Labs', location='Casablanca',
                 job_url='https://example.com/2', site='sample', date_posted='2026-11-12',
                 description='Remote internship. Networking, Python, Nmap.', is_remote=True),
        ])
        app = PreviewWorkspace(database)
        app.title('JobSpy Studio - Feature Preview')
        try:
            app.update()
            app.load_previous()
            app.update()
            assert len(app.visible) == 2
            assert not app.callback_errors, '\n'.join(app.callback_errors)
            assert app.nav_buttons['Saved library'].count == 2
            settings = app.search_settings_dialog()
            app.update()
            assert settings.winfo_viewable()
            settings.event_generate('<Escape>')
            app.update()
            assert not settings.winfo_viewable()
            assert settings.winfo_exists(), 'Settings controls must survive closing the panel'
            app.geometry('1100x650')
            app.update()
            assert app.detail_shell.winfo_width() >= 300
            assert app.cards.winfo_width() >= 295
            app.geometry('1450x850')
            app.update()
            app.motion_enabled.set(False)
            assert not app.motion.tasks
            app.motion_enabled.set(True)
            app.filters = {'work_mode': 'Remote'}
            app.render()
            assert len(app.visible) == 1
            app.filters = {}
            app.render()
            for method in (app.filters_dialog, app.tracker_dialog, app.backup_dialog, app.background_dialog):
                before = set(app.winfo_children())
                method()
                app.update()
                dialogs = set(app.winfo_children()) - before
                assert dialogs, method.__name__
                for dialog in dialogs:
                    dialog.destroy()
            # Reproduce the reported broad board results in the existing saved library.
            store.upsert([dict(title=title, company='Unrelated Example', location='Rabat',
                               job_url=f'https://example.com/unrelated/{i}', job_type='internship')
                          for i, title in enumerate(('Delivery AI Science Intern', 'Camunda - Stage PFE',
                                                   'Offre PFE - Business Developer / Commercial'))])
            app.query.set('cybersecurity interships')
            app.reload_jobs()
            assert len(app.visible) == 2
            app.unverified.set(True)
            app.render()
            assert len(app.visible) == 2, 'Unverified internship toggle must not admit unrelated topics'
            app.unverified.set(False)
            app.view.set('Saved library')
            app.render()
            assert len(app.visible) == 5, 'Fetched jobs must remain available in the saved library'
            app.view.set('Search matches')
            app.query.set('AI internships')
            app.render()
            assert [job['title'] for job in app.visible] == ['Delivery AI Science Intern']
            app.query.set('cybersecurity')
            app.render()
            # Exercise the new workflows, not just dialog construction.
            manual = app.manual_job_dialog()
            for name, value in dict(title='Rust SOC Internship', company='Manual Company', location='Rabat',
                                    deadline='2027-01-20', job_type='Internship').items():
                manual.career_fields[name].set(value)
            manual.career_save()
            app.update()
            assert len(app.jobs) == 6
            manual_key = app.selected['_key']
            board = app.application_board()
            app.update()
            box = board.board_boxes['Interested']
            box.selection_set(next(i for i, value in enumerate(box.get(0, 'end')) if value.startswith('Rust SOC Internship |')))
            box.event_generate('<<ListboxSelect>>')
            app.update()
            board.board_status.set('Applied')
            board.board_move()
            app.update()
            assert len(board.board_boxes['Applied'].get(0, 'end')) == 1
            board.board_find.set('MANUAL company')
            app.update()
            assert len(board.board_boxes['Applied'].get(0, 'end')) == 1
            assert len(board.board_boxes['Interested'].get(0, 'end')) == 0
            board.board_find.set('no such opportunity')
            app.update()
            assert all(not box.get(0, 'end') for box in board.board_boxes.values())
            board.board_find.set('')
            app.update()
            applied = next(j for j in app.store.jobs() if j['_status'] == 'Applied')
            app.select(applied)
            history = app.application_history()
            app.update()
            assert len(history.history_tree.get_children()) == 1
            assert history.history_tree.item(history.history_tree.get_children()[0], 'values')[1:] == ('Interested', 'Applied')
            history.destroy()
            board.destroy()
            app.select(next(j for j in app.jobs if j['_key'] == manual_key))
            cv = Path(directory) / 'cv.txt'
            cv.write_text('Rust and Python', encoding='utf-8')
            documents = app.documents_dialog()
            with patch('jobspy_career_ui.filedialog.askopenfilename', return_value=str(cv)):
                documents.document_attach()
            app.update()
            assert len(documents.document_tree.get_children()) == 1
            documents.destroy()
            profile = app.profile_dialog()
            profile.profile_text.delete('1.0', 'end')
            profile.profile_text.insert('1.0', 'Python')
            profile.profile_extras.set('Rust')
            profile.profile_aliases.insert('end', 'Rust = rustlang')
            profile.profile_save()
            app.update()
            assert app.score(next(j for j in app.jobs if j['_key'] == manual_key))['score'] == 50
            calendar = Path(directory) / 'events.ics'
            with patch('jobspy_career_ui.filedialog.asksaveasfilename', return_value=str(calendar)):
                app.export_calendar()
            assert b'BEGIN:VEVENT' in calendar.read_bytes()
            # Export dialogs must never be able to replace the live database.
            with patch('jobspy_workspace.filedialog.asksaveasfilename', return_value=str(database)), \
                    patch('jobspy_workspace.messagebox.showerror') as error:
                app.export()
                error.assert_called_once()
            with patch('jobspy_career_ui.filedialog.asksaveasfilename', return_value=str(database)), \
                    patch('jobspy_career_ui.messagebox.showerror') as error:
                app.export_calendar()
                error.assert_called_once()
            assert len(store.jobs()) == 6
            dashboard = app.progress_dialog()
            app.update()
            dashboard.destroy()
            app.update()
            assert app.nav_buttons['Saved library'].count == 6
            assert app.nav_buttons['Tracked applications'].count == 1
            assert not app.callback_errors, '\n'.join(app.callback_errors)
            # The five additions must work together and keep canonical model values.
            store.save_preset('Applied', app.settings(), 0)
            app.refresh_presets()
            app.preset_name.set('Applied')
            app.set_language('fr')
            app.update()
            assert app.store.get('language') == 'fr'
            assert app.language_choice.get() == 'Français'
            assert app.preset_name.get() == 'Applied'
            assert 'Applied' in app.preset_combo.cget('values')
            from jobspy_i18n import Literal
            import tkinter as tk
            literal_label = tk.Label(app, text=Literal('Company'))
            assert literal_label.cget('text') == 'Company'
            assert app.view.get() == 'Search matches'
            tasks = app.task_dialog()
            app.update()
            assert tasks.title() == 'Liste de tâches'
            tasks.task_defaults()
            assert len(store.tasks(manual_key)) == 4
            task_title, task_due, task_complete = tasks.task_fields
            task_title.set('Préparer les références')
            task_due.set('2027-01-12')
            tasks.task_save()
            app.update()
            assert len(store.tasks(manual_key)) == 5
            task_id = next(t['id'] for t in store.tasks(manual_key) if t['title'] == 'Préparer les références')
            tasks.task_tree.selection_set(task_id)
            tasks.task_tree.event_generate('<<TreeviewSelect>>')
            app.update()
            task_complete.set(True)
            tasks.task_save()
            app.update()
            assert next(t['completed'] for t in store.tasks(manual_key) if t['id'] == task_id) == 1
            interviews = app.interview_dialog()
            app.update()
            interviews.interview_fields['title'].set('Entretien technique')
            interviews.interview_fields['scheduled_at'].set('2027-01-13 14:00')
            interviews.interview_fields['interviewer'].set('Alex')
            interviews.interview_texts['questions'].insert('1.0', 'Expliquer SIEM')
            interviews.interview_texts['feedback'].insert('1.0', 'À compléter après entretien')
            interviews.interview_save()
            app.update()
            assert store.interviews(manual_key)[0]['questions'] == 'Expliquer SIEM'
            # A translated combobox must write the canonical value into the model.
            def descendants(widget):
                for child in widget.winfo_children():
                    yield child
                    yield from descendants(child)
            from tkinter import ttk
            outcome = next(w for w in descendants(interviews) if isinstance(w, ttk.Combobox))
            assert 'Planifié' in outcome.cget('values')
            outcome.set('Annulé')
            app.update()
            assert interviews.interview_fields['outcome'].get() == 'Cancelled'
            chooser = app.compare_dialog()
            app.update()
            chooser.compare_tree.selection_set(*chooser.compare_tree.get_children()[:2])
            app.update()
            comparison = chooser.compare_show()
            app.update()
            assert len(comparison.comparison_jobs) == 2
            assert len(comparison.comparison_rows) >= 12
            pairing = app.browser_capture_dialog()
            app.update()
            assert not app.capture_server, 'Browser capture must be opt-in'
            import socket, http.client, json, time
            with socket.socket() as reservation:
                reservation.bind(('127.0.0.1', 0))
                free_port = reservation.getsockname()[1]
            pairing.capture_port.set(str(free_port))
            pairing.capture_enabled.set(True)
            pairing.capture_apply()
            assert app.capture_server and not app.capture_error
            client = http.client.HTTPConnection('127.0.0.1', free_port, timeout=5)
            try:
                client.request('POST', '/capture', json.dumps(dict(title='Captured SOC Internship', company='Browser Company', url='https://example.com/captured', description='Python and SIEM', job_type='internship')),
                    {'Authorization': 'Bearer ' + app.capture_server.token, 'Content-Type': 'application/json'})
                response = client.getresponse()
                assert response.status == 200
                response.read()
            finally:
                client.close()
            until = time.monotonic() + 3
            while len(app.jobs) != 7 and time.monotonic() < until:
                app.update()
                time.sleep(.01)
            assert len(app.jobs) == 7, 'Browser capture must refresh the live desktop library'
            pairing.capture_enabled.set(False)
            pairing.capture_apply()
            assert not app.capture_server
            # Existing dialogs, canvases, headings and comboboxes must switch back live.
            app.set_language('en')
            app.update()
            assert tasks.title() == 'Application checklist'
            assert literal_label.cget('text') == 'Company'
            literal_label.destroy()
            assert tasks.task_tree.heading('title', 'text') == 'Task'
            assert 'Scheduled' in outcome.cget('values')
            assert interviews.interview_fields['outcome'].get() == 'Cancelled'
            for dialog in (tasks, interviews, chooser, comparison, pairing):
                dialog.destroy()
            assert not app.callback_errors, '\n'.join(app.callback_errors)
            # Version 1.3 productivity workflows use the whole workspace where appropriate.
            from datetime import date
            today = date.today().isoformat()
            app.select(next(j for j in app.jobs if j['_key'] == manual_key))
            store.save_task(manual_key, 'Due now', today)
            agenda = app.today_dialog()
            app.update()
            due_id = next(identifier for identifier,item in agenda.agenda_items.items() if item['title'] == 'Due now')
            agenda.agenda_tree.selection_set(due_id)
            action_editor = agenda.agenda_open()
            app.update()
            assert action_editor.task_fields[0].get() == 'Due now'
            action_editor.destroy()
            agenda.agenda_complete()
            app.update()
            assert next(t for t in store.tasks(manual_key) if t['title'] == 'Due now')['completed'] == 1
            companies = app.company_dialog(from_selected=True)
            app.update()
            assert companies.company_fields['name'].get() == 'Manual Company'
            companies.company_fields['website'].set('https://example.com')
            companies.company_fields['careers_url'].set('https://example.com/careers')
            companies.company_fields['contact'].set('Recruiter Example')
            companies.company_fields['next_action'].set('Ask about stages')
            companies.company_fields['follow_up'].set(today)
            companies.company_notes.insert('1.0', 'Research to preserve')
            companies.company_save()
            app.update()
            assert store.companies()[0]['notes'] == 'Research to preserve'
            agenda.agenda_refresh()
            assert any(item['kind'] == 'Company action' for item in agenda.agenda_items.values())
            # Feedback applies to the loaded saved search, never to Saved library.
            app.preset_name.set('Applied')
            app.query.set('cybersecurity')
            app.view.set('Search matches')
            app.render()
            app.select(next(j for j in app.jobs if j['_key'] == manual_key))
            visible_before = len(app.visible)
            feedback = app.feedback_dialog()
            app.update()
            feedback.feedback_reason.set('Wrong location')
            feedback.feedback_generalize.set(False)
            feedback.feedback_save()
            app.update()
            assert len(app.visible) == visible_before - 1
            assert len(store.feedback('cybersecurity','Applied')) == 1
            app.view.set('Saved library')
            app.render()
            assert len(app.visible) == 7
            feedback.feedback_tree.selection_set(feedback.feedback_tree.get_children()[0])
            feedback.feedback_remove()
            app.view.set('Search matches')
            app.render()
            assert len(app.visible) == visible_before
            app.select(next(j for j in app.jobs if j['_key'] == manual_key))
            pack = Path(directory) / 'application.zip'
            with patch('jobspy_productivity_ui.filedialog.asksaveasfilename', return_value=str(pack)):
                app.application_pack_dialog()
            import zipfile
            with zipfile.ZipFile(pack) as archive:
                assert 'application.json' in archive.namelist()
                assert any(name.startswith('documents/') for name in archive.namelist())
            with patch('jobspy_productivity_ui.filedialog.asksaveasfilename', return_value=str(database)), patch('jobspy_productivity_ui.messagebox.showerror') as error:
                app.application_pack_dialog()
                error.assert_called_once()
            trends = app.skill_trends_dialog()
            app.update()
            assert trends.trends_tree.get_children()
            trends.trends_tree.selection_set(trends.trends_tree.get_children()[0])
            trends.trends_tree.event_generate('<<TreeviewSelect>>')
            app.update()
            assert trends.trends_examples.get_children()
            app.set_language('fr')
            app.update()
            assert agenda.title() == 'Tableau du jour'
            assert companies.title() == 'Entreprises à suivre'
            assert feedback.title() == 'Pertinence de la recherche'
            assert trends.title() == 'Tendances des compétences manquantes'
            assert store.companies()[0]['notes'] == 'Research to preserve'
            app.set_language('en')
            app.update()
            for dialog in (agenda, companies, feedback, trends):
                dialog.destroy()
            assert not app.callback_errors, '\n'.join(app.callback_errors)
            print('Tk smoke check passed: startup, filters, tracking, backup, background, manual entry, board search and moves, status history, documents, skills, calendar, export protection, dashboard, checklists, interview rounds, comparison, browser capture, live languages, Today actions, feedback, company watchlist, packs and skill trends.', flush=True)
            if args.preview:
                app.mainloop()
        finally:
            try:
                if app.winfo_exists():
                    app.close()
            except Exception:
                pass


if __name__ == '__main__':
    main()
