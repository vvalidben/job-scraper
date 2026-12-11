"""The Studio workspace shell: focused discovery, navigation and search settings."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from jobspy_icons import draw_icon
from jobspy_services import STATUSES
from jobspy_studio import (Action, Hero, Metric, SearchPulse, Toggle, rounded, mix,
                           BG, SURFACE, RAISED, EDGE, TEXT, MUTED, PURPLE, LIME)

RAIL = '#132D26'
RAIL_HOVER = '#1D3B31'
RAIL_ACTIVE = '#294C3E'
RAIL_TEXT = '#ECF2E9'
RAIL_MUTED = '#A5BCAF'

VIEWS = ('Search matches', 'Saved library', 'New / unread', 'Favorites',
         'Tracked applications', 'Upcoming deadlines', 'Follow-ups due',
         'Upcoming interviews', 'Closed postings')


class RailButton(tk.Canvas):
    """Keyboard-accessible navigation with a short, interruptible hover transition."""
    def __init__(self, parent, app, text, icon, command, *, primary=False):
        super().__init__(parent, width=176, height=42, bg=RAIL, bd=0,
                         highlightthickness=0, takefocus=1, cursor='hand2')
        self.app, self.text, self.icon, self.command = app, text, icon, command
        self.selected, self.focused, self.hover, self.count = False, False, 0., None
        self.primary = primary
        self.bind('<Configure>', lambda _: self.draw())
        self.bind('<Enter>', lambda _: self.over(1))
        self.bind('<Leave>', lambda _: self.over(0))
        self.bind('<FocusIn>', lambda _: self.focus(True))
        self.bind('<FocusOut>', lambda _: self.focus(False))
        self.bind('<Button-1>', self.invoke)
        self.bind('<Return>', self.invoke)
        self.bind('<space>', self.invoke)

    def focus(self, value):
        self.focused = value
        self.draw()

    def over(self, target):
        start = self.hover
        self.app.motion.animate((self, 'rail-hover'), .16,
                                lambda t: self.set_hover(start + (target-start)*t))

    def set_hover(self, value):
        self.hover = value
        self.draw()

    def invoke(self, _=None):
        self.focus_set()
        self.command()
        return 'break'

    def draw(self):
        self.delete('all')
        w, h = self.winfo_width(), self.winfo_height()
        base = '#CBE9B4' if self.primary else (RAIL_ACTIVE if self.selected else RAIL)
        color = mix(base, '#D9F1C8' if self.primary else RAIL_HOVER, self.hover)
        rounded(self, 1, 1, w-1, h-1, 10, fill=color,
                outline='#B7D99D' if self.focused else color)
        ink = RAIL if self.primary else (RAIL_TEXT if self.selected or self.hover else RAIL_MUTED)
        draw_icon(self, self.icon, 13, h/2-9, size=18, color=ink, width=1.65)
        self.create_text(42, h/2, anchor='w', text=self.text, fill=ink, width=max(70, w-67),
                         font=('Segoe UI', 10, 'bold' if self.selected or self.primary else 'normal'))
        if self.count is not None and w > 150:
            self.create_text(w-13, h/2, anchor='e', text=str(self.count),
                             fill=RAIL_TEXT if self.selected else RAIL_MUTED,
                             font=('Segoe UI', 8))

    def destroy(self):
        self.app.motion.cancel((self, 'rail-hover'))
        super().destroy()


def _entry_widget(frame):
    return next((child for child in frame.winfo_children() if isinstance(child, tk.Entry)), None)


def _build_settings(app):
    """Keep the panel alive when closed so saved-search widgets stay available."""
    win = tk.Toplevel(app)
    win.withdraw()
    win.title('Search settings · JobSpy Studio')
    win.configure(bg=BG)
    win.transient(app)
    win.geometry('480x680')
    win.minsize(390, 420)
    win.protocol('WM_DELETE_WINDOW', win.withdraw)
    win.bind('<Escape>', lambda _: (win.withdraw(), 'break')[1])
    header = tk.Frame(win, bg=SURFACE, padx=24, pady=20)
    header.pack(fill='x')
    app.label(header, 'Shape your search', 20, True).pack(fill='x')
    app.label(header, 'Choose where and how to look.', 10, fg=MUTED).pack(fill='x', pady=(5, 0))
    bottom = tk.Frame(win, bg=SURFACE, padx=22, pady=14)
    bottom.pack(side='bottom', fill='x')
    Action(bottom, app, 'Done', win.withdraw, primary=True, compact=True).pack(side='right')
    Action(bottom, app, 'Advanced filters', app.filters_dialog, compact=True).pack(side='left')
    app.filter_scroll = app.scroll(win, BG)
    app.filter_scroll.pack(fill='both', expand=True, padx=(22, 12), pady=12)
    form = app.filter_scroll.body

    def section(title, description=''):
        app.label(form, title, 12, True).pack(fill='x', pady=(15, 5))
        if description:
            app.label(form, description, 9, fg=MUTED, wraplength=360,
                      justify='left').pack(fill='x', pady=(0, 7))

    section('Locations', 'Search up to 10 cities across Morocco.')
    for city, variable in app.cities.items():
        Toggle(form, app, city, variable).pack(fill='x')
    app.label(form, 'Other cities, separated with commas', 9, fg=MUTED).pack(fill='x', pady=(9, 5))
    app.entry(form, app.extra_cities).pack(fill='x', padx=(0, 8))
    section('Job boards')
    for name, variable in app.sites.items():
        Toggle(form, app, name.title(), variable).pack(fill='x')
    section('Opportunity type')
    Toggle(form, app, 'Internships / stages only', app.internships, app.reset_view).pack(fill='x')
    for label, variable, values in (
            ('Posted', app.age, ('Any time', 'Past 24 hours', 'Past 7 days', 'Past 30 days')),
            ('Results per board and city', app.limit, ('10', '20', '30', '50'))):
        app.label(form, label, 9, fg=MUTED).pack(fill='x', pady=(10, 5))
        ttk.Combobox(form, textvariable=variable, values=values, state='readonly',
                     style='Studio.TCombobox').pack(fill='x', padx=(0, 8))
    section('Search intelligence', 'Separate search focuses with ; to search several topics.')
    Toggle(form, app, 'Expand related keywords', app.expand).pack(fill='x')
    Toggle(form, app, 'Fetch full descriptions', app.details_enabled).pack(fill='x')
    section('Saved searches', 'Keep a search or schedule it to run again.')
    app.preset_combo = ttk.Combobox(form, textvariable=app.preset_name, state='readonly',
                                    style='Studio.TCombobox')
    app.preset_combo._literal_values = True
    app.preset_combo.pack(fill='x', padx=(0, 8), pady=(0, 7))
    for label, callback in (('Load saved search', app.load_preset),
                            ('Save / schedule search', app.save_preset),
                            ('Manage schedules', app.manage_presets),
                            ('Retry failed sources', app.retry_failed)):
        Action(form, app, label, callback, compact=True).pack(fill='x', padx=(0, 8), pady=3)
    section('Notifications')
    Toggle(form, app, 'Job & reminder notifications', app.notifications,
           app.save_notifications).pack(fill='x')
    Action(form, app, 'Background & notifications', app.background_dialog,
           compact=True).pack(fill='x', padx=(0, 8), pady=(5, 15))
    app.refresh_presets()

    def show():
        app.refresh_presets()
        width = min(480, max(390, app.winfo_screenwidth()-60))
        height = min(720, max(420, app.winfo_screenheight()-100))
        x = max(0, min(app.winfo_rootx()+app.winfo_width()-width-20,
                       app.winfo_screenwidth()-width-20))
        y = max(20, min(app.winfo_rooty()+45, app.winfo_screenheight()-height-50))
        win.geometry(f'{width}x{height}+{x}+{y}')
        win.deiconify()
        win.lift()
        win.focus_set()
        return win

    app.search_settings_dialog = show
    app.search_settings_window = win


def build_shell(app):
    """Construct the complete workspace while preserving existing domain methods."""
    rail = tk.Frame(app, bg=RAIL, width=204)
    rail.pack(side='left', fill='y')
    rail.pack_propagate(False)
    app.navigation_rail = rail
    brand = tk.Frame(rail, bg=RAIL, padx=22, pady=25)
    brand.pack(fill='x')
    mark = tk.Canvas(brand, width=33, height=36, bg=RAIL, bd=0, highlightthickness=0)
    mark.pack(side='left', padx=(0, 9))
    rounded(mark, 1, 2, 32, 33, 10, fill='#CBE9B4', outline='')
    draw_icon(mark, 'briefcase', 8, 9, size=18, color=RAIL, width=1.8)
    name = tk.Frame(brand, bg=RAIL)
    name.pack(side='left')
    app.label(name, 'JobSpy', 19, True, fg=RAIL_TEXT).pack(fill='x')
    app.label(name, 'STUDIO', 8, True, fg=RAIL_MUTED).pack(fill='x')
    tk.Frame(rail, bg='#2B463B', height=1).pack(fill='x', padx=20, pady=(0, 18))

    app.label(rail, 'WORKSPACE', 8, True, fg=RAIL_MUTED).pack(fill='x', padx=24, pady=(0, 8))
    app.nav_buttons = {}

    def choose(view):
        app.view.set(view)
        app.page = 0
        app.render()
        app.cards.canvas.yview_moveto(0)

    for label, icon, view in (('Discover', 'compass', 'Search matches'),
                              ('Saved library', 'grid', 'Saved library'),
                              ('Favorites', 'bookmark', 'Favorites'),
                              ('Applications', 'briefcase', 'Tracked applications')):
        button = RailButton(rail, app, label, icon, lambda view=view: choose(view))
        button.pack(fill='x', padx=14, pady=2)
        app.nav_buttons[view] = button
    tk.Frame(rail, bg='#2B463B', height=1).pack(fill='x', padx=20, pady=(20, 17))
    app.label(rail, 'YOUR NEXT CHAPTER', 8, True, fg=RAIL_MUTED).pack(fill='x', padx=24, pady=(0, 8))
    for label, icon, callback in (('Application board', 'grid', app.application_board),
                                   ('Progress', 'bar-chart-2', app.progress_dialog),
                                   ('CV & skills', 'user', app.profile_dialog)):
        RailButton(rail, app, label, icon, callback).pack(fill='x', padx=14, pady=2)

    rail_bottom = tk.Frame(rail, bg=RAIL, pady=18)
    rail_bottom.pack(side='bottom', fill='x')
    RailButton(rail_bottom, app, 'Add opportunity', 'plus', app.manual_job_dialog,
               primary=True).pack(fill='x', padx=14, pady=(0, 12))
    menu = tk.Menu(app, tearoff=False, bg=SURFACE, fg=TEXT, activebackground=RAISED,
                   activeforeground=PURPLE, bd=1, font=('Segoe UI', 10))
    for label, callback in (('Today dashboard', app.today_dialog),
                            ('Company watchlist', app.company_dialog),
                            ('Search relevance feedback', app.feedback_dialog),
                            ('Skill-gap trends', app.skill_trends_dialog),
                            ('Export application pack', app.application_pack_dialog),
                            ('Compare opportunities', app.compare_dialog),
                            ('Application checklist', app.task_dialog),
                            ('Interview workspace', app.interview_dialog),
                            ('Save from browser', app.browser_capture_dialog),
                            ('Search settings', lambda: app.search_settings_dialog()),
                            ('Advanced filters', app.filters_dialog),
                            ('Sources & imports', app.sources_dialog),
                            ('Search history', app.history_dialog),
                            ('Saved searches & schedules', app.manage_presets),
                            ('Retry failed sources', app.retry_failed)):
        menu.add_command(label=label, command=callback)
    menu.add_separator()
    for label, callback in (('Export calendar · current view', app.export_calendar),
                            ('Check visible postings · 25', app.check_visible),
                            ('Background & notifications', app.background_dialog),
                            ('Backup & restore', app.backup_dialog)):
        menu.add_command(label=label, command=callback)
    tools = RailButton(rail_bottom, app, 'Workspace tools', 'settings',
                       lambda: menu.tk_popup(tools.winfo_rootx(), tools.winfo_rooty()-menu.winfo_reqheight()))
    tools.pack(fill='x', padx=14)
    app.workspace_tools_menu = menu
    app.label(rail_bottom, 'LOCAL WORKSPACE', 7, True, fg=RAIL_MUTED).pack(fill='x', padx=25, pady=(18, 3))
    app.label(rail_bottom, 'Your data stays with you.', 8, fg=RAIL_MUTED).pack(fill='x', padx=25)

    main = tk.Frame(app, bg=BG, padx=22, pady=18)
    main.pack(side='left', fill='both', expand=True)
    app.workspace_main = main
    main.columnconfigure(0, weight=1)
    main.rowconfigure(6, weight=1)
    header = tk.Frame(main, bg=BG)
    header.grid(row=0, column=0, sticky='ew', pady=(0, 13))
    app.label(header, 'Opportunity workspace', 18, True).pack(side='left')
    app.language_choice = tk.StringVar(value='Français' if app.locale.language == 'fr' else 'English')
    language = ttk.Combobox(header, textvariable=app.language_choice, values=('English', 'Français'), state='readonly', width=8)
    language.pack(side='right', padx=(8, 0))
    language.bind('<<ComboboxSelected>>', lambda _: app.set_language('fr' if app.language_choice.get() == 'Français' else 'en'))
    Action(header, app, 'Today', app.today_dialog, compact=True).pack(side='right', padx=(7, 0))
    Action(header, app, 'Export CSV', app.export, compact=True).pack(side='right')
    Action(header, app, 'Import CSV', app.import_csv, compact=True).pack(side='right', padx=7)
    motion = Toggle(header, app, 'Motion', app.motion_enabled, height=32)
    motion.configure(width=103)
    motion.pack(side='right', padx=(0, 14))

    overview = tk.Frame(main, bg=BG)
    overview.grid(row=1, column=0, sticky='ew', pady=(0, 12))
    overview.columnconfigure(0, weight=5)
    overview.columnconfigure(1, weight=4)
    app.hero = Hero(overview, app)
    app.hero.grid(row=0, column=0, sticky='ew')
    stats = tk.Frame(overview, bg=BG)
    stats.grid(row=0, column=1, sticky='ew', padx=(15, 0))
    app.metrics = []
    for i, (title, subtitle, color) in enumerate((('MATCHES', 'in this view', PURPLE),
                                                ('INTERNSHIPS', 'labeled roles', LIME),
                                                ('LIBRARY', 'saved opportunities', TEXT))):
        stats.columnconfigure(i, weight=1, uniform='metric')
        metric = Metric(stats, app, title, subtitle, color)
        metric.grid(row=0, column=i, sticky='ew', padx=(0, 8 if i < 2 else 0))
        app.metrics.append(metric)

    command = tk.Frame(main, bg=SURFACE, padx=12, pady=10,
                        highlightbackground=EDGE, highlightthickness=1)
    command.grid(row=2, column=0, sticky='ew', pady=(0, 13))
    command.columnconfigure(1, weight=1)
    app.label(command, 'Focus', 10, True, fg=MUTED).grid(row=0, column=0, padx=(0, 10))
    focus = app.entry(command, app.query)
    focus.grid(row=0, column=1, sticky='ew', padx=(0, 9))
    query_entry = _entry_widget(focus)
    if query_entry:
        query_entry.configure(width=12)
        query_entry.bind('<Return>', lambda _: (app.start(), 'break')[1])
    Action(command, app, 'Search settings', lambda: app.search_settings_dialog(),
           compact=True).grid(row=0, column=2, padx=(0, 8))
    app.search_button = Action(command, app, 'Search opportunities →', app.start, primary=True)
    app.search_button.grid(row=0, column=3)
    cancel_host = tk.Frame(command, bg=SURFACE)
    cancel_host.grid(row=1, column=0, columnspan=4, sticky='ew')
    app.cancel_button = Action(cancel_host, app, 'Stop after this request', app.cancel, compact=True)

    heading = tk.Frame(main, bg=BG)
    heading.grid(row=3, column=0, sticky='ew', pady=(0, 7))
    app.shortlist_title = tk.StringVar(value='Your shortlist')
    app.label(heading, '', 15, True, textvariable=app.shortlist_title).pack(side='left')
    Action(heading, app, 'Mark view read', app.mark_read, compact=True).pack(side='right')
    unverified = Toggle(heading, app, 'Include unverified', app.unverified, app.reset_view, height=32)
    unverified.configure(width=184)
    unverified.pack(side='right', padx=(0, 12))

    filters = tk.Frame(main, bg=BG)
    filters.grid(row=4, column=0, sticky='ew', pady=(0, 8))
    filters.columnconfigure(3, weight=1)
    for i, (variable, values, width) in enumerate(((app.view, VIEWS, 17),
                                                   (app.status_filter, ('Any status',)+STATUSES, 20),
                                                   (app.sort, ('Newest', 'Best CV match', 'Company', 'Deadline'), 13))):
        combo = ttk.Combobox(filters, textvariable=variable, values=values, width=width,
                              state='readonly', style='Studio.TCombobox')
        combo.grid(row=0, column=i, sticky='ew', padx=(0, 7))
        combo.bind('<<ComboboxSelected>>', lambda _: app.reset_view())
    find_frame = app.entry(filters, app.find)
    find_frame.grid(row=0, column=3, sticky='ew')
    finder = _entry_widget(find_frame)
    if finder:
        finder.configure(width=10)
    app.local_find_entry = finder
    app.label(filters, 'Find in saved jobs', 8, fg=MUTED).grid(row=1, column=3, sticky='w', pady=(3, 0))

    pagination = tk.Frame(main, bg=BG)
    pagination.grid(row=5, column=0, sticky='ew', pady=(0, 6))
    app.page_text = tk.StringVar()
    app.label(pagination, '', 8, fg=MUTED, textvariable=app.page_text).pack(side='left')
    for text, delta in (('Next →', 1), ('← Previous', -1)):
        button = tk.Button(pagination, text=text, command=lambda delta=delta: app.change_page(delta),
                            bg=BG, fg=PURPLE, activebackground=RAISED, activeforeground=PURPLE,
                            relief='flat', bd=0, padx=8, cursor='hand2', font=('Segoe UI', 9))
        button.pack(side='right', padx=(5, 0))

    split = tk.PanedWindow(main, orient='horizontal', bg=BG, bd=0, sashwidth=12, sashrelief='flat')
    split.grid(row=6, column=0, sticky='nsew')
    app.workspace_split = split
    app.cards = app.scroll(split, BG)
    app.detail_shell = tk.Canvas(split, bg=BG, highlightthickness=0, bd=0)
    app.detail_shell.bind('<Configure>', app.resize_detail)
    app.detail_scroll = app.scroll(app.detail_shell, SURFACE)
    app.details = app.detail_scroll.body
    app.detail_window = app.detail_shell.create_window((21, 22), window=app.detail_scroll, anchor='nw')
    app.detail_action = Action(app.detail_shell, app, 'Open original posting ↗', app.open_selected, primary=True)
    app.detail_action.configure(bg=SURFACE)
    app.detail_action_window = app.detail_shell.create_window((21, 22), window=app.detail_action,
                                                            anchor='nw', state='hidden')
    split.add(app.cards, stretch='always', minsize=295, width=560)
    split.add(app.detail_shell, stretch='never', minsize=300, width=345)
    app.progress = SearchPulse(main, app)
    app.progress.grid(row=7, column=0, sticky='ew', pady=(10, 6))
    footer = tk.Frame(main, bg=BG)
    footer.grid(row=8, column=0, sticky='ew')
    app.status_label = tk.Label(footer, textvariable=app.status, bg=BG, fg=MUTED,
                                font=('Segoe UI', 8), anchor='w', justify='left', wraplength=680)
    app.status_label.pack(side='left', fill='x', expand=True)
    app.status_label.bind('<Configure>', lambda event: app.status_label.configure(wraplength=max(200, event.width)))
    details = tk.Button(footer, text='Search details ↗', command=app.show_notes, bg=BG, fg=PURPLE,
                         activebackground=RAISED, activeforeground=PURPLE, relief='flat', bd=0,
                         cursor='hand2', font=('Segoe UI', 9), padx=8)
    details.pack(side='right', padx=(10, 0))

    _build_settings(app)

    def sync_navigation(*_):
        view = app.view.get()
        for value, button in app.nav_buttons.items():
            button.selected = view == value
            button.count = (len(app.jobs) if value == 'Saved library' else
                            sum(bool(j.get('_favorite')) for j in app.jobs) if value == 'Favorites' else
                            sum(j.get('_status', 'Interested') not in ('Interested', 'Archived') for j in app.jobs)
                            if value == 'Tracked applications' else None)
            button.draw()
        app.shortlist_title.set({'Search matches': 'Your shortlist', 'Saved library': 'Saved opportunities',
                                 'Favorites': 'Your favorites', 'Tracked applications': 'Your applications',
                                 'New / unread': 'New opportunities'}.get(view, view))

    app.shell_refresh = sync_navigation
    app.view.trace_add('write', sync_navigation)
    sync_navigation()

    def resize_overview(event):
        if event.widget is not main:
            return
        if event.width >= 1040:
            app.hero.grid()
            stats.grid_configure(column=1, columnspan=1, padx=(15, 0))
        else:
            app.hero.grid_remove()
            stats.grid_configure(column=0, columnspan=2, padx=0)

    main.bind('<Configure>', resize_overview, add='+')
    app.bind('<Control-f>', lambda _: (finder.focus_set() if finder else None, 'break')[1])
    app.bind('<Control-Return>', lambda _: (app.start(), 'break')[1])
    app.bind('<Control-comma>', lambda _: (app.search_settings_dialog(), 'break')[1])
    app.render()
