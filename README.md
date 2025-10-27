# OpenAI Credit Balance — macOS Menubar App (Python)

This small Python app displays your OpenAI credit balance in the macOS system bar and auto-updates it on a configurable interval.

Features
- Shows remaining credits (based on OpenAI's billing/credit_grants endpoint).
- Auto refresh (default: every 5 minutes).
- Stores your API key securely using macOS Keychain via the `keyring` library.
- Quick actions from the menubar: Refresh, change API key, change interval, open billing dashboard, quit.

Requirements
- macOS
- Python 3.8+
- pip

Install
1. Clone or copy the files to a folder.
2. Install dependencies:
```bash
pip install -r requirements.txt
```

Run
```bash
python3 app.py
```

Usage
- On first run, click the menubar app and choose "Set API key…" to enter your OpenAI session key (sess-...).
- The app will store the key in your macOS Keychain.
- Balance auto-updates on the default interval (5 minutes). Change the interval in "Set refresh interval…".
- Click "Open billing dashboard" to go to the OpenAI billing page.

How to get OpenAI Session key
- Log in to https://platform.openai.com/settings/organization/billing/overview with DevTools open (Cmd+Option+I).
- On the Network tab, filter for "credit_grants" and find the request to `https://api.openai.com/v1/dashboard/billing/credit_grants`.
- Copy the `authorization` header value (starts with `Bearer sess-...`).

How it works
- The app uses the OpenAI endpoint:
  - GET https://api.openai.com/v1/dashboard/billing/credit_grants
- It reads `total_granted` and `total_used` from that response and displays `total_granted - total_used`.

Notes & Troubleshooting
- If you see "no key" in the menu bar, add your API key via the "Set API key…" menu.
- If the app shows "invalid key" or "err", check your API key and network connectivity.
- The app depends on the structure of OpenAI's billing API response (fields like `total_granted`, `total_used`); if OpenAI changes the endpoint or fields, the app may need updates.
- `keyring` uses the macOS Keychain backend by default; no plaintext API key files are written.

Packaging (optional)
- To make an app bundle for macOS you can use `py2app` or other bundlers. This script is intended to be a simple, easy-to-run prototype.

Security
- Your API key is stored with the `keyring` package into the system keychain (macOS Keychain) under the service name `openai-menubar` and your system username.

License
- Use freely. No warranty.

---

Building a macOS app with py2app

This project includes a `setup.py` configured for `py2app`. Below are step-by-step instructions to build a development (alias) or production app bundle on macOS.

1) Recommended: create and activate a virtualenv

Using a virtual environment keeps builds reproducible and avoids picking up packages from a global Anaconda or system Python.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
```

2) Install build-time dependencies

You need `py2app` available in the environment. The project already lists runtime deps in `requirements.txt`.

```bash
pip install -r requirements.txt py2app
```

3) Quick development build (alias mode)

Alias mode (-A) creates a small wrapper app that references your source files. It's fast and convenient for iterative development because you don't need to rebuild every change.

```bash
# Build in alias (development) mode
python3 setup.py py2app -A

# Open the generated app (check the exact name under dist/)
open dist/*.app
```

While running the alias app you can edit `app.py` and most changes will be picked up immediately because the bundle references your live source files.

4) Full production build

When you're ready to produce a self-contained .app that you can distribute, run a normal build:

```bash
python3 setup.py py2app
```

The output will be placed under `dist/`. Inspect the generated app bundle there. You can run it with:

```bash
open dist/*.app
```

Or run the binary directly for debug output:

```bash
# show console output (replace <name> with the actual app filename)
./dist/<APP_NAME>.app/Contents/MacOS/<APP_NAME>
```

5) About the hardcoded libffi path in `setup.py`

`setup.py` currently sets a LIBFFI_DYLIB variable with a path pointing at an Anaconda env:

    LIBFFI_DYLIB = os.path.expanduser('/opt/anaconda3/envs/openai-balance/lib/libffi.8.dylib')

This is necessary only if your Python runtime requires bundling a specific libffi dynamic library (common with some Anaconda/Conda builds). On a typical system Python you can usually remove the `frameworks` entry or update the path to match your environment.

To locate a libffi library on your system, try one of these:

```bash
# Try Python's helper
python3 -c "import ctypes.util; print(ctypes.util.find_library('ffi'))"

# Or search common locations (may take a few seconds)
find /usr /opt -name 'libffi*.dylib' 2>/dev/null | head -n 20
```

If you don't use Anaconda/Conda, try commenting out the `frameworks` entry in `setup.py` before building. If you do need a specific libffi, update the `LIBFFI_DYLIB` path to the library you found.

6) Common build troubleshooting

- Missing py2app: install it into the same Python environment you're using to run `setup.py`.
- app doesn't start or crashes on launch: run the binary from the bundle's `Contents/MacOS/` to see console output and Python tracebacks.
- Duplicate menu items / weird macOS menu behavior: this app contains defensive logic trying to avoid duplication; check `/tmp/openai_menubar.log` for diagnostic logs written by the app at runtime.
- Keyring issues: first run may prompt for permission to add items to the macOS Keychain. Ensure the user account has permission to access Keychain entries.
- Gatekeeper (notarization / signing): when distributing outside your machine, macOS may block unsigned apps. For distribution, sign and optionally notarize your app.

7) Quick verification after build

- Run the app from `dist/` and use the menu to "Set API key…" to save a test API key (or run the app normally and set your real key).
- Use the "Refresh now" action to force an immediate balance fetch.

8) Rebuild notes

- When using alias mode (`-A`) you don't need to rebuild on source changes. To test a full rebuild, run `python3 setup.py py2app` again.
- If you change `setup.py`, remove `build/` and `dist/` before rebuilding to avoid stale artifacts:

```bash
rm -rf build/ dist/
python3 setup.py py2app
```

If you'd like, I can also:
- Add a small Makefile or convenience scripts to automate the common build commands.
- Patch `setup.py` to automatically discover a suitable libffi or make the `frameworks` entry optional.

If you want me to update `setup.py` to remove or make the `LIBFFI_DYLIB` handling safer, tell me and I'll apply a targeted change and run a quick error check.
