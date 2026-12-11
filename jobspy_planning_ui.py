"""Application checklist, opportunity comparison and interview workspace dialogs."""
from datetime import date
import tkinter as tk
from tkinter import ttk, messagebox

from jobspy_planning import INTERVIEW_OUTCOMES, comparison_rows
from jobspy_i18n import Literal
from jobspy_studio import BG, SURFACE, TEXT, MUTED, PURPLE


class PlanningUI:
    def task_dialog(self):
        if not self.selected:
            messagebox.showinfo('Application checklist', 'Select a job first.', parent=self)
            return
        key = self.selected['_key']
        win = self.window('Application checklist', '850x650')
        self.wrapped(win, Literal(self.selected['title']), 17, True).pack(fill='x', padx=20, pady=(16, 6))
        self.wrapped(win, 'Plan the next steps for this application. Dates use YYYY-MM-DD; unfinished tasks due today or earlier receive reminders.', 10, fg=MUTED).pack(fill='x', padx=20)
        host = tk.Frame(win, bg=SURFACE)
        host.pack(fill='both', expand=True, padx=20, pady=12)
        tree = ttk.Treeview(host, columns=('done', 'title', 'due'), show='headings', selectmode='browse')
        for name, label, width in (('done', 'Status', 100), ('title', 'Task', 440), ('due', 'Due date', 130)):
            tree.heading(name, text=label)
            tree.column(name, width=width, minwidth=70)
        tree.tag_configure('overdue', foreground='#A46118')
        bar = ttk.Scrollbar(host, command=tree.yview)
        bar.pack(side='right', fill='y')
        tree.configure(yscrollcommand=bar.set)
        tree.pack(fill='both', expand=True)
        title, due, complete = tk.StringVar(), tk.StringVar(), tk.BooleanVar()
        selected = {'id': None}
        form = tk.Frame(win, bg=SURFACE, padx=20)
        form.pack(fill='x')
        form.columnconfigure(0, weight=1)
        self.label(form, 'Task title', fg=MUTED).grid(row=0, column=0, sticky='w')
        self.entry(form, title).grid(row=1, column=0, sticky='ew', padx=(0, 10))
        self.label(form, 'Due date (optional)', fg=MUTED).grid(row=0, column=1, sticky='w')
        self.entry(form, due).grid(row=1, column=1, sticky='ew')
        from jobspy_studio import Toggle
        Toggle(form, self, 'Completed', complete).grid(row=2, column=0, sticky='ew', pady=5)
        def reset():
            selected['id'] = None
            title.set('')
            due.set('')
            complete.set(False)
            tree.selection_remove(*tree.selection())
        def refresh():
            tree.delete(*tree.get_children())
            for task in self.store.tasks(key):
                state = 'Completed' if task['completed'] else ('Overdue' if task['due_on'] and task['due_on'] < date.today().isoformat() else 'To do')
                tree.insert('', 'end', iid=task['id'], values=(self.tr(state), task['title'], task['due_on']),
                    tags=('overdue',) if state == 'Overdue' else ())
        def choose(_=None):
            if not tree.selection():
                return
            task = next((t for t in self.store.tasks(key) if t['id'] == tree.selection()[0]), None)
            if task:
                selected['id'] = task['id']
                title.set(task['title'])
                due.set(task['due_on'])
                complete.set(bool(task['completed']))
        def save():
            try:
                self.store.save_task(key, title.get(), due.get(), complete.get(), selected['id'])
                reset()
                refresh()
                self.render()
            except ValueError as exc:
                messagebox.showerror('Check task', self.tr(str(exc)), parent=win)
        def remove():
            if selected['id'] and messagebox.askyesno('Remove task', 'Remove this task?', parent=win):
                self.store.remove_task(key, selected['id'])
                reset()
                refresh()
                self.render()
        def defaults():
            self.store.add_default_tasks(key)
            refresh()
            self.render()
        tree.bind('<<TreeviewSelect>>', choose)
        actions = tk.Frame(win, bg=SURFACE, padx=20, pady=14)
        actions.pack(fill='x')
        for label, callback in (('New task', reset), ('Save task', save), ('Remove', remove), ('Add starter checklist', defaults)):
            self.button(actions, label, callback, label == 'Save task').pack(side='left', padx=(0, 8))
        win.task_tree, win.task_fields, win.task_save, win.task_defaults = tree, (title, due, complete), save, defaults
        refresh()
        return win

    def interview_dialog(self):
        if not self.selected:
            messagebox.showinfo('Interview workspace', 'Select a job first.', parent=self)
            return
        key = self.selected['_key']
        win = self.window('Interview workspace', '900x800')
        self.wrapped(win, Literal(self.selected['title']), 17, True).pack(fill='x', padx=20, pady=(16, 5))
        self.wrapped(win, 'Keep each interview round, preparation questions, notes and feedback together. Times are local; this does not send invitations.', 10, fg=MUTED).pack(fill='x', padx=20)
        outer = tk.Frame(win, bg=SURFACE)
        outer.pack(fill='both', expand=True, padx=20, pady=12)
        scroll = self.scroll(outer, SURFACE)
        scroll.pack(fill='both', expand=True)
        frame = scroll.body
        tree = ttk.Treeview(frame, columns=('title', 'when', 'who', 'outcome'), show='headings', height=4, selectmode='browse')
        for name, label, width in (('title', 'Round', 210), ('when', 'Date and time', 160), ('who', 'Interviewer', 170), ('outcome', 'Outcome', 110)):
            tree.heading(name, text=label)
            tree.column(name, width=width, minwidth=80)
        tree.pack(fill='x', pady=(0, 12))
        selected = {'id': None}
        fields = {}
        form = tk.Frame(frame, bg=SURFACE)
        form.pack(fill='x')
        for column in (0, 1):
            form.columnconfigure(column, weight=1, uniform='interview-field')
        for index, (name, label) in enumerate((('title', 'Round title'), ('scheduled_at', 'Date and time (YYYY-MM-DD HH:MM)'),
            ('interviewer', 'Interviewer'), ('contact', 'Contact'), ('location', 'Location / meeting link'))):
            fields[name] = tk.StringVar()
            row, col = divmod(index, 2)
            self.label(form, label, fg=MUTED).grid(row=row*2, column=col, sticky='w', pady=(5, 2))
            self.entry(form, fields[name]).grid(row=row*2+1, column=col, sticky='ew', padx=(0, 10))
        fields['outcome'] = tk.StringVar(value='Scheduled')
        self.label(form, 'Outcome', fg=MUTED).grid(row=4, column=1, sticky='w', pady=(5, 2))
        ttk.Combobox(form, textvariable=fields['outcome'], values=INTERVIEW_OUTCOMES, state='readonly').grid(row=5, column=1, sticky='ew', padx=(0, 10))
        tabs = ttk.Notebook(frame)
        tabs.pack(fill='both', expand=True, pady=(14, 0))
        texts = {}
        for name, label in (('questions', 'Preparation questions'), ('notes', 'Notes'), ('feedback', 'Feedback')):
            page = tk.Frame(tabs, bg=SURFACE)
            tabs.add(page, text=label)
            box = tk.Text(page, bg=BG, fg=TEXT, insertbackground=TEXT, height=9, wrap='word', relief='flat')
            bar = ttk.Scrollbar(page, command=box.yview)
            bar.pack(side='right', fill='y')
            box.configure(yscrollcommand=bar.set)
            box.pack(fill='both', expand=True)
            texts[name] = box
        def reset():
            selected['id'] = None
            for name, variable in fields.items():
                variable.set('Scheduled' if name == 'outcome' else '')
            for box in texts.values():
                box.delete('1.0', 'end')
            tree.selection_remove(*tree.selection())
        def refresh():
            tree.delete(*tree.get_children())
            for item in self.store.interviews(key):
                tree.insert('', 'end', iid=item['id'], values=(item['title'], item['scheduled_at'], item['interviewer'], self.tr(item['outcome'])))
        def choose(_=None):
            if not tree.selection():
                return
            item = next((r for r in self.store.interviews(key) if r['id'] == tree.selection()[0]), None)
            if item:
                selected['id'] = item['id']
                for name, variable in fields.items():
                    variable.set(item[name])
                for name, box in texts.items():
                    box.delete('1.0', 'end')
                    box.insert('1.0', item[name])
        def save():
            try:
                self.store.save_interview(key, **{name: var.get() for name, var in fields.items()},
                    **{name: box.get('1.0', 'end-1c') for name, box in texts.items()}, identifier=selected['id'])
                reset()
                refresh()
                self.render()
            except ValueError as exc:
                messagebox.showerror('Check interview', self.tr(str(exc)), parent=win)
        def remove():
            if selected['id'] and messagebox.askyesno('Remove interview', 'Remove this interview round?', parent=win):
                self.store.remove_interview(key, selected['id'])
                reset()
                refresh()
                self.render()
        tree.bind('<<TreeviewSelect>>', choose)
        footer = tk.Frame(win, bg=SURFACE, padx=20, pady=14)
        footer.pack(fill='x')
        for label, callback in (('New round', reset), ('Save round', save), ('Remove', remove)):
            self.button(footer, label, callback, label == 'Save round').pack(side='left', padx=(0, 8))
        win.interview_tree, win.interview_fields, win.interview_texts, win.interview_save = tree, fields, texts, save
        refresh()
        return win

    def compare_dialog(self):
        win = self.window('Compare opportunities', '940x650')
        self.wrapped(win, 'Choose 2–4 opportunities', 18, True).pack(fill='x', padx=20, pady=(16, 6))
        self.wrapped(win, 'Compare jobs from your entire saved library, independent of current search filters.', 10, fg=MUTED).pack(fill='x', padx=20)
        find = tk.StringVar()
        self.entry(win, find).pack(fill='x', padx=20, pady=12)
        frame = tk.Frame(win, bg=SURFACE)
        frame.pack(fill='both', expand=True, padx=20)
        tree = ttk.Treeview(frame, columns=('title', 'company', 'location'), show='headings', selectmode='extended')
        for name, label, width in (('title', 'Job title', 360), ('company', 'Company', 230), ('location', 'Location', 160)):
            tree.heading(name, text=label)
            tree.column(name, width=width)
        bar = ttk.Scrollbar(frame, command=tree.yview)
        bar.pack(side='right', fill='y')
        tree.configure(yscrollcommand=bar.set)
        tree.pack(fill='both', expand=True)
        chosen, refreshing = set(), {'value': False}
        count = tk.StringVar()
        self.label(win, '', fg=MUTED, textvariable=count).pack(fill='x', padx=20, pady=8)
        def selection(_=None):
            if refreshing['value']:
                return
            shown = set(tree.get_children())
            chosen.difference_update(shown)
            chosen.update(tree.selection())
            count.set(self.tr('{count} selected', count=len(chosen)))
        def refresh(*_):
            from jobspy_services import normalize
            refreshing['value'] = True
            tree.delete(*tree.get_children())
            query = normalize(find.get())
            for job in self.store.jobs():
                if not query or query in normalize(' '.join(job.get(k, '') for k in ('title', 'company', 'location'))):
                    tree.insert('', 'end', iid=job['_key'], values=(job['title'], job.get('company', ''), job.get('location', '')))
                    if job['_key'] in chosen:
                        tree.selection_add(job['_key'])
            refreshing['value'] = False
            count.set(self.tr('{count} selected', count=len(chosen)))
        def show():
            selection()
            jobs = [j for j in self.store.jobs() if j['_key'] in chosen]
            if not 2 <= len(jobs) <= 4:
                messagebox.showinfo('Compare opportunities', 'Choose between 2 and 4 jobs.', parent=win)
                return
            view = self.window('Opportunity comparison', '1160x780')
            self.wrapped(view, 'Your opportunities, side by side', 18, True).pack(fill='x', padx=20, pady=(16, 6))
            self.wrapped(view, 'Salary stays in its original currency and period. Skill overlap is keyword matching, not a hiring prediction.', 10, fg=MUTED).pack(fill='x', padx=20)
            host = tk.Frame(view, bg=SURFACE)
            host.pack(fill='both', expand=True, padx=20, pady=14)
            canvas = tk.Canvas(host, bg=SURFACE, bd=0, highlightthickness=0)
            vertical = ttk.Scrollbar(host, orient='vertical', command=canvas.yview)
            horizontal = ttk.Scrollbar(host, orient='horizontal', command=canvas.xview)
            vertical.pack(side='right', fill='y')
            horizontal.pack(side='bottom', fill='x')
            canvas.configure(xscrollcommand=horizontal.set, yscrollcommand=vertical.set)
            canvas.pack(fill='both', expand=True)
            body = tk.Frame(canvas, bg=SURFACE)
            canvas.create_window((0, 0), window=body, anchor='nw')
            body.bind('<Configure>', lambda _: canvas.configure(scrollregion=canvas.bbox('all')))
            canvas.bind('<MouseWheel>', lambda e: (canvas.yview_scroll(-int(e.delta/120), 'units'), 'break')[1])
            rows = comparison_rows(jobs, self.score)
            for r, (label, values) in enumerate(rows):
                tk.Label(body, text=self.tr(label), font=('Segoe UI', 10, 'bold'), bg=BG, fg=PURPLE,
                    width=19, wraplength=150, anchor='nw', justify='left', padx=12, pady=12).grid(row=r, column=0, sticky='nsew', padx=1, pady=1)
                for c, value in enumerate(values, 1):
                    # Only enumerated fields are translated; employers, notes and skill names remain literal.
                    if label in ('Work arrangement', 'Experience', 'Application status', 'Posting availability') or value in ('Not provided', 'Add your CV / skills', 'None identified', 'No notes yet'):
                        value = self.tr(value)
                    cell = tk.Label(body, text=Literal(value), font=('Segoe UI', 10), bg=BG if r % 2 else SURFACE,
                        fg=TEXT, width=33, wraplength=250, anchor='nw', justify='left', padx=12, pady=12)
                    cell._literal_text = True
                    cell.grid(row=r, column=c, sticky='nsew', padx=1, pady=1)
            view.comparison_jobs, view.comparison_rows = jobs, rows
            return view
        tree.bind('<<TreeviewSelect>>', selection)
        find.trace_add('write', refresh)
        self.button(win, 'Compare selected jobs', show, True).pack(fill='x', padx=20, pady=(0, 16))
        win.compare_tree, win.compare_show, win.compare_find = tree, show, find
        refresh()
        return win
