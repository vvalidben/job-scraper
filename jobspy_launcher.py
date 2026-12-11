"""Frozen desktop entry point, also dispatches the scheduled background worker."""
import sys
import traceback


def main():
    if '--background' in sys.argv:
        sys.argv.remove('--background')
        from jobspy_background import main as background_main
        return background_main()
    from jobspy_paths import BASE
    try:
        if '--smoke-test' in sys.argv:
            # Used by the release build check: never touches the user's workspace.
            from jobspy import scrape_jobs
            from pypdf import PdfReader
            from bs4 import BeautifulSoup
            import requests
            import tempfile
            from pathlib import Path
            from jobspy_services import Store
            from jobspy_workspace import WorkspaceApp
            class SmokeWorkspace(WorkspaceApp):
                def __init__(self, *args, **kwargs):
                    self.callback_errors = []
                    super().__init__(*args, **kwargs)
                def callback_error(self, exc_type, exc, tb):
                    self.callback_errors.append(''.join(traceback.format_exception(exc_type, exc, tb)))
                def load_previous(self):
                    self.reload_jobs()
                def schedule_tick(self):
                    pass
            with tempfile.TemporaryDirectory(prefix='jobspy-release-') as directory:
                store = Store(Path(directory) / 'smoke.sqlite3')
                store.set('notifications', False)
                store.add_manual_job('SOC Internship', 'Example', 'Rabat', job_type='Internship')
                for title in ('Delivery AI Science Intern', 'Camunda - Stage PFE',
                              'Offre PFE - Business Developer / Commercial'):
                    store.add_manual_job(title, 'Unrelated Example', 'Rabat', job_type='Internship')
                app = SmokeWorkspace(store.path)
                try:
                    app.update()
                    app.load_previous()
                    app.update()
                    assert not app.callback_errors, '\n'.join(app.callback_errors)
                    from jobspy_icons import ICON_NAMES, _shapes
                    for name in ICON_NAMES:
                        assert _shapes(name), name
                    assert len(app.jobs) == 4 and len(app.visible) == 1
                    assert app.visible[0]['title'] == 'SOC Internship'
                    app.view.set('Saved library')
                    app.render()
                    assert len(app.visible) == 4
                    app.view.set('Search matches')
                    app.render()
                    for method in (app.application_board, app.documents_dialog, app.manual_job_dialog,
                                   app.progress_dialog, app.profile_dialog, app.application_history,
                                   app.task_dialog, app.interview_dialog, app.compare_dialog, app.browser_capture_dialog,
                                   app.today_dialog, app.feedback_dialog, app.company_dialog, app.skill_trends_dialog):
                        win = method()
                        app.update()
                        win.destroy()
                    original_key = app.selected['_key']
                    app.store.save_company('Target employer', careers_url='https://example.com/careers', notes='Release check')
                    feedback_id = app.store.save_feedback(original_key, 'cybersecurity', 'Wrong field')
                    app.render()
                    assert len(app.visible) == 0
                    app.store.remove_feedback(feedback_id, 'cybersecurity')
                    app.render()
                    assert len(app.visible) == 1
                    pack = Path(directory) / 'application.zip'
                    app.store.export_application_pack(original_key, pack)
                    import zipfile
                    with zipfile.ZipFile(pack) as archive:
                        assert 'application.json' in archive.namelist()
                    app.store.add_default_tasks(app.selected['_key'])
                    app.store.save_interview(app.selected['_key'], 'Technical interview', '2027-01-12 14:00')
                    app.set_language('fr')
                    app.update()
                    assert app.tr('Application checklist') == 'Liste de tâches'
                    assert app.store.tasks(app.selected['_key'])
                    assert (Path(__file__).resolve().parent / 'browser-extension' / 'manifest.json').is_file()
                    from jobspy_capture import CaptureServer
                    bridge = CaptureServer(store, port=0)
                    try:
                        import http.client
                        import json
                        client = http.client.HTTPConnection('127.0.0.1', bridge.port, timeout=5)
                        try:
                            client.request('POST', '/capture', json.dumps(dict(title='Captured SOC Internship', company='Browser Example', url='https://example.com/captured', description='Python', job_type='internship')),
                                {'Authorization': 'Bearer ' + bridge.token, 'Content-Type': 'application/json'})
                            response = client.getresponse()
                            assert response.status == 200, response.read()
                            response.read()
                        finally:
                            client.close()
                    finally:
                        bridge.close()
                    app.update()
                    assert not app.callback_errors, '\n'.join(app.callback_errors)
                finally:
                    app.close()
            return 0
        from jobspy_workspace import WorkspaceApp
        WorkspaceApp().mainloop()
        return 0
    except Exception:
        error = traceback.format_exc()
        (BASE / 'startup-error.txt').write_text(error, encoding='utf-8')
        if '--smoke-test' not in sys.argv:
            from tkinter import messagebox
            messagebox.showerror('JobSpy Studio could not start', f'Details saved to {BASE / "startup-error.txt"}')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
