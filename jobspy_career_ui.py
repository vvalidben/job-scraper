"""Desktop views for the career workspace additions."""
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from jobspy_career import DOCUMENT_TYPES, calendar_text, detailed_match, parse_synonyms
from jobspy_services import STATUSES, read_profile, normalize
from jobspy_exports import export_stream
from jobspy_studio import BG, SURFACE, TEXT, MUTED, PURPLE
from jobspy_i18n import Literal


class CareerUI:
    def application_board(self):
        win = self.window('Application board', '1240x650')
        self.wrapped(win, 'Your application pipeline', 18, True).pack(fill='x', padx=20, pady=(16, 5))
        self.wrapped(win, 'All saved jobs, independent of search filters. Select a card, then choose its next status.', 10, fg=MUTED).pack(fill='x', padx=20)
        search = tk.Frame(win, bg=SURFACE)
        search.pack(fill='x', padx=20, pady=(12, 0))
        self.label(search, 'Find a job', 10, fg=MUTED).pack(side='left', padx=(0, 10))
        find = tk.StringVar()
        self.entry(search, find).pack(side='left', fill='x', expand=True)
        self.button(search, 'Clear', lambda: find.set('')).pack(side='right', padx=(8, 0))
        columns = tk.Frame(win, bg=SURFACE)
        columns.pack(fill='both', expand=True, padx=14, pady=12)
        boxes, rows = {}, {}
        chosen = {'key': None}
        selection_text = tk.StringVar(value='Select an opportunity')
        status = tk.StringVar(value='Applied')
        def choose(stage):
            selected = boxes[stage].curselection()
            if not selected:
                return
            job = rows[stage][selected[0]]
            chosen['key'] = job['_key']
            status.set(job['_status'])
            selection_text.set(f'{job["title"]} · {job.get("company", "")}')
            for other, box in boxes.items():
                if other != stage:
                    box.selection_clear(0, 'end')
        for index, stage in enumerate(STATUSES):
            columns.columnconfigure(index, weight=1, uniform='stage')
            frame = tk.Frame(columns, bg=BG, padx=6, pady=8)
            frame.grid(row=0, column=index, sticky='nsew', padx=4)
            label = self.label(frame, stage, 11, True, PURPLE)
            label.pack(fill='x', pady=(0, 8))
            box = tk.Listbox(frame, bg=BG, fg=TEXT, selectbackground=PURPLE, selectforeground=BG,
                             relief='flat', exportselection=False, width=15, activestyle='none')
            bar = ttk.Scrollbar(frame, command=box.yview)
            bar.pack(side='right', fill='y')
            box.configure(yscrollcommand=bar.set)
            box.pack(fill='both', expand=True)
            box.bind('<<ListboxSelect>>', lambda e, s=stage: choose(s))
            boxes[stage] = box
            box.stage_label = label
        columns.rowconfigure(0, weight=1)
        def refresh():
            jobs = self.store.jobs()
            query = normalize(find.get())
            for stage, box in boxes.items():
                stage_jobs = [j for j in jobs if j['_status'] == stage]
                rows[stage] = [j for j in stage_jobs if not query or query in normalize(' '.join(
                    str(j.get(k, '')) for k in ('title', 'company', 'location', '_notes', '_recruiter', '_contact')))]
                box.delete(0, 'end')
                for job in rows[stage]:
                    box.insert('end', f'{job["title"]} | {job.get("company", "")}')
                count = f'{len(rows[stage])}/{len(stage_jobs)}' if query else str(len(stage_jobs))
                box.stage_label.configure(text=f'{stage} ({count})')
            chosen['key'] = None
            selection_text.set('Select an opportunity')
        def move():
            if chosen['key']:
                self.store.annotate(chosen['key'], status=status.get())
                self.reload_jobs()
                refresh()
        def open_selected(callback=None):
            job = next((j for j in self.store.jobs() if j['_key'] == chosen['key']), None)
            if job:
                self.select(job)
                if callback:
                    callback()
                else:
                    win.destroy()
        footer = tk.Frame(win, bg=SURFACE, padx=20, pady=12)
        footer.pack(fill='x')
        selected_label = self.wrapped(footer, '', 10)
        selected_label.configure(textvariable=selection_text)
        selected_label.pack(fill='x', pady=(0, 8))
        primary = tk.Frame(footer, bg=SURFACE)
        primary.pack(fill='x')
        secondary = tk.Frame(footer, bg=SURFACE)
        secondary.pack(fill='x', pady=(7, 0))
        ttk.Combobox(primary, textvariable=status, values=STATUSES, state='readonly', width=21).pack(side='left')
        self.button(primary, 'Move to status', move, True).pack(side='left', padx=8)
        self.button(primary, 'Open job', open_selected).pack(side='left', padx=4)
        self.button(secondary, 'Track / notes', lambda: open_selected(self.tracker_dialog)).pack(side='left', padx=4)
        self.button(secondary, 'Documents', lambda: open_selected(self.documents_dialog)).pack(side='left', padx=4)
        self.button(secondary, 'History', lambda: open_selected(self.application_history)).pack(side='left', padx=4)
        self.button(secondary, 'Checklist', lambda: open_selected(self.task_dialog)).pack(side='left', padx=4)
        self.button(secondary, 'Interviews', lambda: open_selected(self.interview_dialog)).pack(side='left', padx=4)
        self.button(primary, 'Refresh', refresh).pack(side='right')
        win.board_boxes, win.board_status, win.board_move, win.board_find = boxes, status, move, find
        find.trace_add('write', lambda *_: refresh())
        refresh()
        return win

    def application_history(self):
        if not self.selected:
            messagebox.showinfo('Application history', 'Select a job first.', parent=self)
            return
        key = self.selected['_key']
        job = next((j for j in self.store.jobs() if j['_key'] == key), None)
        if not job:
            return
        win = self.window('Application history', '780x490')
        self.wrapped(win, Literal(job['title']), 17, True).pack(fill='x', padx=20, pady=(18, 5))
        self.wrapped(win, f'{job.get("company", "")} · Current status: {job["_status"]}', 10,
                     fg=PURPLE).pack(fill='x', padx=20, pady=(0, 5))
        if job['_applied_on']:
            self.wrapped(win, f'Applied on: {job["_applied_on"]}', 10, fg=MUTED).pack(fill='x', padx=20)
        frame = tk.Frame(win, bg=SURFACE)
        frame.pack(fill='both', expand=True, padx=20, pady=14)
        tree = ttk.Treeview(frame, columns=('when', 'before', 'after'), show='headings', selectmode='browse')
        for name, label, width in (('when', 'Changed at (local time)', 210),
                                   ('before', 'Previous status', 180), ('after', 'New status', 180)):
            tree.heading(name, text=label)
            tree.column(name, width=width, minwidth=100)
        bar = ttk.Scrollbar(frame, command=tree.yview)
        bar.pack(side='right', fill='y')
        tree.configure(yscrollcommand=bar.set)
        tree.pack(fill='both', expand=True)
        events = self.store.status_history(key)
        for event in events:
            try:
                when = datetime.fromisoformat(event['changed_at']).astimezone().strftime('%Y-%m-%d %H:%M:%S')
            except (ValueError, TypeError):
                when = event['changed_at']
            tree.insert('', 'end', values=(when, event['old_status'] or '', event['new_status']))
        note = ('Status changes are listed oldest first. Earlier changes from older versions cannot be reconstructed.'
                if events else 'No status changes recorded yet. Moving this job to another status will add an entry here.')
        self.wrapped(win, note, 9, fg=MUTED).pack(fill='x', padx=20, pady=(0, 16))
        win.history_tree = tree
        return win

    def documents_dialog(self):
        if not self.selected:
            messagebox.showinfo('Application documents', 'Select a job first.', parent=self)
            return
        job = dict(self.selected)
        win = self.window('Application documents', '820x490')
        self.wrapped(win, Literal(job['title']), 16, True).pack(fill='x', padx=20, pady=(18, 6))
        self.wrapped(win, 'Attach the exact files used for this application. Copies are saved in the workspace and included in backups. Original files stay untouched. Maximum 20 MB per file.', 10, fg=MUTED).pack(fill='x', padx=20, pady=6)
        frame = tk.Frame(win, bg=SURFACE)
        frame.pack(fill='both', expand=True, padx=20, pady=10)
        tree = ttk.Treeview(frame, columns=('kind', 'file', 'size', 'added'), show='headings', selectmode='browse')
        for name, label, width in (('kind', 'Type', 100), ('file', 'File', 290), ('size', 'Size', 80), ('added', 'Attached (UTC)', 170)):
            tree.heading(name, text=label)
            tree.column(name, width=width)
        bar = ttk.Scrollbar(frame, command=tree.yview)
        bar.pack(side='right', fill='y')
        tree.configure(yscrollcommand=bar.set)
        tree.pack(fill='both', expand=True)
        kind = tk.StringVar(value='CV')
        def refresh():
            tree.delete(*tree.get_children())
            for doc in self.store.documents(job['_key']):
                tree.insert('', 'end', iid=doc['id'], values=(doc['kind'], doc['filename'], f'{doc["size"] / 1024:.1f} KB', doc['added_at'][:19].replace('T', ' ')))
        def attach():
            path = filedialog.askopenfilename(parent=win, filetypes=[('Application documents', '*.pdf *.docx *.txt *.md')])
            if path:
                try:
                    self.store.add_document(job['_key'], path, kind.get())
                    refresh()
                except (ValueError, OSError) as exc:
                    messagebox.showerror('Could not attach document', str(exc), parent=win)
        def export():
            if not tree.selection():
                return
            identifier = tree.selection()[0]
            doc = next(d for d in self.store.documents(job['_key']) if d['id'] == identifier)
            path = filedialog.asksaveasfilename(parent=win, initialfile=doc['filename'], defaultextension=Path(doc['filename']).suffix)
            if path:
                try:
                    self.store.export_document(identifier, path)
                    self.status.set(f'Saved application document to {path}.')
                except (ValueError, OSError) as exc:
                    messagebox.showerror('Could not save document', str(exc), parent=win)
        def remove():
            if tree.selection() and messagebox.askyesno('Remove attachment', 'Remove this saved copy? Your original file is preserved.', parent=win):
                self.store.remove_document(tree.selection()[0])
                refresh()
        actions = tk.Frame(win, bg=SURFACE, padx=20, pady=16)
        actions.pack(fill='x')
        ttk.Combobox(actions, textvariable=kind, values=DOCUMENT_TYPES, state='readonly', width=14).pack(side='left')
        for label, callback in (('Attach file', attach), ('Save copy', export), ('Remove', remove)):
            self.button(actions, label, callback).pack(side='left', padx=6)
        win.document_tree, win.document_attach = tree, attach
        refresh()
        return win

    def manual_job_dialog(self):
        win = self.window('Add a job manually', '660x740')
        scroll = self.scroll(win, SURFACE)
        scroll.pack(fill='both', expand=True, padx=20, pady=16)
        frame = scroll.body
        self.wrapped(frame, 'Save an opportunity from anywhere', 18, True).pack(fill='x', pady=(0, 12))
        fields = {}
        for name, label in (('title', 'Job title *'), ('company', 'Company *'), ('location', 'Location'),
                            ('url', 'Posting URL (optional)'), ('deadline', 'Deadline (YYYY-MM-DD, optional)')):
            fields[name] = tk.StringVar()
            self.label(frame, label, fg=MUTED).pack(fill='x', pady=(8, 3))
            self.entry(frame, fields[name]).pack(fill='x')
        fields['job_type'] = tk.StringVar(value='Unspecified')
        self.label(frame, 'Job type', fg=MUTED).pack(fill='x', pady=(8, 3))
        ttk.Combobox(frame, textvariable=fields['job_type'], state='readonly', values=('Unspecified', 'Internship', 'Full-time', 'Part-time', 'Contract')).pack(fill='x')
        self.label(frame, 'Description / requirements', fg=MUTED).pack(fill='x', pady=(10, 4))
        description = tk.Text(frame, height=8, wrap='word', bg=BG, fg=TEXT, insertbackground=TEXT, relief='flat')
        description.pack(fill='both', expand=True)
        def save():
            try:
                values = {name: var.get() for name, var in fields.items()}
                if values['job_type'] == 'Unspecified':
                    values['job_type'] = ''
                key = self.store.add_manual_job(**values, description=description.get('1.0', 'end-1c'))
                self.reload_jobs()
                job = next(j for j in self.jobs if j['_key'] == key)
                self.select(job)
                self.status.set('Manual job saved. Search filters still apply to the results list.')
                win.destroy()
            except (ValueError, OSError) as exc:
                messagebox.showerror('Check job details', str(exc), parent=win)
        self.button(win, 'Save job', save, True).pack(fill='x', padx=20, pady=(0, 16))
        win.career_fields, win.career_save = fields, save
        return win

    def export_calendar(self):
        jobs = self.visible
        try:
            content, count = calendar_text(jobs, tasks=self.store.tasks(), interviews=self.store.interviews())
            if not count:
                messagebox.showinfo('Calendar export', 'No interview, follow-up or deadline dates in the current view.', parent=self)
                return
            path = filedialog.asksaveasfilename(parent=self, initialfile='jobspy-calendar.ics', defaultextension='.ics', filetypes=[('Calendar', '*.ics')])
            if path:
                with export_stream(path, self.store.path, binary=True) as stream:
                    stream.write(content.encode('utf-8'))
                self.status.set(f'Exported {count} calendar events. Interviews use local time and a one-hour duration.')
        except (ValueError, OSError) as exc:
            messagebox.showerror('Calendar export failed', str(exc), parent=self)

    def progress_dialog(self):
        win = self.window('Progress dashboard', '720x690')
        scroll = self.scroll(win, SURFACE)
        scroll.pack(fill='both', expand=True, padx=22, pady=18)
        frame = scroll.body
        def refresh():
            for child in frame.winfo_children():
                child.destroy()
            data = self.store.progress()
            self.wrapped(frame, 'Your job search progress', 20, True).pack(fill='x', pady=(0, 12))
            rate = f'{data["response_rate"]}%' if data['response_rate'] is not None else 'No applications yet'
            for label, value in (('Saved opportunities', data['total']), ('Applications this week', data['applications_week']),
                                 ('Interviews this week', data['interviews_week']), ('Interviews in the next 7 days', data['upcoming_interviews']),
                                 ('Follow-ups due / overdue', f'{data["followups_due"]} / {data["overdue_followups"]}'),
                                 ('Application tasks due', data['tasks_due']), ('Completed tasks', data['tasks_completed']),
                                 ('Recorded response rate', rate)):
                row = tk.Frame(frame, bg=BG, padx=12, pady=9)
                row.pack(fill='x', pady=3)
                self.label(row, label, 11).pack(side='left')
                self.label(row, str(value), 13, True, PURPLE).pack(side='right')
            self.wrapped(frame, 'Current application stages', 13, True).pack(fill='x', pady=(15, 6))
            for stage in STATUSES:
                self.wrapped(frame, f'{stage}: {data["statuses"].get(stage, 0)}', 10).pack(fill='x', pady=2)
            self.wrapped(frame, 'Week starts Monday. Applications use the applied-on date; interviews use their scheduled date. Response rate counts applications that have reached Interview, Offer or Rejected, based on current status or recorded changes. It reflects your tracking, not independently verified employer replies. Earlier status changes cannot be reconstructed.', 9, fg=MUTED).pack(fill='x', pady=14)
        self.button(win, 'Refresh dashboard', refresh).pack(fill='x', padx=22, pady=(0, 16))
        refresh()
        return win

    def profile_dialog(self):
        win = self.window('CV & skills profile', '820x780')
        tabs = ttk.Notebook(win)
        tabs.pack(fill='both', expand=True, padx=18, pady=16)
        cv_tab = tk.Frame(tabs, bg=SURFACE, padx=14, pady=14)
        skills_tab = tk.Frame(tabs, bg=SURFACE, padx=14, pady=14)
        tabs.add(cv_tab, text='CV text')
        tabs.add(skills_tab, text='Skills & synonyms')
        self.wrapped(cv_tab, 'Import or paste your CV', 18, True).pack(fill='x')
        self.wrapped(cv_tab, 'Saved locally. Matching uses equal-weight skill keywords and does not assess proficiency or eligibility.', 10, fg=MUTED).pack(fill='x', pady=8)
        text = tk.Text(cv_tab, bg=BG, fg=TEXT, insertbackground=TEXT, wrap='word', relief='flat')
        text.insert('1.0', self.profile)
        text.pack(fill='both', expand=True)
        def import_cv():
            path = filedialog.askopenfilename(parent=win, filetypes=[('CV documents', '*.txt *.md *.pdf *.docx')])
            if path:
                try:
                    value = read_profile(path)
                    text.delete('1.0', 'end')
                    text.insert('1.0', value)
                except Exception as exc:
                    messagebox.showerror('Could not read CV', str(exc), parent=win)
        self.button(cv_tab, 'Import CV', import_cv).pack(side='left', pady=(10, 0))
        self.button(cv_tab, 'Clear text', lambda: text.delete('1.0', 'end')).pack(side='left', padx=8, pady=(10, 0))
        self.wrapped(skills_tab, 'Add or correct your skills', 18, True).pack(fill='x')
        self.wrapped(skills_tab, 'Comma-separated skills you want counted alongside your CV text. Use the same names as the built-in skills or define new names below.', 10, fg=MUTED).pack(fill='x', pady=8)
        extras = tk.StringVar(value=', '.join(self.store.get('extra_skills', [])))
        self.entry(skills_tab, extras).pack(fill='x', pady=5)
        self.wrapped(skills_tab, 'Custom skills and synonyms', 14, True).pack(fill='x', pady=(18, 6))
        self.wrapped(skills_tab, 'One skill per line: Skill name = synonym; another synonym\nExample: Incident response = incident handling; réponse aux incidents\nCustom synonyms extend the built-in catalog. Matching ignores case and accents.', 10, fg=MUTED).pack(fill='x', pady=6)
        aliases = tk.Text(skills_tab, bg=BG, fg=TEXT, insertbackground=TEXT, wrap='word', relief='flat')
        aliases.insert('1.0', '\n'.join(f'{name} = {"; ".join(values)}' for name, values in self.store.get('skill_synonyms', {}).items()))
        aliases.pack(fill='both', expand=True, pady=8)
        def save():
            try:
                custom = parse_synonyms(aliases.get('1.0', 'end-1c'))
                added = list(dict.fromkeys(s.strip() for s in extras.get().split(',') if s.strip()))
                if len(added) > 200 or any(len(s) > 100 for s in added):
                    raise ValueError('Use up to 200 added skills, each at most 100 characters.')
                self.profile = text.get('1.0', 'end-1c')[:100_000]
                self.store.set('profile', self.profile)
                self.store.set('extra_skills', added)
                self.store.set('skill_synonyms', custom)
                self.skill_synonyms, self.extra_skills = custom, added
                self._matching.clear()
                self.render()
                win.destroy()
            except ValueError as exc:
                messagebox.showerror('Check skills', str(exc), parent=win)
        self.button(win, 'Save profile & skills', save, True).pack(fill='x', padx=18, pady=(0, 16))
        win.profile_text, win.profile_extras, win.profile_aliases, win.profile_save = text, extras, aliases, save
        return win
