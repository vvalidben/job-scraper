"""Browser capture pairing and lifecycle, kept on the desktop thread."""
import os
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

from jobspy_capture import CaptureServer, connection_token, DEFAULT_PORT
from jobspy_paths import RESOURCE_DIR
from jobspy_studio import SURFACE, MUTED


class CaptureUI:
    def init_capture(self):
        self.capture_server = None
        self._capture_timer = None
        self.capture_error = ''
        if self.store.get('capture_enabled', False):
            self.start_capture()
        self._capture_timer = self.after(750, self.capture_tick)

    def start_capture(self):
        if self.capture_server:
            return
        try:
            self.capture_server = CaptureServer(self.store, self.store.get('capture_port', DEFAULT_PORT))
            self.capture_error = ''
        except OSError:
            self.capture_error = 'The capture port is already in use. Choose another port or close the other Studio copy.'

    def stop_capture(self):
        if self.capture_server:
            self.capture_server.close()
            self.capture_server = None

    def capture_tick(self):
        if self._closing:
            return
        if self.capture_server and self.capture_server.changed.is_set():
            self.capture_server.changed.clear()
            self.reload_jobs()
            self.status.set(self.tr('Browser posting saved. Find it in Saved library.'))
        self._capture_timer = self.after(750, self.capture_tick)

    def browser_capture_dialog(self):
        win = self.window('Save from browser', '760x660')
        area = self.scroll(win, SURFACE)
        area.pack(fill='both', expand=True, padx=22, pady=18)
        body = area.body
        self.wrapped(body, 'Bring a posting into Studio', 20, True).pack(fill='x')
        self.wrapped(body, 'The Chrome / Edge extension captures the current posting when you click it. Review the title, company and description, then save. Studio must be open with browser capture enabled.', 10, fg=MUTED).pack(fill='x', pady=12)
        from jobspy_studio import Toggle
        enabled = tk.BooleanVar(value=self.store.get('capture_enabled', False))
        port = tk.StringVar(value=str(self.store.get('capture_port', DEFAULT_PORT)))
        status = tk.StringVar()
        def refresh_status():
            status.set(self.tr('Browser capture is ready.' if self.capture_server else self.capture_error or 'Browser capture is disabled.'))
        self.label(body, '', fg=MUTED, textvariable=status, wraplength=650, justify='left').pack(fill='x', pady=8)
        Toggle(body, self, 'Enable capture while Studio is open', enabled, height=42).pack(fill='x')
        self.label(body, 'Local connection port', fg=MUTED).pack(fill='x', pady=(10, 4))
        self.entry(body, port).pack(fill='x')
        def apply():
            try:
                number = int(port.get())
                if not 1024 <= number <= 65535:
                    raise ValueError()
            except ValueError:
                messagebox.showerror('Connection port', 'Choose a port between 1024 and 65535.', parent=win)
                return
            self.stop_capture()
            self.store.set('capture_port', number)
            self.store.set('capture_enabled', enabled.get())
            if enabled.get():
                self.start_capture()
            refresh_status()
        self.button(body, 'Apply connection settings', apply, True).pack(fill='x', pady=12)
        self.wrapped(body, '1. Open chrome://extensions or edge://extensions. Enable Developer mode and choose Load unpacked.', 10).pack(fill='x', pady=(10, 4))
        self.wrapped(body, '2. Select the browser-extension folder shown below. Pin JobSpy Studio Capture to your browser toolbar.', 10).pack(fill='x', pady=4)
        folder = Path(RESOURCE_DIR) / 'browser-extension'
        folder_text = tk.StringVar(value=str(folder))
        ttk.Entry(body, textvariable=folder_text, state='readonly').pack(fill='x', pady=5)
        def open_folder():
            os.startfile(folder)
        self.button(body, 'Open extension folder', open_folder).pack(fill='x', pady=5)
        self.wrapped(body, '3. Copy the connection key below into the extension connection settings. Use the same port in Studio and the extension.', 10).pack(fill='x', pady=(10, 4))
        token = tk.StringVar(value=connection_token(self.store))
        ttk.Entry(body, textvariable=token, state='readonly', show='•').pack(fill='x', pady=5)
        def copy():
            self.clipboard_clear()
            self.clipboard_append(token.get())
            status.set(self.tr('Connection key copied. Paste it into the extension.'))
        self.button(body, 'Copy connection key', copy).pack(fill='x', pady=5)
        def rotate():
            self.stop_capture()
            self.store.set('capture_token', '')
            token.set(connection_token(self.store))
            if self.store.get('capture_enabled', False):
                self.start_capture()
            refresh_status()
        self.button(body, 'Reset connection key', rotate).pack(fill='x', pady=5)
        self.wrapped(body, 'The connection is local to this computer. The extension reads only the page you capture; it does not submit applications. Resetting the key disconnects previously paired extensions.', 9, fg=MUTED).pack(fill='x', pady=12)
        win.capture_enabled, win.capture_port, win.capture_apply = enabled, port, apply
        refresh_status()
        return win
