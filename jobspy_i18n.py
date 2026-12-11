"""Offline English/French UI localization; stored model values remain canonical."""
import json
from pathlib import Path
import re
import tkinter as tk
from tkinter import ttk

from jobspy_paths import RESOURCE_DIR


class Literal(str):
    """User content which must never be translated."""


class Localizer:
    def __init__(self, language='en'):
        self.language = language if language in ('en', 'fr') else 'en'
        self.catalog = json.loads((Path(RESOURCE_DIR) / 'assets' / 'translations' / 'fr.json').read_text(encoding='utf-8'))
        self.reverse = {value: key for key, value in self.catalog.items()}
        self.patterns = []
        for source, target in self.catalog.items():
            if '{' not in source:
                continue
            def pattern(template):
                names = re.findall(r'\{(\w+)\}', template)
                parts = re.split(r'\{\w+\}', template)
                return re.compile('^' + '(.+?)'.join(re.escape(p) for p in parts) + '$', re.S), names
            self.patterns.append((source, target, *pattern(source), *pattern(target)))

    def tr(self, text, **values):
        if isinstance(text, Literal) or not isinstance(text, str):
            return text
        source = self.reverse.get(text, text)
        if self.language == 'fr':
            result = self.catalog.get(source, source)
        else:
            result = source
        if source not in self.catalog:
            for english, french, en_pattern, en_names, fr_pattern, fr_names in self.patterns:
                match = (en_pattern if self.language == 'fr' else fr_pattern).fullmatch(text)
                if match:
                    names = en_names if self.language == 'fr' else fr_names
                    result = (french if self.language == 'fr' else english).format(**dict(zip(names, match.groups())))
                    break
        return result.format(**values) if values else result

    def refresh(self, root):
        def walk(widget):
            if getattr(widget, '_locale_title', None):
                widget.title(widget._locale_title)
            for key, original in getattr(widget, '_locale_options', {}).copy().items():
                if not getattr(widget, '_literal_text', False):
                    widget.configure(**{key: original})
            if getattr(widget, '_locale_proxy', None):
                widget._locale_proxy['sync']()
            if isinstance(widget, ttk.Combobox) and hasattr(widget, '_locale_values'):
                widget.configure(values=widget._locale_values)
            if isinstance(widget, ttk.Treeview):
                for column, original in getattr(widget, '_locale_headings', {}).copy().items():
                    widget.heading(column, text=original)
                columns = tuple(widget['columns'])
                enum_columns = {'done', 'outcome', 'status', 'kind', 'before', 'after', 'stage', 'reason', 'field'}
                for item in widget.get_children():
                    values = widget.item(item, 'values')
                    widget.item(item, values=tuple(self.tr(v) if columns[i] in enum_columns else v for i, v in enumerate(values)))
            if isinstance(widget, ttk.Notebook):
                for child, original in getattr(widget, '_locale_tabs', {}).copy().items():
                    if child in widget.tabs():
                        widget.tab(child, text=original)
            if isinstance(widget, tk.Menu):
                for index, original in getattr(widget, '_locale_labels', {}).copy().items():
                    widget.entryconfigure(index, label=self.tr(original))
            if isinstance(widget, tk.Canvas):
                if hasattr(widget, 'draw'):
                    if getattr(widget, 'auto_width', False) and hasattr(widget, 'text_font'):
                        widget.configure(text=widget.text)
                    else:
                        widget.draw()
                else:
                    for item, original in getattr(widget, '_locale_items', {}).copy().items():
                        if widget.type(item) == 'text':
                            widget.itemconfigure(item, text=original)
            for child in widget.winfo_children():
                walk(child)
        walk(root)


def _localizer(widget):
    try:
        return getattr(widget._root(), 'locale', None)
    except (AttributeError, tk.TclError):
        return None


def install_localization():
    """Adapt native controls once; localization only applies to roots with a Localizer."""
    if getattr(tk.Misc, '_jobspy_localized', False):
        return
    tk.Misc._jobspy_localized = True
    original_options = tk.Misc._options
    def options(widget, cnf, kw=None):
        opts = dict(tk._cnfmerge(cnf))
        if kw:
            opts.update(kw)
        locale = _localizer(widget)
        if locale:
            for key in ('text', 'label', 'title', 'message', 'detail'):
                value = opts.get(key)
                if isinstance(value, str) and not getattr(widget, '_literal_text', False):
                    if key == 'text' and not isinstance(widget, (tk.Canvas, tk.Menu)):
                        widget._locale_options = getattr(widget, '_locale_options', {})
                        widget._locale_options[key] = value
                    opts[key] = locale.tr(value)
            if isinstance(widget, ttk.Combobox) and 'values' in opts and not getattr(widget, '_literal_values', False):
                widget._locale_values = tuple(opts['values'])
                opts['values'] = tuple(locale.tr(v) for v in opts['values'])
            source = opts.get('textvariable')
            if isinstance(source, tk.Variable) and isinstance(widget, (tk.Label, ttk.Label, ttk.Combobox)):
                proxy = getattr(widget, '_locale_proxy', None)
                if not proxy or source not in (proxy['source'], proxy['display']):
                    display, busy = tk.StringVar(master=widget._root()), {'value': False}
                    def sync(*_):
                        busy['value'] = True
                        display.set(source.get() if getattr(widget, '_literal_values', False) else locale.tr(source.get()))
                        busy['value'] = False
                    def changed(*_):
                        if busy['value']:
                            return
                        value = display.get()
                        choices = getattr(widget, '_locale_values', ())
                        canonical = value if getattr(widget, '_literal_values', False) else next((x for x in choices if locale.tr(x) == value), value)
                        busy['value'] = True
                        source.set(canonical)
                        busy['value'] = False
                    source_trace = source.trace_add('write', sync)
                    display_trace = display.trace_add('write', changed) if isinstance(widget, ttk.Combobox) else None
                    proxy = widget._locale_proxy = dict(source=source, display=display, sync=sync)
                    def cleanup(event):
                        if event.widget is widget:
                            try:
                                source.trace_remove('write', source_trace)
                                if display_trace:
                                    display.trace_remove('write', display_trace)
                            except tk.TclError:
                                pass
                    def attach_cleanup():
                        if widget.winfo_exists():
                            widget.bind('<Destroy>', cleanup, add='+')
                    widget._root().after_idle(attach_cleanup)
                    sync()
                opts['textvariable'] = proxy['display']
        return original_options(widget, opts)
    tk.Misc._options = options

    original_title = tk.Wm.wm_title
    def title(widget, string=None):
        if string is not None:
            widget._locale_title = string
            locale = _localizer(widget)
            if locale:
                string = locale.tr(string)
        return original_title(widget, string)
    tk.Wm.title = tk.Wm.wm_title = title

    original_heading = ttk.Treeview.heading
    def heading(widget, column, option=None, **kw):
        if 'text' in kw:
            widget._locale_headings = getattr(widget, '_locale_headings', {})
            widget._locale_headings[column] = kw['text']
            locale = _localizer(widget)
            if locale:
                kw['text'] = locale.tr(kw['text'])
        return original_heading(widget, column, option, **kw)
    ttk.Treeview.heading = heading

    original_insert = ttk.Treeview.insert
    def tree_insert(widget, parent, index, iid=None, **kw):
        locale = _localizer(widget)
        if locale and 'values' in kw:
            columns = tuple(widget['columns'])
            enums = {'done', 'outcome', 'status', 'kind', 'before', 'after', 'stage', 'reason', 'field'}
            kw['values'] = tuple(locale.tr(value) if i < len(columns) and columns[i] in enums else value
                                 for i, value in enumerate(kw['values']))
        return original_insert(widget, parent, index, iid, **kw)
    ttk.Treeview.insert = tree_insert

    original_add, original_tab = ttk.Notebook.add, ttk.Notebook.tab
    def notebook_add(widget, child, **kw):
        if 'text' in kw:
            widget._locale_tabs = getattr(widget, '_locale_tabs', {})
            widget._locale_tabs[str(child)] = kw['text']
            locale = _localizer(widget)
            if locale:
                kw['text'] = locale.tr(kw['text'])
        return original_add(widget, child, **kw)
    def notebook_tab(widget, tab_id, option=None, **kw):
        if 'text' in kw:
            locale = _localizer(widget)
            if locale:
                kw['text'] = locale.tr(kw['text'])
        return original_tab(widget, tab_id, option, **kw)
    ttk.Notebook.add, ttk.Notebook.tab = notebook_add, notebook_tab

    original_menu_add = tk.Menu.add
    def menu_add(widget, itemType, cnf={}, **kw):
        opts = dict(cnf, **kw)
        result = original_menu_add(widget, itemType, **opts)
        if 'label' in opts:
            widget._locale_labels = getattr(widget, '_locale_labels', {})
            widget._locale_labels[widget.index('end')] = opts['label']
        return result
    tk.Menu.add = menu_add

    original_text, original_delete = tk.Canvas.create_text, tk.Canvas.delete
    def canvas_text(widget, *args, **kw):
        item = original_text(widget, *args, **kw)
        if 'text' in kw:
            widget._locale_items = getattr(widget, '_locale_items', {})
            widget._locale_items[item] = kw['text']
        return item
    def canvas_delete(widget, *args):
        items = getattr(widget, '_locale_items', {})
        if 'all' in args:
            items.clear()
        else:
            for tag in args:
                for item in widget.find_withtag(tag):
                    items.pop(item, None)
        return original_delete(widget, *args)
    tk.Canvas.create_text, tk.Canvas.delete = canvas_text, canvas_delete
