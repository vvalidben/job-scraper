"""Focused opportunity inspector for the Studio desktop workspace."""
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace

from jobspy_features import experience_level, work_mode
from jobspy_i18n import Literal
from jobspy_relevance import relevance_evidence
from jobspy_studio import BG, SURFACE, RAISED, TEXT, MUTED, PURPLE, EDGE


def build_detail(app):
    app.motion.cancel((app, 'detail-reveal'))
    for child in app.details.winfo_children():
        child.destroy()
    job = app.selected
    app.resize_detail(SimpleNamespace(width=app.detail_shell.winfo_width(),
                                     height=app.detail_shell.winfo_height()))
    if not job:
        app.wrapped(app.details, 'OPPORTUNITY DETAILS', 8, True, PURPLE).pack(fill='x', pady=(0, 20))
        app.wrapped(app.details, 'Find a role that\nfeels like your next step.', 20, True).pack(fill='x')
        app.wrapped(app.details, 'Choose an opportunity to explore its requirements, save documents, or track your application.',
                    10, fg=MUTED).pack(fill='x', pady=14)
        return

    app.label(app.details, 'OPPORTUNITY DETAILS', 8, True, MUTED).pack(fill='x', pady=(0, 14))
    app.wrapped(app.details, Literal(job['title']) if job.get('title') else 'Untitled opportunity', 20, True).pack(fill='x')
    app.wrapped(app.details, Literal(job['company']) if job.get('company') else 'Company not provided', 11, fg=PURPLE).pack(fill='x', pady=(8, 4))
    app.wrapped(app.details, Literal(job['location']) if job.get('location') else 'Location not provided', 9, fg=MUTED).pack(fill='x')
    stripe = tk.Canvas(app.details, height=2, bg=EDGE, bd=0, highlightthickness=0)
    stripe.pack(fill='x', pady=16)
    def reveal(t):
        if stripe.winfo_exists():
            stripe.delete('all')
            stripe.create_line(0, 1, max(1, stripe.winfo_width()) * t, 1, fill=PURPLE, width=2)
    app.motion.animate((app, 'detail-reveal'), .26, reveal)

    status = tk.Frame(app.details, bg=SURFACE)
    status.pack(fill='x', pady=(0, 12))
    tk.Label(status, text=job.get('_status', 'Interested'), bg=RAISED, fg=PURPLE,
             padx=10, pady=5, font=('Segoe UI', 9, 'bold')).pack(side='left')
    app.label(status, work_mode(job), 9, fg=MUTED).pack(side='right')
    actions = tk.Frame(app.details, bg=SURFACE)
    actions.pack(fill='x', pady=(0, 16))
    for i, (label, callback) in enumerate((('Saved' if job.get('_favorite') else 'Save', app.favorite),
                                          ('Track / notes', app.tracker_dialog), ('Check', app.check_selected))):
        actions.columnconfigure(i, weight=1, uniform='detail-actions')
        button = app.button(actions, label, callback)
        button.configure(width=76, height=34)
        button.grid(row=0, column=i, sticky='ew', padx=(0, 5 if i < 2 else 0))

    same_job = getattr(app, '_detail_job_key', None) == job.get('_key')
    tab_index = getattr(app, '_detail_tab', 0) if same_job else 0
    app._detail_job_key = job.get('_key')
    tabs = ttk.Notebook(app.details, height=300)
    tabs.pack(fill='both', expand=True)
    pages = {}
    for name in ('Overview', 'Application', 'Skills'):
        page = tk.Frame(tabs, bg=SURFACE, padx=2, pady=14)
        tabs.add(page, text=name)
        pages[name] = page
    tabs.select(min(tab_index, 2))
    tabs.bind('<<NotebookTabChanged>>', lambda _: setattr(app, '_detail_tab', tabs.index(tabs.select())))

    def field(parent, label, value):
        app.label(parent, label.upper(), 8, True, MUTED).pack(fill='x', pady=(9, 3))
        app.wrapped(parent, Literal(value) if value and label in ('Your notes', 'Recruiter', 'Contact') else value or 'Not provided', 10).pack(fill='x')

    overview = app.scroll(pages['Overview'], SURFACE)
    overview.pack(fill='both', expand=True)
    body = overview.body
    for label, command in (('Not relevant', app.feedback_dialog), ('Watch company', lambda: app.company_dialog(from_selected=True))):
        app.button(body, label, command).pack(fill='x', pady=(0, 7))
    info = tk.Frame(body, bg=BG, padx=12, pady=8)
    info.pack(fill='x', pady=(0, 12))
    app.wrapped(info, f'{experience_level(job)} · {job.get("site") or "Imported listing"}', 9, fg=MUTED).pack(fill='x')
    app.wrapped(info, f'Posted {job.get("date_posted") or "date unavailable"}', 9, fg=MUTED).pack(fill='x', pady=(4, 0))
    if job.get('_deadline'):
        origin = 'source' if job.get('_deadline_origin') == 'source' else 'your date'
        field(body, 'Application deadline', f'{job["_deadline"]} · {origin}')
    if job.get('min_amount') or job.get('max_amount'):
        field(body, 'Compensation', f'{job.get("min_amount", "")} – {job.get("max_amount", "")} '
              f'{job.get("currency", "")} / {job.get("interval") or "unspecified period"}')
    field(body, 'About the role', '')
    # Use one accessible, selectable text surface for long descriptions.
    body.winfo_children()[-1].destroy()
    text = tk.Text(body, bg=SURFACE, fg=TEXT, font=('Segoe UI', 10), wrap='word', height=12,
                   width=24, relief='flat', bd=0, highlightthickness=0, padx=0, pady=5)
    text.insert('1.0', job.get('description') or app.tr('Open the original posting for the complete requirements and application details.'))
    text.configure(state='disabled')
    text.pack(fill='both', expand=True)
    text.bind('<MouseWheel>', lambda e: (text.yview_scroll(-int(e.delta / 120), 'units'), 'break')[1])
    if app.view.get() in ('Search matches', 'New / unread'):
        evidence = relevance_evidence(job, app.query.get())
        if evidence:
            field(body, 'Why it matches', evidence)
    field(body, 'Posting availability', job.get('_availability', 'Unknown'))
    if job.get('_availability_note'):
        app.wrapped(body, Literal(job['_availability_note']), 9, fg=MUTED).pack(fill='x', pady=5)
    app.wrapped(body, 'Last checked: ' + (job.get('_checked_at') or 'never'), 8, fg=MUTED).pack(fill='x')

    tracking = app.scroll(pages['Application'], SURFACE)
    tracking.pack(fill='both', expand=True)
    body = tracking.body
    for label, key in (('Applied on', '_applied_on'), ('Recruiter', '_recruiter'), ('Contact', '_contact'),
                       ('Interview', '_interview_at'), ('Follow-up', '_follow_up')):
        if job.get(key):
            field(body, label, job[key])
    if not any(job.get(key) for key in ('_applied_on', '_recruiter', '_contact', '_interview_at', '_follow_up')):
        app.wrapped(body, 'Keep every step in one place.', 13, True).pack(fill='x', pady=(0, 8))
        app.wrapped(body, 'Add your application date, recruiter, interview, and next follow-up using Track / notes.',
                    10, fg=MUTED).pack(fill='x')
    if job.get('_notes'):
        field(body, 'Your notes', job['_notes'])
    tasks = app.store.tasks(job['_key'])
    rounds = app.store.interviews(job['_key'])
    app.wrapped(body, app.tr('{done}/{total} tasks completed · {rounds} interview rounds', done=sum(t['completed'] for t in tasks), total=len(tasks), rounds=len(rounds)), 9, fg=MUTED).pack(fill='x', pady=(12, 0))
    for label, command in (('Application checklist', app.task_dialog), ('Interview workspace', app.interview_dialog), ('Application documents', app.documents_dialog), ('Status history', app.application_history), ('Export application pack', app.application_pack_dialog)):
        app.button(body, label, command).pack(fill='x', pady=(14, 0))

    skills = app.scroll(pages['Skills'], SURFACE)
    skills.pack(fill='both', expand=True)
    body = skills.body
    app.button(body, 'Skill-gap trends', app.skill_trends_dialog).pack(fill='x', pady=(0, 12))
    result = app.score(job)
    if result['score'] is not None:
        app.wrapped(body, app.tr('{score}% skill overlap', score=result['score']), 20, True, PURPLE).pack(fill='x', pady=(0, 10))
        for label, values in (('Found in your profile', result['matched']), ('Not found in your profile', result['missing'])):
            field(body, label, ', '.join(values) or 'None identified')
        app.wrapped(body, result['explanation'], 9, fg=MUTED).pack(fill='x', pady=14)
        for name in result['matched']:
            app.wrapped(body, f'{name}: listing mentions {", ".join(result["job_evidence"][name])}; '
                        f'profile mentions {", ".join(result["profile_evidence"][name])}', 8, fg=MUTED).pack(fill='x', pady=3)
    else:
        app.wrapped(body, 'Make the match yours.', 15, True).pack(fill='x', pady=(0, 10))
        app.wrapped(body, 'Add your CV text and skills to see which keywords overlap with this role. '
                    'Matching runs locally on your computer.', 10, fg=MUTED).pack(fill='x')
        if result['mentioned']:
            field(body, 'Skills in this role', ', '.join(result['mentioned']))
        app.button(body, 'CV & skills profile', app.profile_dialog).pack(fill='x', pady=16)
