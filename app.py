#!/usr/bin/env python3
"""
OpenAI Credit Balance macOS Menubar App

- Shows your remaining OpenAI credits in the macOS status bar.
- Auto-updates on an interval (default 5 minutes).
- Stores your OpenAI API key in macOS Keychain via the `keyring` library.
- Uses the OpenAI billing endpoint: /v1/dashboard/billing/credit_grants

Dependencies: rumps, requests, keyring
Run: python3 app.py
"""
import getpass
import queue
import threading
import threading as _threading
import traceback
import webbrowser

import keyring
import requests
import rumps

SERVICE_NAME = "openai-menubar"
DEFAULT_INTERVAL_SECONDS = 300  # 5 minutes
CREDIT_ENDPOINT = "https://api.openai.com/v1/dashboard/billing/credit_grants"
BILLING_URL = "https://platform.openai.com/account/billing/overview"


class OpenAICreditApp(rumps.App):
    def __init__(self):
        super().__init__("OpenAI")
        self.username = getpass.getuser()
        self.service = SERVICE_NAME
        self.update_interval = DEFAULT_INTERVAL_SECONDS
        self._timer = None
        # Locks to avoid concurrent refreshes or concurrent menu updates
        self._menu_lock = threading.Lock()
        self._refresh_lock = threading.Lock()
        # Queue to marshal menu updates onto the main thread
        self._menu_queue = queue.Queue()
        # Start a short rumps.Timer on the main thread to process queued menu updates
        self._menu_timer = rumps.Timer(self._process_menu_queue, 0.25)
        self._menu_timer.start()

        # Start with a placeholder title immediately
        self.title = "OpenAI: —"

        # Build initial static menu (will be replaced when we have data)
        self._set_menu([
            rumps.MenuItem("Refresh now", callback=self.refresh_now),
            rumps.MenuItem("Set API key…", callback=self.set_api_key),
            rumps.MenuItem("Set refresh interval…", callback=self.set_interval),
            rumps.MenuItem("Open billing dashboard", callback=self.open_billing),
            None,
            rumps.MenuItem("Quit", callback=rumps.quit_application),
        ])

        # Persistent MenuItem objects (create once and reuse) to avoid duplication
        self.refresh_item = rumps.MenuItem("Refresh now", callback=self.refresh_now)
        self.set_key_item = rumps.MenuItem("Set API key…", callback=self.set_api_key)
        self.set_interval_item = rumps.MenuItem("Set refresh interval…", callback=self.set_interval)
        self.open_billing_item = rumps.MenuItem("Open billing dashboard", callback=self.open_billing)
        self.quit_item = rumps.MenuItem("Quit", callback=rumps.quit_application)

        # Value items that we'll update in-place
        self.balance_item = rumps.MenuItem("Balance: —", callback=lambda _: None)
        self.total_granted_item = rumps.MenuItem("Total granted: —", callback=lambda _: None)
        self.total_used_item = rumps.MenuItem("Total used: —", callback=lambda _: None)

        # Kick off the first refresh (non-blocking)
        self._start_timer()
        # Immediately run a refresh in a separate thread so the UI doesn't block
        threading.Thread(target=self._refresh_once, daemon=True).start()

    # Helper to safely replace the menu to avoid duplicate entries
    def _set_menu(self, items):
        # If we're already on the main thread, apply immediately for responsiveness
        if _threading.current_thread() is _threading.main_thread():
            self._apply_menu(items)
            return
        # Otherwise enqueue the menu update; the main-thread timer will apply it
        try:
            # Only keep the latest queued menu to avoid backlog of intermediate states
            while True:
                # toss previous queued menu (non-blocking)
                self._menu_queue.get_nowait()
        except Exception:
            pass
        self._menu_queue.put(items)

    def _apply_menu(self, items):
        # Must be called on the main thread
        with self._menu_lock:
            # If the new items match current menu labels, skip reapplying to avoid duplication
            try:
                def _label_of(item):
                    if item is None:
                        return None
                    try:
                        return getattr(item, 'title', str(item))
                    except Exception:
                        return str(item)

                try:
                    current_labels = [_label_of(i) for i in list(self.menu)]
                except Exception:
                    current_labels = None
                new_labels = [_label_of(i) for i in list(items)]
                if current_labels is not None and current_labels == new_labels:
                    # identical menu already present; skip
                    return
            except Exception:
                # if anything fails, continue with reapply
                pass
            # stop menu-timer to prevent re-entrant menu changes
            try:
                if hasattr(self, '_menu_timer') and self._menu_timer is not None:
                    try:
                        self._menu_timer.stop()
                    except Exception:
                        pass
            except Exception:
                pass
            # Diagnostic logging: record current/new labels and ids to help diagnose duplication
            try:
                def _debug_list(lst):
                    out = []
                    for it in lst:
                        if it is None:
                            out.append('<SEP>')
                        else:
                            try:
                                title = getattr(it, 'title', str(it))
                            except Exception:
                                title = str(it)
                            out.append(f"{title}({id(it)})")
                    return out

                try:
                    cur_debug = _debug_list(list(self.menu))
                except Exception:
                    cur_debug = ['<ERR>']
                new_debug = _debug_list(list(items))
                try:
                    with open('/tmp/openai_menubar.log', 'a') as f:
                        f.write(f'Before apply: count={len(cur_debug)} labels={cur_debug}\n')
                        f.write(f'Applying new: count={len(new_debug)} labels={new_debug}\n')
                except Exception:
                    pass
            except Exception:
                pass
            try:
                # Clear existing items
                if hasattr(self.menu, 'clear'):
                    try:
                        self.menu.clear()
                    except Exception:
                        # fallback to deleting by index
                        while len(self.menu) > 0:
                            del self.menu[0]
                else:
                    while len(self.menu) > 0:
                        del self.menu[0]
            except Exception:
                # best-effort; continue to assign
                pass
            # Assign new items
            try:
                self.menu = items
            except Exception:
                # last-resort: try assigning a shallow copy
                try:
                    self.menu = list(items)
                except Exception:
                    # give up; log to disk for diagnosis
                    try:
                        with open('/tmp/openai_menubar.log', 'a') as f:
                            f.write('Failed to assign menu\n')
                    except Exception:
                        pass
            # More diagnostic logging: after assignment, record resulting menu
            try:
                try:
                    final_debug = _debug_list(list(self.menu))
                except Exception:
                    final_debug = ['<ERR>']
                try:
                    with open('/tmp/openai_menubar.log', 'a') as f:
                        f.write(f'After apply: count={len(final_debug)} labels={final_debug}\n')
                except Exception:
                    pass
            except Exception:
                pass
            # restart menu-timer
            try:
                if hasattr(self, '_menu_timer') and self._menu_timer is not None:
                    try:
                        self._menu_timer.start()
                    except Exception:
                        pass
            except Exception:
                pass

    def _process_menu_queue(self, _=None):
        # This runs on the main thread via rumps.Timer; drain latest queued menu and apply
        latest = None
        try:
            while True:
                latest = self._menu_queue.get_nowait()
        except Exception:
            pass
        if latest is not None:
            try:
                # log for diagnostics
                try:
                    with open('/tmp/openai_menubar.log', 'a') as f:
                        f.write(f'Applying queued menu (items={len(latest)})\n')
                except Exception:
                    pass
                self._apply_menu(latest)
            except Exception:
                traceback.print_exc()

    # Timer handling
    def _start_timer(self):
        if self._timer:
            self._timer.cancel()
        self._timer = threading.Timer(self.update_interval, self._on_timer)
        self._timer.daemon = True
        self._timer.start()

    def _on_timer(self):
        # Run refresh in a background thread to avoid blocking the timer thread
        try:
            threading.Thread(target=self._refresh_once, daemon=True).start()
        except Exception:
            traceback.print_exc()
        finally:
            # schedule next run
            self._start_timer()

    # rumps callback for manual refresh
    def refresh_now(self, _=None):
        # Start a refresh only if one isn't already running
        if self._refresh_lock.locked():
            return
        threading.Thread(target=self._refresh_once, daemon=True).start()

    # core refresh logic
    def _refresh_once(self):
        # Prevent concurrent refresh operations
        if not self._refresh_lock.acquire(blocking=False):
            return
        try:
            api_key = keyring.get_password(self.service, self.username)
            if not api_key:
                # No API key set
                self._set_no_key_state()
                return

            headers = {"Authorization": f"Bearer {api_key}"}
            try:
                resp = requests.get(CREDIT_ENDPOINT, headers=headers, timeout=10)
            except Exception as e:
                # Network error
                self.title = "OpenAI: network err"
                self._set_error_menu(str(e))
                return

            if resp.status_code == 401:
                # Unauthorized - likely invalid API key
                self.title = "OpenAI: invalid key"
                self._set_error_menu("Unauthorized (invalid API key).")
                return
            if resp.status_code != 200:
                self.title = f"OpenAI: err {resp.status_code}"
                self._set_error_menu(f"HTTP {resp.status_code}: {resp.text}")
                return

            try:
                data = resp.json()
            except Exception:
                self.title = "OpenAI: bad resp"
                self._set_error_menu("Failed to parse JSON response.")
                return

            # The response should contain total_granted and total_used fields.
            total_granted = data.get("total_granted")
            total_used = data.get("total_used")

            # Fallback to compute from 'grants' if totals missing
            if total_granted is None or total_used is None:
                try:
                    grants = data.get("grants", [])
                    total_granted = sum(float(g.get("amount", 0)) for g in grants)
                    # total_used may still be present; if not, leave None
                    total_used = float(data.get("total_used", 0) or 0)
                except Exception:
                    total_granted = None
                    total_used = None

            # Compute remaining (if possible)
            if total_granted is None and total_used is None:
                self.title = "OpenAI: unknown"
                self._set_error_menu("API returned no billing totals.")
                return

            # Ensure numeric
            total_granted = float(total_granted or 0.0)
            total_used = float(total_used or 0.0)
            remaining = total_granted - total_used

            # Update title and menu
            self.title = f"OpenAI: ${remaining:.2f}"
            self._build_data_menu(remaining, total_granted, total_used)
        finally:
            try:
                self._refresh_lock.release()
            except RuntimeError:
                # already released or not acquired
                pass

    # UI state helpers
    def _set_no_key_state(self):
        self.title = "OpenAI: no key"
        # Reuse persistent items
        self._set_menu([
            self.set_key_item,
            self.quit_item,
        ])

    def _set_error_menu(self, message: str):
        # Keep the error visible in the menu and provide quick actions
        # Create or update a persistent error item to avoid duplicates
        try:
            if not hasattr(self, 'error_item'):
                self.error_item = rumps.MenuItem(f"Error: {message}", callback=lambda _: None)
            else:
                self.error_item.title = f"Error: {message}"
        except Exception:
            self.error_item = rumps.MenuItem(f"Error: {message}", callback=lambda _: None)
        self._set_menu([
            self.error_item,
            None,
            self.refresh_item,
            self.set_key_item,
            self.open_billing_item,
            None,
            self.quit_item,
        ])

    def _build_data_menu(self, remaining, total_granted, total_used):
        # Show read-only info + actions
        # Update persistent value items in-place to avoid creating new MenuItem objects
        try:
            self.balance_item.title = f"Balance: ${remaining:.2f}"
        except Exception:
            self.balance_item = rumps.MenuItem(f"Balance: ${remaining:.2f}", callback=lambda _: None)
        try:
            self.total_granted_item.title = f"Total granted: ${total_granted:.2f}"
        except Exception:
            self.total_granted_item = rumps.MenuItem(f"Total granted: ${total_granted:.2f}", callback=lambda _: None)
        try:
            self.total_used_item.title = f"Total used: ${total_used:.2f}"
        except Exception:
            self.total_used_item = rumps.MenuItem(f"Total used: ${total_used:.2f}", callback=lambda _: None)

        items = [
            self.balance_item,
            self.total_granted_item,
            self.total_used_item,
            None,
            self.refresh_item,
            self.set_key_item,
            self.set_interval_item,
            self.open_billing_item,
            None,
            self.quit_item,
        ]
        self._set_menu(items)

    # Actions
    def set_api_key(self, _=None):
        existing = keyring.get_password(self.service, self.username) or ""
        w = rumps.Window(title="Set OpenAI API key",
                         message="Enter your OpenAI API Key (sk-...):",
                         default_text=existing,
                         ok="Save", cancel="Cancel")
        resp = w.run()
        if resp.clicked:
            key = resp.text.strip()
            if not key:
                rumps.alert("Empty key, nothing saved.")
                return
            keyring.set_password(self.service, self.username, key)
            rumps.notification("OpenAI Menubar", "API key saved", "Stored securely in Keychain.")
            # Trigger immediate refresh
            threading.Thread(target=self._refresh_once, daemon=True).start()

    def set_interval(self, _=None):
        w = rumps.Window(title="Refresh interval (minutes)",
                         message="Enter how often to update the balance (in minutes):",
                         default_text=str(int(self.update_interval // 60)),
                         ok="Save", cancel="Cancel")
        resp = w.run()
        if resp.clicked:
            try:
                minutes = float(resp.text.strip())
                if minutes <= 0:
                    raise ValueError("Must be > 0")
                self.update_interval = max(1, int(minutes * 60))
                self._start_timer()
                rumps.notification("OpenAI Menubar", "Interval updated", f"Updates every {minutes:.1f} minutes.")
            except Exception:
                rumps.alert("Invalid interval. Please enter a positive number (minutes).")

    def open_billing(self, _=None):
        webbrowser.open(BILLING_URL)


if __name__ == "__main__":
    OpenAICreditApp().run()
