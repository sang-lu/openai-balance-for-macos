import os.path

from setuptools import setup

APP = ['app.py']
DATA_FILES = []
LIBFFI_DYLIB = os.path.expanduser('/opt/anaconda3/envs/openai-balance/lib/libffi.8.dylib')
OPTIONS = {
    'argv_emulation': True,
    'includes': ['imp'],
    'packages': [
        'keyring',
        'requests',
        'rumps',
        'charset_normalizer',
    ],
    'frameworks': [LIBFFI_DYLIB],
    'plist': {
        'LSUIElement': True,  # hide Dock icon, useful for menubar apps
        'CFBundleName': 'OpenAI Credit Balance',
    },
    # 'iconfile': 'icon.icns',  # optional: include an .icns icon in the app
}

setup(
    app=APP,
    name='OpenAI Credit Balance',
    data_files=DATA_FILES,
    options={'py2app': OPTIONS},
    setup_requires=['py2app'],
)
