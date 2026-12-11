"""Designed native UI; the JobSpy search and file-handling code stays in the core."""
from __future__ import annotations

import math
import time
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont

import jobspy_desktop as core
from jobspy_i18n import Literal

BG = '#F4F3EF'
SIDE = '#EDF0E9'
SURFACE = '#FFFFFF'
RAISED = '#E9EEE8'
EDGE = '#D8E0D8'
TEXT = '#172D25'
MUTED = '#64746C'
# Retain the exported names used throughout the application.
PURPLE = '#176B50'
LIME = '#24775A'
AMBER = '#A46118'


def mix(a, b, t):
    t = max(0, min(1, t))
    return '#' + ''.join(f'{round(int(a[i:i+2], 16) * (1-t) + int(b[i:i+2], 16) * t):02x}' for i in (1, 3, 5))


def rounded(canvas, x1, y1, x2, y2, radius=16, **options):
    r = max(0, min(radius, (x2-x1)/2, (y2-y1)/2))
    points = [x1+r,y1,x2-r,y1,x2,y1,x2,y1+r,x2,y2-r,x2,y2,x2-r,y2,
              x1+r,y2,x1,y2,x1,y2-r,x1,y1+r,x1,y1]
    return canvas.create_polygon(points, smooth=True, splinesteps=24, **options)


class Motion:
    """A single, idle-free clock with replaceable channels and reduced motion."""
    def __init__(self, root, enabled):
        self.root, self.enabled, self.tasks = root, enabled, {}
        self.timer = None
        self.closed = False
        self.trace = enabled.trace_add('write', self.preference_changed) if hasattr(enabled, 'trace_add') else None

    def preference_changed(self, *_):
        if self.closed or self.enabled.get():
            return
        pending = list(self.tasks.items())
        self.tasks.clear()
        self._cancel_clock()
        for key, (_, _, update, done) in pending:
            try:
                update(1)
                if done:
                    done()
            except tk.TclError:
                pass

    def _cancel_clock(self):
        if self.timer is not None:
            try:
                self.root.after_cancel(self.timer)
            except tk.TclError:
                pass
            self.timer = None

    def animate(self, key, duration, update, done=None, delay=0):
        if self.closed:
            return
        self.tasks.pop(key, None)
        if not self.enabled.get() or duration <= 0:
            if not self.tasks:
                self._cancel_clock()
            update(1)
            if done:
                done()
            return
        self.tasks[key] = (time.perf_counter()+delay, duration, update, done)
        if self.timer is None:
            self.timer = self.root.after(16, self.tick)

    def tick(self):
        self.timer = None
        if self.closed:
            return
        now = time.perf_counter()
        for key, task in list(self.tasks.items()):
            if self.tasks.get(key) is not task:
                continue
            start, duration, update, done = task
            if now < start and self.enabled.get():
                continue
            t = min(1, (now-start)/duration) if self.enabled.get() else 1
            try:
                update(1-(1-t)**3)
            except tk.TclError:
                self.tasks.pop(key, None)
                continue
            if t >= 1 and self.tasks.get(key) is task:
                self.tasks.pop(key, None)
                if done:
                    try:
                        done()
                    except tk.TclError:
                        pass
        if self.tasks and self.timer is None and not self.closed:
            self.timer = self.root.after(16, self.tick)

    def cancel(self, key):
        self.tasks.pop(key, None)
        if not self.tasks:
            self._cancel_clock()

    def close(self):
        self.closed = True
        self.tasks.clear()
        self._cancel_clock()
        if self.trace:
            try:
                self.enabled.trace_remove('write', self.trace)
            except tk.TclError:
                pass
            self.trace = None


class Action(tk.Canvas):
    def __init__(self, parent, app, text, command, primary=False, compact=False):
        self.text_font = tkfont.Font(root=parent, family='Segoe UI', size=9 if compact else 10, weight='bold')
        super().__init__(parent, bg=parent.cget('bg'), height=34 if compact else 42,
                         width=max(76, self.text_font.measure(app.tr(text) if hasattr(app, 'tr') else text) + 30), bd=0, highlightthickness=0,
                         cursor='hand2', takefocus=1)
        self.app, self.text, self.command, self.primary = app, text, command, primary
        self.state, self.hover, self.focused, self.pressed = 'normal', 0.0, False, 0.0
        self.auto_width = True
        self.bind('<Configure>', lambda e: self.draw())
        self.bind('<Enter>', lambda e: self.over(1))
        self.bind('<Leave>', lambda e: self.over(0))
        self.bind('<ButtonPress-1>', self.press)
        self.bind('<ButtonRelease-1>', self.release)
        self.bind('<Return>', lambda e: self.invoke())
        self.bind('<space>', lambda e: self.invoke())
        self.bind('<FocusIn>', lambda e: self.focus(True))
        self.bind('<FocusOut>', lambda e: self.focus(False))

    def focus(self, value):
        self.focused = value
        self.draw()

    def over(self, target):
        start = self.hover
        self.app.motion.animate((self, 'hover'), .16, lambda t: self.set_hover(start+(target-start)*t))

    def press(self, event):
        if self.state != 'disabled':
            self.focus_set()
            self.pressed = 1
            self.draw()
        return 'break'

    def release(self, event):
        was_pressed = self.pressed
        self.pressed = 0
        self.draw()
        if was_pressed and 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            return self.invoke()
        return 'break'

    def set_hover(self, value):
        self.hover = value
        self.draw()

    def draw(self):
        self.delete('all')
        w, h = self.winfo_width(), self.winfo_height()
        color = mix(PURPLE, '#11553F', self.hover) if self.primary else mix(SURFACE, RAISED, self.hover)
        if self.pressed:
            color = mix(color, '#0D402F' if self.primary else EDGE, .32)
        if self.state == 'disabled':
            color = RAISED
        rounded(self, 1, 1 + self.pressed, w-1, h-2, 9, fill=color,
                outline=PURPLE if self.focused else (color if self.primary else EDGE), width=2 if self.focused else 1)
        self.create_text(w/2, h/2 + self.pressed, text=self.text,
                         fill=SURFACE if self.primary and self.state != 'disabled' else (MUTED if self.state == 'disabled' else TEXT),
                         font=self.text_font)

    def configure(self, cnf=None, **kwargs):
        if isinstance(cnf, str):
            return super().configure(cnf, **kwargs)
        if cnf:
            kwargs.update(cnf)
        if 'width' in kwargs:
            self.auto_width = False
        if 'text' in kwargs:
            self.text = kwargs.pop('text')
            if self.auto_width:
                kwargs['width'] = max(76, self.text_font.measure(self.app.tr(self.text) if hasattr(self.app, 'tr') else self.text) + 30)
        if 'state' in kwargs:
            self.state = kwargs.pop('state')
            super().configure(cursor='arrow' if self.state == 'disabled' else 'hand2')
            if self.state == 'disabled':
                self.pressed = 0
        if kwargs:
            super().configure(**kwargs)
        if hasattr(self, 'text'):
            self.draw()

    def invoke(self):
        if self.state != 'disabled':
            self.command()
        return 'break'

    def destroy(self):
        self.app.motion.cancel((self, 'hover'))
        super().destroy()


class Toggle(tk.Canvas):
    def __init__(self, parent, app, text, variable, command=None, height=34):
        super().__init__(parent, bg=parent.cget('bg'), width=225, height=height, bd=0,
                         highlightthickness=0, takefocus=1, cursor='hand2')
        self.app, self.text, self.var, self.command = app, text, variable, command
        self.position = float(variable.get())
        self.focused = False
        self.trace = variable.trace_add('write', self.changed)
        self.bind('<Configure>', lambda e: self.draw())
        self.bind('<Button-1>', lambda e: self.invoke())
        self.bind('<space>', lambda e: self.invoke())
        self.bind('<Return>', lambda e: self.invoke())
        self.bind('<FocusIn>', lambda e: self.focus(True))
        self.bind('<FocusOut>', lambda e: self.focus(False))

    def focus(self, value):
        self.focused = value
        self.draw()

    def changed(self, *_):
        start, end = self.position, float(self.var.get())
        self.app.motion.animate((self, 'toggle'), .2, lambda t: self.update_position(start+(end-start)*t))

    def update_position(self, value):
        self.position = value
        self.draw()

    def draw(self):
        self.delete('all')
        w, h = self.winfo_width(), self.winfo_height()
        if self.focused:
            rounded(self, 0, 0, w-1, h-1, 8, fill=self.cget('bg'), outline=PURPLE)
        self.create_text(2, h/2, anchor='w', text=self.text, fill=TEXT,
                         width=max(30, w-52), font=('Segoe UI', 9))
        x, y = w-39, h/2-10
        rounded(self, x, y, x+36, y+20, 10, fill=mix(EDGE, PURPLE, self.position), outline='')
        knob = x+10+16*self.position
        self.create_oval(knob-7, y+3, knob+7, y+17, fill=SURFACE, outline='')

    def invoke(self):
        self.var.set(not self.var.get())
        if self.command:
            self.command()
        return 'break'

    def destroy(self):
        try:
            self.var.trace_remove('write', self.trace)
        except tk.TclError:
            pass
        self.app.motion.cancel((self, 'toggle'))
        super().destroy()


class Metric(tk.Canvas):
    def __init__(self, parent, app, title, subtitle, color):
        super().__init__(parent, height=74, width=180, bg=BG, bd=0, highlightthickness=0)
        self.app, self.title, self.subtitle, self.color = app, title, subtitle, color
        self.value, self.target = 0.0, 0
        self.bind('<Configure>', lambda e: self.draw())

    def configure(self, cnf=None, **kwargs):
        if 'text' in kwargs:
            target = int(kwargs.pop('text'))
            if target != self.target:
                self.target = target
                start = self.value
                self.app.motion.animate((self, 'count'), .5, lambda t: self.set_value(start+(target-start)*t))
        if kwargs or cnf:
            super().configure(cnf, **kwargs)

    def set_value(self, value):
        self.value = value
        self.draw()

    def draw(self):
        self.delete('all')
        w = self.winfo_width()
        rounded(self, 1, 1, w-2, 72, 12, fill=SURFACE, outline=EDGE)
        self.create_text(16, 13, anchor='nw', text=self.title, fill=MUTED, font=('Segoe UI', 8, 'bold'))
        self.create_text(15, 29, anchor='nw', text=f'{round(self.value):02d}', fill=self.color, font=('Segoe UI', 23, 'bold'))
        if w > 205:
            self.create_text(w-16, 56, anchor='se', text=self.subtitle, fill=MUTED, font=('Segoe UI', 9))

    def destroy(self):
        self.app.motion.cancel((self, 'count'))
        super().destroy()


class Hero(tk.Canvas):
    """A brief route illustration; it comes to rest instead of running forever."""
    def __init__(self, parent, app):
        super().__init__(parent, height=134, bg=BG, bd=0, highlightthickness=0)
        self.app, self.reveal = app, 0.0
        self.bind('<Configure>', lambda e: self.draw())
        app.motion.animate((self, 'intro'), .72, self.set_reveal)

    def set_reveal(self, value):
        self.reveal = value
        self.draw()

    def draw(self):
        self.delete('all')
        w = self.winfo_width()
        if w < 40:
            return
        rounded(self, 1, 1, w-2, 132, 18, fill='#E3EBDD', outline='#D8E3D3')
        offset = 7 * (1-self.reveal)
        ink = mix('#E3EBDD', TEXT, self.reveal)
        self.create_text(24, 17+offset, anchor='nw', text='YOUR NEXT CHAPTER',
                         fill=mix('#E3EBDD', PURPLE, self.reveal), font=('Segoe UI', 8, 'bold'))
        self.create_text(22, 36+offset, anchor='nw', text='Make your next move.',
                         fill=ink, font=('Segoe UI', 25 if w > 600 else 22, 'bold'))
        subtitle = 'Discover opportunities. Keep every application moving.'
        self.create_text(24, 82+offset, anchor='nw', text=subtitle, width=max(200, w-300 if w > 650 else w-48),
                         fill=mix('#E3EBDD', '#526B5A', self.reveal), font=('Segoe UI', 10))
        if w > 650:
            origin = w-240
            self.create_oval(w-178, -62, w+70, 183, outline='#D0DDC9', width=1)
            self.create_oval(w-154, -38, w+46, 159, outline='#D0DDC9', width=1)
            route = [(origin, 101), (origin+48, 72), (origin+100, 84), (origin+155, 36)]
            for index, (start, end) in enumerate(zip(route, route[1:])):
                progress = max(0, min(1, self.reveal*3-index))
                if progress:
                    x = start[0]+(end[0]-start[0])*progress
                    y = start[1]+(end[1]-start[1])*progress
                    self.create_line(*start, x, y, fill=PURPLE, width=3, capstyle='round')
            for index, (x, y) in enumerate(route):
                if self.reveal*3 >= index:
                    radius = 5 if index < 3 else 9
                    self.create_oval(x-radius, y-radius, x+radius, y+radius,
                                     fill=SURFACE if index < 3 else PURPLE, outline=PURPLE, width=2)
                    if index == 3:
                        self.create_line(x-4, y, x-1, y+3, x+5, y-4, fill=SURFACE, width=2)
            self.create_text(w-34, 111, anchor='e', text='ONE STEP FORWARD',
                             fill='#688264', font=('Segoe UI', 7, 'bold'))

    def destroy(self):
        self.app.motion.cancel((self, 'intro'))
        super().destroy()


class SearchPulse(tk.Canvas):
    """Only a running search requests animation frames, using the shared clock."""
    def __init__(self, parent, app):
        super().__init__(parent, height=3, bg=BG, bd=0, highlightthickness=0)
        self.app, self.active, self.phase = app, False, 0
        self.trace = app.motion_enabled.trace_add('write', self.preference_changed)
        self.bind('<Configure>', lambda e: self.draw())

    def draw(self):
        self.delete('all')
        w = self.winfo_width()
        self.create_line(0, 1, w, 1, fill=EDGE, width=2)
        if self.active:
            if self.app.motion_enabled.get():
                length = w*.25
                x = self.phase*(w+length)-length
                self.create_line(max(0, x), 1, min(w, x+length), 1, fill=PURPLE, width=3)
            else:
                self.create_line(0, 1, w, 1, fill=PURPLE, width=3)

    def preference_changed(self, *_):
        self.app.motion.cancel((self, 'search'))
        self.draw()
        if self.active and self.app.motion_enabled.get():
            self.tick()

    def set_phase(self, value):
        self.phase = value
        self.draw()

    def tick(self):
        if self.active and self.app.motion_enabled.get():
            self.app.motion.animate((self, 'search'), 1.15, self.set_phase, self.tick)

    def start(self, *_):
        if not self.active:
            self.active = True
            self.draw()
            self.tick()

    def stop(self):
        self.active = False
        self.app.motion.cancel((self, 'search'))
        self.draw()

    def destroy(self):
        self.stop()
        try:
            self.app.motion_enabled.trace_remove('write', self.trace)
        except tk.TclError:
            pass
        super().destroy()


class JobCard(tk.Canvas):
    def __init__(self, parent, app, job, index):
        super().__init__(parent, bg=BG, height=154, bd=0, highlightthickness=0,
                         cursor='hand2', takefocus=1)
        self.app, self.job, self.hover, self.reveal = app, job, 0.0, 0.0
        self.title_font = tkfont.Font(root=self, family='Segoe UI', size=12, weight='bold')
        self.meta_font = tkfont.Font(root=self, family='Segoe UI', size=9)
        self.badge_font = tkfont.Font(root=self, family='Segoe UI', size=8, weight='bold')
        self.focused = False
        self.bind('<Configure>', lambda e: self.draw())
        self.bind('<Enter>', lambda e: self.over(1))
        self.bind('<Leave>', lambda e: self.over(0))
        self.bind('<Button-1>', lambda e: self.choose())
        self.bind('<Return>', lambda e: self.choose())
        self.bind('<space>', lambda e: self.choose())
        self.bind('<FocusIn>', lambda e: self.focus(True))
        self.bind('<FocusOut>', lambda e: self.focus(False))
        if not hasattr(app, '_revealed_cards'):
            app._revealed_cards = set()
        identity = job.get('_key') or job.get('job_url') or (job.get('title'), job.get('company'), job.get('location'))
        if identity in app._revealed_cards:
            self.reveal = 1.0
        else:
            app._revealed_cards.add(identity)
            self.app.motion.animate((self, 'reveal'), .34, self.set_reveal, delay=min(index, 5)*.035)

    def choose(self):
        self.focus_set()
        self.app.select(self.job)
        return 'break'

    def focus(self, value):
        self.focused = value
        self.over(1 if value else 0)

    def set_reveal(self, value):
        self.reveal = value
        self.draw()

    def over(self, target):
        start = self.hover
        self.app.motion.animate((self, 'hover'), .16, lambda t: self.set_hover(start+(target-start)*t))

    def set_hover(self, value):
        self.hover = value
        self.draw()

    def short_text(self, text, width):
        if self.meta_font.measure(text) <= width:
            return text
        while text and self.meta_font.measure(text+'...') > width:
            text = text[:-1]
        return text+'...'

    def draw(self):
        self.delete('all')
        w = self.winfo_width()
        if w < 80:
            return
        selected = self.app.selected is self.job
        y = 8*(1-self.reveal)-self.hover
        ink = mix(BG, TEXT, self.reveal)
        muted = mix(BG, MUTED, self.reveal)
        company = self.job.get('company') or 'Company not provided'
        title = self.job.get('title') or 'Untitled role'
        marker = ''.join(word[0] for word in company.split()[:2]).upper()
        tints = ('#E2EDE3', '#EFE7DA', '#E4EBE7', '#EEE2DC')
        tint = tints[sum(ord(c) for c in company) % len(tints)]
        rounded(self, 18, 19+y, 57, 58+y, 10, fill=mix(BG, tint, self.reveal), outline='', tags='foreground')
        self.create_text(37, 38+y, text=marker, fill=ink, font=('Segoe UI', 10, 'bold'), tags='foreground')
        site = self.job.get('site')
        overline = company + ('  /  '+site.title() if site else '')
        self.create_text(72, 19+y, anchor='nw', text=Literal(self.short_text(overline, max(40, w-112))),
                         fill=muted, font=self.meta_font, tags='foreground')
        title_id = self.create_text(71, 39+y, anchor='nw', text=Literal(title), fill=ink, width=max(50, w-105),
                                    font=self.title_font, tags='foreground')
        bottom = max(76+y, self.bbox(title_id)[3]+12)
        location = self.job.get('location') or 'Location not provided'
        location_id = self.create_text(19, bottom, anchor='nw', text=Literal(location),
                                       fill=muted, width=w-40, font=self.meta_font, tags='foreground')
        bottom = self.bbox(location_id)[3]+14
        evidence = core.internship_evidence(self.job)
        tags = [('Internship' if evidence else 'Type unverified', LIME if evidence else AMBER,
                 '#EAF3E8' if evidence else '#F5EDDF')]
        status = self.job.get('_status', '')
        if status and status != 'Interested':
            tags.append((status, PURPLE, '#E7EFE8'))
        x = 19
        for label, color, tint in tags:
            badge_width = self.badge_font.measure(self.app.tr(label) if hasattr(self.app, 'tr') else label)+18
            if x+badge_width > w-20:
                break
            rounded(self, x, bottom, x+badge_width, bottom+22, 7,
                    fill=mix(BG, tint, self.reveal), outline='', tags='foreground')
            self.create_text(x+9, bottom+11, anchor='w', text=label,
                             fill=mix(BG, color, self.reveal), font=self.badge_font, tags='foreground')
            x += badge_width+6
        posted = self.job.get('date_posted') or 'Date unavailable'
        if self.meta_font.measure(posted)+x+20 < w:
            self.create_text(w-19, bottom+11, anchor='e', text=posted,
                             fill=muted, font=self.meta_font, tags='foreground')
        h = max(151, bottom+36-y)
        if abs(self.winfo_reqheight()-h) > 1:
            self.configure(height=h)
        card_fill = mix(BG, '#F5F9F2' if selected else mix(SURFACE, '#F6F9F3', self.hover), self.reveal)
        border = PURPLE if selected or self.focused else mix(EDGE, '#9AB9A4', self.hover)
        background = rounded(self, 1, 1, w-2, h-1, 14, fill=card_fill,
                              outline=mix(BG, border, self.reveal), width=2 if selected else 1)
        self.tag_lower(background)
        if selected:
            self.create_oval(w-29, 19, w-15, 33, fill=PURPLE, outline='')
            self.create_line(w-25, 26, w-22, 29, w-18, 23, fill=SURFACE, width=1.5)
        elif not self.job.get('_seen', True):
            self.create_oval(w-25, 22, w-19, 28, fill=PURPLE, outline='')

    def destroy(self):
        self.app.motion.cancel((self, 'reveal'))
        self.app.motion.cancel((self, 'hover'))
        super().destroy()


class StudioApp(core.JobApp):
    def configure_styles(self):
        self.motion_enabled = tk.BooleanVar(value=True)
        self.motion = Motion(self, self.motion_enabled)
        self.card_widgets = []
        self._revealed_cards = set()
        self.configure(bg=BG)
        width = max(480, min(1500, self.winfo_screenwidth()-48))
        height = max(360, min(920, self.winfo_screenheight()-90))
        self.geometry(f'{width}x{height}')
        self.minsize(min(1100, width), min(650, height))
        self.option_add('*Font', ('Segoe UI', 10))
        style = ttk.Style(self)
        style.theme_use('clam')
        for name in ('TCombobox', 'Studio.TCombobox'):
            style.configure(name, padding=7, fieldbackground=SURFACE,
                            background=SURFACE, foreground=TEXT, arrowcolor=PURPLE,
                            bordercolor=EDGE, lightcolor=EDGE, darkcolor=EDGE,
                            selectforeground=TEXT, selectbackground=RAISED)
            style.map(name, fieldbackground=[('readonly', SURFACE), ('disabled', BG)],
                      foreground=[('readonly', TEXT), ('disabled', MUTED)],
                      selectbackground=[('readonly', SURFACE)], selectforeground=[('readonly', TEXT)],
                      bordercolor=[('focus', PURPLE)])
        style.configure('TFrame', background=SURFACE)
        style.configure('TLabel', background=SURFACE, foreground=TEXT)
        style.configure('Treeview', background=SURFACE, fieldbackground=SURFACE,
                        foreground=TEXT, bordercolor=EDGE, lightcolor=EDGE, darkcolor=EDGE,
                        rowheight=35, font=('Segoe UI', 10))
        style.map('Treeview', background=[('selected', '#DDECE1')], foreground=[('selected', TEXT)])
        style.configure('Treeview.Heading', background=BG, foreground=MUTED,
                        relief='flat', padding=(10, 10), font=('Segoe UI', 9, 'bold'))
        style.map('Treeview.Heading', background=[('active', RAISED)])
        style.configure('TNotebook', background=SURFACE, borderwidth=0, tabmargins=(0, 4, 0, 0))
        style.configure('TNotebook.Tab', background=BG, foreground=MUTED,
                        padding=(16, 9), font=('Segoe UI', 9, 'bold'), borderwidth=0)
        style.map('TNotebook.Tab', background=[('selected', SURFACE), ('active', RAISED)],
                  foreground=[('selected', PURPLE), ('active', TEXT)])
        style.configure('TButton', background=SURFACE, foreground=TEXT, padding=(12, 8),
                        bordercolor=EDGE, lightcolor=EDGE, darkcolor=EDGE)
        style.map('TButton', background=[('active', RAISED)])
        style.configure('Studio.Vertical.TScrollbar', troughcolor=BG, background=EDGE,
                        bordercolor=BG, lightcolor=EDGE, darkcolor=EDGE, arrowcolor=MUTED,
                        width=9, arrowsize=9, gripcount=0)
        style.map('Studio.Vertical.TScrollbar', background=[('active', MUTED)])
        for name in ('Vertical.TScrollbar', 'Horizontal.TScrollbar'):
            style.configure(name, troughcolor=BG, background=EDGE, bordercolor=BG,
                            lightcolor=EDGE, darkcolor=EDGE, arrowcolor=MUTED, width=10, arrowsize=10)
            style.map(name, background=[('active', MUTED)])
        self.option_add('*TCombobox*Listbox.background', SURFACE)
        self.option_add('*TCombobox*Listbox.foreground', TEXT)
        self.option_add('*TCombobox*Listbox.selectBackground', '#DDECE1')
        self.option_add('*TCombobox*Listbox.selectForeground', TEXT)

    def label(self, parent, text, size=10, bold=False, fg=TEXT, bg=None, **kwargs):
        return tk.Label(parent, text=text, font=('Segoe UI', size, 'bold' if bold else 'normal'),
                        fg=fg, bg=bg or parent.cget('bg'), anchor='w', **kwargs)

    def button(self, parent, text, command, primary=False):
        return Action(parent, self, text, command, primary)

    def section(self, parent, number, title):
        row = tk.Frame(parent, bg=parent.cget('bg'))
        row.pack(fill='x', pady=(19, 6))
        self.label(row, number, 8, True, PURPLE).pack(side='left', padx=(0, 9))
        self.label(row, title.upper(), 8, True, MUTED).pack(side='left')

    def entry(self, parent, variable, bg=SURFACE):
        border = tk.Frame(parent, bg=EDGE, padx=1, pady=1)
        entry = tk.Entry(border, textvariable=variable, relief='flat', bd=10, bg=bg,
                         fg=TEXT, insertbackground=PURPLE, selectbackground='#DDECE1',
                         selectforeground=TEXT, font=('Segoe UI', 11))
        entry.pack(fill='x')
        entry.bind('<FocusIn>', lambda e: border.configure(bg=PURPLE))
        entry.bind('<FocusOut>', lambda e: border.configure(bg=EDGE))
        return border

    def scroll(self, parent, bg):
        area = core.ScrollArea(parent, bg=bg)
        for child in area.winfo_children():
            if isinstance(child, ttk.Scrollbar):
                child.configure(style='Studio.Vertical.TScrollbar')
        return area

    def build(self):
        sidebar = tk.Frame(self, bg=SIDE, width=272)
        sidebar.pack(side='left', fill='y')
        sidebar.pack_propagate(False)
        brand = tk.Frame(sidebar, bg=SIDE, padx=23, pady=23)
        brand.pack(fill='x')
        mark = tk.Canvas(brand, width=36, height=36, bg=SIDE, bd=0, highlightthickness=0)
        mark.pack(side='left', padx=(0, 11))
        rounded(mark, 0,0,35,35,10,fill=PURPLE,outline='')
        mark.create_text(18,17,text='J',fill=BG,font=('Segoe UI',20,'bold'))
        names = tk.Frame(brand, bg=SIDE)
        names.pack(side='left')
        self.label(names, 'JobSpy', 19, True).pack(fill='x')
        self.label(names, 'STUDIO  /  MOROCCO', 7, True, MUTED).pack(fill='x')
        tk.Frame(sidebar, bg=EDGE, height=1).pack(fill='x', padx=23)
        bottom = tk.Frame(sidebar, bg=SIDE, padx=21, pady=18)
        bottom.pack(side='bottom', fill='x')
        self.search_button = self.button(bottom, 'Search opportunities  →', self.start, True)
        self.search_button.pack(fill='x')
        self.cancel_button = self.button(bottom, 'Stop after this request', self.cancel)
        self.label(bottom, 'Your search. Your next chapter.', 8, fg=MUTED).pack(anchor='center', pady=(12, 0))
        filter_scroll = self.scroll(sidebar, SIDE)
        filter_scroll.pack(fill='both', expand=True, padx=(20, 10), pady=(7, 0))
        form = filter_scroll.body
        self.section(form, '01', 'Your focus')
        self.entry(form, self.query).pack(fill='x', pady=(2, 6))
        self.label(form, 'cybersécurité · SOC · sécurité', 8, fg=MUTED).pack(fill='x')
        self.section(form, '02', 'Where you want to go')
        for city, var in self.cities.items():
            Toggle(form, self, city, var).pack(fill='x')
        self.section(form, '03', 'Your sources')
        for site, var in self.sites.items():
            Toggle(form, self, site.title(), var).pack(fill='x')
        self.section(form, '04', 'Make it yours')
        Toggle(form, self, 'Internships / stages', self.internships, self.render).pack(fill='x')
        self.label(form, 'POSTED', 8, True, MUTED).pack(fill='x', pady=(14, 6))
        ttk.Combobox(form, textvariable=self.age, state='readonly', style='Studio.TCombobox',
                     values=('Any time', 'Past 24 hours', 'Past 7 days', 'Past 30 days')).pack(fill='x')
        self.label(form, 'RESULTS PER BOARD / CITY', 8, True, MUTED).pack(fill='x', pady=(14, 6))
        ttk.Combobox(form, textvariable=self.limit, state='readonly', style='Studio.TCombobox',
                     values=('10', '20', '30', '50')).pack(fill='x', pady=(0, 14))
        self.filter_scroll = filter_scroll

        main = tk.Frame(self, bg=BG, padx=26, pady=20)
        main.pack(side='left', fill='both', expand=True)
        top = tk.Frame(main, bg=BG)
        top.pack(fill='x', pady=(0, 16))
        self.label(top, 'THE OPPORTUNITY WORKSPACE', 8, True, MUTED).pack(side='left')
        Action(top, self, 'Export CSV  ↗', self.export, compact=True).pack(side='right')
        Action(top, self, 'Open CSV', self.import_csv, compact=True).pack(side='right', padx=8)
        Toggle(top, self, 'Motion', self.motion_enabled, height=32).pack(side='right', padx=(0, 15))
        # Keep the compact motion control from consuming the header.
        for widget in top.winfo_children():
            if isinstance(widget, Toggle):
                widget.configure(width=103)
        self.hero = Hero(main, self)
        self.hero.pack(fill='x')
        stats = tk.Frame(main, bg=BG)
        stats.pack(fill='x', pady=(16, 20))
        self.metrics = []
        for i, (title, subtitle, color) in enumerate((('YOUR MATCHES', 'in this view', PURPLE),
                ('INTERNSHIP LABELS', 'review each posting', LIME), ('DISCOVERED', 'total listings', TEXT))):
            stats.columnconfigure(i, weight=1, uniform='metric')
            metric = Metric(stats, self, title, subtitle, color)
            metric.grid(row=0, column=i, sticky='ew', padx=(0, 10 if i<2 else 0))
            self.metrics.append(metric)
        tools = tk.Frame(main, bg=BG)
        tools.pack(fill='x', pady=(0, 10))
        self.label(tools, 'The shortlist', 18, True).pack(side='left')
        self.label(tools, 'Newest first', 9, fg=MUTED).pack(side='left', padx=15)
        Toggle(tools, self, 'Include unverified matches', self.unverified, self.render).pack(side='right')
        search = tk.Frame(main, bg=BG)
        search.pack(fill='x', pady=(0, 15))
        self.label(search, 'FILTER RESULTS', 8, True, MUTED).pack(side='left', padx=(0, 13))
        self.entry(search, self.find).pack(side='left', fill='x', expand=True)
        split = tk.PanedWindow(main, orient='horizontal', bg=BG, bd=0, sashwidth=14, sashrelief='flat')
        split.pack(fill='both', expand=True)
        self.cards = self.scroll(split, BG)
        self.detail_shell = tk.Canvas(split, bg=BG, highlightthickness=0, bd=0)
        self.detail_shell.bind('<Configure>', self.resize_detail)
        self.detail_scroll = self.scroll(self.detail_shell, SURFACE)
        self.details = self.detail_scroll.body
        self.detail_window = self.detail_shell.create_window((21, 22), window=self.detail_scroll, anchor='nw')
        self.detail_action = self.button(self.detail_shell, 'View opportunity  ↗', self.open_selected, True)
        self.detail_action.configure(bg=SURFACE)
        self.detail_action_window = self.detail_shell.create_window((21, 22), window=self.detail_action, anchor='nw', state='hidden')
        split.add(self.cards, stretch='always', minsize=310, width=600)
        split.add(self.detail_shell, stretch='never', minsize=290, width=335)
        self.progress = SearchPulse(main, self)
        self.progress.pack(fill='x', pady=(15, 10))
        footer = tk.Frame(main, bg=BG)
        footer.pack(fill='x')
        self.status_label = tk.Label(footer, textvariable=self.status, bg=BG, fg=MUTED,
                                     font=('Segoe UI', 9), anchor='w', justify='left', wraplength=740)
        self.status_label.pack(side='left', fill='x', expand=True)
        self.status_label.bind('<Configure>', lambda e: self.status_label.configure(wraplength=max(200, e.width)))
        more = tk.Label(footer, text='Search details  ↗', bg=BG, fg=PURPLE, font=('Segoe UI', 9), cursor='hand2', takefocus=1)
        more.pack(side='right', padx=(12, 0))
        more.bind('<Button-1>', lambda e: self.show_notes())
        more.bind('<Return>', lambda e: self.show_notes())
        self.render()

    def resize_detail(self, event):
        self.detail_shell.delete('panel')
        panel = rounded(self.detail_shell, 1,1,event.width-1,event.height-1,18,
                         fill=SURFACE,outline=EDGE,tags='panel')
        self.detail_shell.tag_lower(panel)
        self.detail_shell.itemconfigure(self.detail_window, width=max(200,event.width-42),
                                        height=max(100,event.height-44-(66 if self.selected else 0)))
        self.detail_shell.coords(self.detail_action_window, 21, event.height-67)
        self.detail_shell.itemconfigure(self.detail_action_window, width=max(200,event.width-42), height=46,
                                        state='normal' if self.selected else 'hidden')

    def wheel(self, event):
        widget = self.winfo_containing(event.x_root, event.y_root)
        while widget is not None:
            for area in (self.cards, self.filter_scroll, self.detail_scroll):
                if widget is area:
                    area.canvas.yview_scroll(-int(event.delta/120), 'units')
                    return 'break'
            widget = getattr(widget, 'master', None)

    def render(self):
        word = self.find.get().casefold().strip()
        self.visible = [j for j in self.jobs if
                        (not self.internships.get() or self.unverified.get() or core.internship_evidence(j))
                        and (not word or word in ' '.join(j.get(k, '') for k in ('title','company','location')).casefold())]
        if self.selected not in self.visible:
            self.selected = self.visible[0] if self.visible else None
        for metric, value in zip(self.metrics, (len(self.visible), sum(bool(core.internship_evidence(j)) for j in self.jobs), len(self.jobs))):
            metric.configure(text=str(value))
        for child in self.cards.body.winfo_children():
            child.destroy()
        self.card_widgets = []
        if not self.visible:
            self.empty_state()
        for index, job in enumerate(self.visible):
            card = JobCard(self.cards.body, self, job, index)
            card.pack(fill='x', padx=(0, 2), pady=(0, 11))
            self.card_widgets.append(card)
        self.show_detail()

    def empty_state(self):
        frame = tk.Frame(self.cards.body, bg=BG, padx=24, pady=27)
        frame.pack(fill='x')
        icon = tk.Canvas(frame, width=86, height=75, bg=BG, bd=0, highlightthickness=0)
        icon.pack(anchor='w', pady=(0, 17))
        rounded(icon, 3,3,68,68,20,fill='#252340',outline='#494164')
        icon.create_oval(21,19,44,42,outline=PURPLE,width=2)
        icon.create_line(42,41,53,53,fill=LIME,width=3)
        title = 'Finding your next chapter…' if self.running else ('A little more discovery.' if self.jobs else 'Big things start here.')
        text = ('Searching the job boards. Matches will appear here as each source finishes.' if self.running else
                'No listings match the current view. Try another keyword, clear the result filter, or include unverified matches to review more roles.' if self.jobs else
                'Your next cybersecurity role is out there. Choose your focus and cities, then start exploring.')
        title_label = self.label(frame, title, 20, True, wraplength=420, justify='left')
        title_label.pack(fill='x', pady=(0, 12))
        title_label.bind('<Configure>', lambda e: title_label.configure(wraplength=max(180,e.width)))
        body = self.label(frame, text, 11, fg=MUTED, wraplength=420, justify='left')
        body.pack(fill='x')
        body.bind('<Configure>', lambda e: body.configure(wraplength=max(180,e.width)))
        row = tk.Frame(frame, bg=BG)
        row.pack(fill='x', pady=(24, 0))
        for term in ('cybersécurité', 'SOC', 'sécurité'):
            button = Action(row, self, term, lambda term=term: self.query.set(term), compact=True)
            button.configure(width=108)
            button.pack(side='left', padx=(0, 7))

    def select(self, job):
        self.selected = job
        for card in self.card_widgets:
            card.draw()
        self.show_detail()

    def wrapped(self, parent, text, size=10, bold=False, fg=TEXT):
        label = self.label(parent, text, size, bold, fg, wraplength=270, justify='left')
        label.bind('<Configure>', lambda e: label.configure(wraplength=max(150,e.width)))
        return label

    def show_detail(self):
        for child in self.details.winfo_children():
            child.destroy()
        self.label(self.details, 'THE CLOSER LOOK', 8, True, PURPLE).pack(fill='x', pady=(0, 20))
        job = self.selected
        from types import SimpleNamespace
        self.resize_detail(SimpleNamespace(width=self.detail_shell.winfo_width(), height=self.detail_shell.winfo_height()))
        if not job:
            self.wrapped(self.details, 'A role worth\na closer look.', 22, True).pack(fill='x', pady=(8, 14))
            self.wrapped(self.details, 'Select a card to explore the company, location and original posting.', 11, fg=MUTED).pack(fill='x')
            tk.Frame(self.details, height=1, bg=EDGE).pack(fill='x', pady=23)
            self.wrapped(self.details, 'A small reminder', 10, True, LIME).pack(fill='x', pady=(0, 8))
            self.wrapped(self.details, 'Internship labels are clues. Always read the original listing before you apply.', 10, fg=MUTED).pack(fill='x')
            return
        self.wrapped(self.details, job.get('title') or 'Untitled role', 18, True).pack(fill='x')
        self.wrapped(self.details, job.get('company') or 'Company not provided', 11, fg=PURPLE).pack(fill='x', pady=(10, 16))
        tk.Frame(self.details, height=1, bg=EDGE).pack(fill='x', pady=(0, 13))
        for name, value in [('LOCATION',job.get('location')),('POSTED',job.get('date_posted')),
                            ('INTERNSHIP CHECK',core.internship_evidence(job) or 'Not verified — review the original')]:
            self.label(self.details, name, 8, True, MUTED).pack(fill='x', pady=(7, 4))
            self.wrapped(self.details, value or 'Not provided', 10).pack(fill='x')
        self.label(self.details, 'ABOUT THIS ROLE', 8, True, MUTED).pack(fill='x', pady=(18, 9))
        text = tk.Text(self.details, bg=SURFACE, fg=MUTED, font=('Segoe UI',10), wrap='word',
                       width=20,height=3,bd=0,highlightthickness=0,insertbackground=PURPLE)
        text.insert('1.0',job.get('description') or 'Open the original posting for the full requirements, description and application details.')
        text.configure(state='disabled')
        text.pack(fill='both',expand=True)
        text.bind('<MouseWheel>',lambda e:(text.yview_scroll(-int(e.delta/120),'units'),'break')[1])

    def open_selected(self):
        if self.selected:
            self.open_job(self.selected)

    def show_notes(self):
        win = tk.Toplevel(self)
        win.title('JobSpy / Search details')
        win.geometry('710x420')
        win.configure(bg=BG)
        self.label(win,'Search details',20,True).pack(fill='x',padx=24,pady=(22,14))
        text = tk.Text(win,wrap='word',bg=SURFACE,fg=TEXT,padx=18,pady=18,
                       font=('Segoe UI',10),bd=0,highlightthickness=0)
        text.pack(fill='both',expand=True,padx=24,pady=(0,24))
        text.insert('1.0','\n\n'.join(self.notes) or 'No search warnings. Each job board may return fewer listings than requested. Check each original posting before applying.')
        text.configure(state='disabled')

    def close(self):
        self.motion.close()
        super().close()
