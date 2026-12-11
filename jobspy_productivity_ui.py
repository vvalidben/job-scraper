"""Daily actions, relevance feedback, company research, packs and skill insights."""
from datetime import date
import re
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import webbrowser

from jobspy_productivity import (FEEDBACK_REASONS, REASON_FIELDS, COMPANY_STAGES,
    preference_value, feedback_allows, skill_gap_trends)
from jobspy_services import normalize
from jobspy_i18n import Literal
from jobspy_studio import SURFACE, BG, TEXT, MUTED, PURPLE, Toggle


def table(app, parent, columns, height=None, selectmode='browse'):
    frame = tk.Frame(parent, bg=SURFACE)
    frame.pack(fill='both', expand=True)
    options = dict(columns=tuple(name for name, _, _ in columns), show='headings', selectmode=selectmode)
    if height:
        options['height'] = height
    tree = ttk.Treeview(frame, **options)
    for name, label, width in columns:
        tree.heading(name, text=label)
        tree.column(name, width=width, minwidth=75)
    bar = ttk.Scrollbar(frame, command=tree.yview)
    bar.pack(side='right', fill='y')
    tree.configure(yscrollcommand=bar.set)
    tree.pack(fill='both', expand=True)
    return tree


class ProductivityUI:
    def feedback_context(self, settings=None):
        if settings is not None:
            return settings.get('query', ''), settings.get('feedback_preset', '')
        query = self.query.get()
        name = self.preset_name.get()
        preset = next((p for p in self.store.presets() if p['name'] == name and normalize(p['settings'].get('query', '')) == normalize(query)), None)
        return query, name if preset else ''

    def relevant_after_feedback(self, job, settings=None):
        query, preset = self.feedback_context(settings)
        return feedback_allows(job, self.store.feedback(query, preset))

    def today_dialog(self):
        win = self.window('Today dashboard', '1100x700')
        self.wrapped(win, 'Your next actions', 20, True).pack(fill='x', padx=20, pady=(16, 6))
        self.wrapped(win, 'Across your whole workspace: overdue tasks, today’s interviews, due follow-ups, company actions and deadlines within 3 days. Rejected and archived jobs are excluded.', 10, fg=MUTED).pack(fill='x', padx=20)
        summary = tk.StringVar()
        self.label(win, '', 10, fg=PURPLE, textvariable=summary).pack(fill='x', padx=20, pady=10)
        host = tk.Frame(win, bg=SURFACE)
        host.pack(fill='both', expand=True, padx=20)
        tree = table(self, host, (('kind','Action',140),('due','Due',150),('title','Next step',240),('job','Job title',240),('company','Company',170)))
        tree.tag_configure('overdue', foreground='#A46118')
        items = {}
        def refresh():
            tree.delete(*tree.get_children())
            items.clear()
            for index, item in enumerate(self.store.today_agenda()):
                identifier = str(index)
                items[identifier] = item
                tree.insert('', 'end', iid=identifier, values=(self.tr(item['kind']), item['due'], item['title'], item['job_title'], item['company']),
                    tags=('overdue',) if item['due'][:10] < date.today().isoformat() else ())
            summary.set(self.tr('{count} actions need your attention', count=len(items)) if items else self.tr('You are up to date. No actions are due.'))
        def selected():
            return items.get(tree.selection()[0]) if tree.selection() else None
        def open_item():
            item = selected()
            if not item:
                return
            if item['kind'] == 'Company action':
                return self.company_dialog(identifier=item['id'])
            job = next((j for j in self.store.jobs() if j['_key'] == item['job_key']), None)
            if job:
                self.select(job)
                if item['kind'] == 'Task':
                    dialog = self.task_dialog()
                    if dialog.task_tree.exists(item['id']):
                        dialog.task_tree.selection_set(item['id'])
                        dialog.task_tree.see(item['id'])
                        dialog.task_tree.event_generate('<<TreeviewSelect>>')
                    return dialog
                if item['kind'] == 'Interview' and item['record']:
                    dialog = self.interview_dialog()
                    if dialog.interview_tree.exists(item['id']):
                        dialog.interview_tree.selection_set(item['id'])
                        dialog.interview_tree.see(item['id'])
                        dialog.interview_tree.event_generate('<<TreeviewSelect>>')
                    return dialog
                return self.tracker_dialog()
        def complete():
            item = selected()
            if not item:
                return
            if item['kind'] == 'Deadline' or (item['kind'] == 'Interview' and not item['record']):
                open_item()
                return
            self.store.complete_agenda_item(item)
            refresh()
            self.reload_jobs()
        footer = tk.Frame(win, bg=SURFACE, padx=20, pady=16)
        footer.pack(fill='x')
        for label, callback in (('Open action', open_item), ('Mark done', complete), ('Refresh', refresh)):
            self.button(footer, label, callback, label == 'Open action').pack(side='left', padx=(0, 8))
        self.wrapped(win, 'Mark done completes a task or interview round, or clears a due follow-up. Deadlines and older interview dates open their tracker for review.', 9, fg=MUTED).pack(fill='x', padx=20, pady=(0, 14))
        tree.bind('<Double-1>', lambda _: open_item())
        win.agenda_tree, win.agenda_items, win.agenda_refresh, win.agenda_complete, win.agenda_open = tree, items, refresh, complete, open_item
        refresh()
        return win

    def feedback_dialog(self):
        job = dict(self.selected) if self.selected else None
        query, preset = self.feedback_context()
        win = self.window('Search relevance feedback', '910x730')
        self.wrapped(win, 'Make this search more useful', 20, True).pack(fill='x', padx=20, pady=(16, 6))
        self.label(win, 'Saved search' if preset else 'Search focus', 9, True, fg=MUTED).pack(fill='x', padx=20)
        self.wrapped(win, Literal(preset or query), 12, True).pack(fill='x', padx=20, pady=5)
        self.wrapped(win, 'Feedback hides the selected posting from this search and its new-job alerts. Saved library, favorites and tracked applications keep the job. Remove feedback below to undo it.', 10, fg=MUTED).pack(fill='x', padx=20, pady=(0, 10))
        form = tk.Frame(win, bg=SURFACE, padx=20)
        form.pack(fill='x')
        self.wrapped(form, Literal(job['title']) if job else 'Select a job to add feedback.', 12, True).pack(fill='x', pady=5)
        reason = tk.StringVar(value=FEEDBACK_REASONS[0])
        ttk.Combobox(form, textvariable=reason, values=FEEDBACK_REASONS, state='readonly').pack(fill='x')
        generalized = tk.BooleanVar(value=False)
        Toggle(form, self, 'Also exclude matching future postings', generalized, height=40).pack(fill='x', pady=5)
        field_label, value = tk.StringVar(), tk.StringVar()
        self.label(form, '', fg=MUTED, textvariable=field_label).pack(fill='x')
        self.entry(form, value).pack(fill='x', pady=4)
        self.wrapped(form, 'Optional: review or replace the value above. It matches a whole phrase in that field only. Leave the switch off to hide just this posting.', 9, fg=MUTED).pack(fill='x', pady=5)
        def change_reason(*_):
            field = REASON_FIELDS[reason.get()]
            field_label.set(self.tr('Exclude value in: {field}', field=self.tr(dict(title='Job title',experience='Experience',location='Location',job_type='Job type')[field])))
            value.set(preference_value(job, field)[:300] if job else '')
        reason.trace_add('write', change_reason)
        change_reason()
        host = tk.Frame(win, bg=SURFACE)
        host.pack(fill='both', expand=True, padx=20, pady=10)
        tree = table(self, host, (('title','Hidden posting',280),('reason','Reason',160),('field','Field',110),('value','Excluded value',220)), height=5)
        def refresh():
            tree.delete(*tree.get_children())
            jobs = {j['_key']: j for j in self.store.jobs()}
            for rule in self.store.feedback(query, preset):
                tree.insert('', 'end', iid=rule['id'], values=(jobs.get(rule['job_key'], {}).get('title', ''), self.tr(rule['reason']),
                    self.tr(dict(job='This posting only',title='Job title',experience='Experience',location='Location',job_type='Job type')[rule['field']]), rule['value']))
        def save():
            if not job:
                return
            try:
                excluded = value.get().strip() if generalized.get() else ''
                if generalized.get() and not excluded:
                    raise ValueError('Enter a value to exclude, or turn off the future-postings switch.')
                self.store.save_feedback(job['_key'], query, reason.get(), excluded, preset)
                self.render()
                refresh()
            except ValueError as exc:
                messagebox.showerror('Check relevance feedback', str(exc), parent=win)
        def remove():
            for identifier in tree.selection():
                self.store.remove_feedback(identifier, query, preset)
            self.render()
            refresh()
        footer = tk.Frame(win, bg=SURFACE, padx=20, pady=14)
        footer.pack(fill='x')
        save_button = self.button(footer, 'Save feedback', save, True)
        save_button.pack(side='left')
        if not job:
            save_button.configure(state='disabled')
        self.button(footer, 'Remove selected feedback', remove).pack(side='left', padx=8)
        win.feedback_reason, win.feedback_generalize, win.feedback_value = reason, generalized, value
        win.feedback_tree, win.feedback_save, win.feedback_remove = tree, save, remove
        refresh()
        return win

    def application_pack_dialog(self):
        if not self.selected:
            messagebox.showinfo('Export application pack', 'Select a job first.', parent=self)
            return
        job = dict(self.selected)
        slug = re.sub(r'[^\w-]+', '-', job['title'], flags=re.UNICODE).strip('-')[:60] or 'application'
        destination = filedialog.asksaveasfilename(parent=self, initialfile='application-' + slug + '.zip', defaultextension='.zip', filetypes=[('Application pack', '*.zip')])
        if not destination:
            return
        try:
            count = self.store.export_application_pack(job['_key'], destination)
            self.status.set(self.tr('Application pack saved with {count} attachments: {path}', count=count, path=destination))
        except (OSError, ValueError) as exc:
            messagebox.showerror('Application pack export failed', str(exc), parent=self)

    def company_dialog(self, identifier=None, from_selected=False):
        win = self.window('Company watchlist', '980x850')
        self.wrapped(win, 'Keep your target employers close', 20, True).pack(fill='x', padx=20, pady=(16, 6))
        self.wrapped(win, 'Save employer links, contacts, research and next actions. Career pages open in your browser; this watchlist does not monitor them automatically.', 10, fg=MUTED).pack(fill='x', padx=20)
        outer = self.scroll(win, SURFACE)
        outer.pack(fill='both', expand=True, padx=20, pady=12)
        body = outer.body
        find = tk.StringVar()
        self.entry(body, find).pack(fill='x', pady=(0, 8))
        tree = table(self, body, (('name','Company',270),('stage','Stage',140),('due','Follow-up',120),('jobs','Saved jobs',90)), height=5)
        selected = {'id': None}
        form = tk.Frame(body, bg=SURFACE)
        form.pack(fill='x', pady=10)
        for c in (0, 1):
            form.columnconfigure(c, weight=1, uniform='company-field')
        fields = {}
        labels = (('name','Company name'),('stage','Stage'),('website','Website'),('careers_url','Careers page'),
            ('contact','Contact / recruiter'),('next_action','Next action'),('follow_up','Follow-up date (YYYY-MM-DD)'))
        for index, (name, label) in enumerate(labels):
            row, col = divmod(index, 2)
            fields[name] = tk.StringVar(value='Researching' if name == 'stage' else '')
            self.label(form, label, fg=MUTED, wraplength=370).grid(row=row*2,column=col,sticky='w',pady=(5, 2))
            control = ttk.Combobox(form,textvariable=fields[name],values=COMPANY_STAGES,state='readonly') if name == 'stage' else self.entry(form,fields[name])
            control.grid(row=row*2+1,column=col,sticky='ew',padx=(0, 10))
        self.label(body, 'Research notes', fg=MUTED).pack(fill='x')
        notes = tk.Text(body, bg=BG, fg=TEXT, insertbackground=TEXT, height=7, wrap='word', relief='flat')
        notes.pack(fill='both', expand=True)
        matched = tk.StringVar()
        self.label(body, '', fg=PURPLE, textvariable=matched).pack(fill='x', pady=7)
        def refresh(*_):
            tree.delete(*tree.get_children())
            query = normalize(find.get())
            jobs = self.store.jobs()
            for item in self.store.companies():
                if query and query not in normalize(' '.join(item[k] for k in ('name','contact','notes','next_action'))):
                    continue
                count = sum(normalize(j.get('company', '')) == normalize(item['name']) for j in jobs)
                tree.insert('', 'end', iid=item['id'], values=(item['name'], self.tr(item['stage']), item['follow_up'], count))
        def load(item):
            selected['id'] = item['id']
            for name, var in fields.items():
                var.set(item[name])
            notes.delete('1.0', 'end')
            notes.insert('1.0', item['notes'])
            matched.set(self.tr('Company details saved locally.'))
        def choose(_=None):
            if tree.selection():
                item = next((c for c in self.store.companies() if c['id'] == tree.selection()[0]), None)
                if item:
                    load(item)
        def new():
            selected['id'] = None
            for name, var in fields.items():
                var.set('Researching' if name == 'stage' else '')
            notes.delete('1.0', 'end')
            matched.set('')
            tree.selection_remove(*tree.selection())
        def save():
            try:
                saved = self.store.save_company(**{name:var.get() for name,var in fields.items()}, notes=notes.get('1.0','end-1c'), identifier=selected['id'])
                find.set('')
                refresh()
                tree.selection_set(saved)
                tree.see(saved)
                selected['id'] = saved
                matched.set(self.tr('Company saved.'))
            except ValueError as exc:
                messagebox.showerror('Check company details', str(exc), parent=win)
        def remove():
            if selected['id'] and messagebox.askyesno('Remove company', 'Remove this company from your watchlist? Saved jobs are preserved.', parent=win):
                self.store.remove_company(selected['id'])
                new()
                refresh()
        def open_link(field):
            from jobspy_services import canonical_url
            url = fields[field].get().strip()
            if url and canonical_url(url):
                webbrowser.open(url)
        footer = tk.Frame(win, bg=SURFACE, padx=20, pady=14)
        footer.pack(fill='x')
        for label, callback in (('New company',new),('Save company',save),('Remove',remove),('Open website',lambda:open_link('website')),('Open careers page',lambda:open_link('careers_url'))):
            self.button(footer,label,callback,label=='Save company').pack(side='left',padx=(0, 7))
        tree.bind('<<TreeviewSelect>>',choose)
        find.trace_add('write',refresh)
        refresh()
        if from_selected and self.selected:
            name = self.selected.get('company', '')
            existing = next((c for c in self.store.companies() if normalize(c['name']) == normalize(name)), None)
            if existing:
                identifier = existing['id']
            else:
                fields['name'].set(name)
        if identifier:
            item = next((c for c in self.store.companies() if c['id'] == identifier), None)
            if item:
                load(item)
                tree.selection_set(identifier)
                tree.see(identifier)
        win.company_tree, win.company_fields, win.company_notes, win.company_save = tree, fields, notes, save
        win.company_find, win.company_new = find, new
        return win

    def skill_trends_dialog(self):
        win = self.window('Skill-gap trends', '1050x700')
        self.wrapped(win, 'Choose what to learn next', 20, True).pack(fill='x', padx=20, pady=(16, 6))
        self.wrapped(win, 'Skills missing from your CV / added skills across all pages of the current view. Each posting counts once per skill. These are recognized keywords, not verified requirements or proficiency assessments.', 10, fg=MUTED).pack(fill='x', padx=20)
        summary = tk.StringVar()
        self.label(win, '', fg=PURPLE, textvariable=summary).pack(fill='x', padx=20, pady=10)
        split = tk.PanedWindow(win, orient='horizontal', bg=SURFACE, sashwidth=10, bd=0)
        split.pack(fill='both', expand=True, padx=20)
        left, right = tk.Frame(split,bg=SURFACE), tk.Frame(split,bg=SURFACE)
        split.add(left, minsize=310, stretch='always')
        split.add(right, minsize=360, stretch='always')
        tree = table(self,left,(('skill','Missing skill',200),('count','Postings',85),('percent','Share of view',110)))
        examples = table(self,right,(('title','Example job',240),('company','Company',170)))
        rows, jobs = {}, {}
        def refresh():
            tree.delete(*tree.get_children())
            examples.delete(*examples.get_children())
            rows.clear()
            jobs.clear()
            if not self.profile.strip() and not self.extra_skills:
                summary.set(self.tr('Add your CV or skills profile before analyzing gaps.'))
                return
            result = skill_gap_trends(list(self.visible), self.score)
            summary.set(self.tr('{total} postings in view · {analyzed} contain recognized skills', total=result['total'], analyzed=result['analyzed']))
            if not result['rows']:
                summary.set(summary.get() + ' · ' + self.tr('No missing skills identified.'))
            for index,item in enumerate(result['rows']):
                identifier = str(index)
                rows[identifier] = item
                tree.insert('', 'end', iid=identifier, values=(item['skill'],item['count'],str(item['percent'])+'%'))
        def choose(_=None):
            examples.delete(*examples.get_children())
            jobs.clear()
            if tree.selection():
                for job in rows[tree.selection()[0]]['jobs']:
                    jobs[job['_key']] = job
                    examples.insert('', 'end', iid=job['_key'], values=(job['title'],job.get('company','')))
        def open_job():
            if examples.selection():
                job = next((j for j in self.store.jobs() if j['_key'] == examples.selection()[0]), None)
                if job:
                    self.select(job)
        tree.bind('<<TreeviewSelect>>', choose)
        examples.bind('<Double-1>', lambda _: open_job())
        footer = tk.Frame(win,bg=SURFACE,padx=20,pady=16)
        footer.pack(fill='x')
        for label,callback in (('Refresh current view',refresh),('Open example job',open_job),('CV & skills profile',self.profile_dialog)):
            self.button(footer,label,callback).pack(side='left',padx=(0,8))
        win.trends_tree,win.trends_examples,win.trends_refresh = tree,examples,refresh
        refresh()
        return win
