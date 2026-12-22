# Third-party software

The Windows builds of DEV HUB include, unmodified:

- Python, Python Software Foundation License: https://docs.python.org/3/license.html
- Qt 6 and PySide6, GNU LGPL version 3: https://www.qt.io/licensing/open-source-lgpl-obligations
  License text: https://www.gnu.org/licenses/lgpl-3.0.html
  Source: https://download.qt.io/official_releases/QtForPython/ and
  https://download.qt.io/official_releases/qt/
- PyInstaller bootloader, GPL 2.0 with an exception that allows distributing the built program:
  https://pyinstaller.org/en/stable/license.html

Qt and PySide6 are separate DLL files in the `_internal` folder. You may replace them with your
own compatible build, as the LGPL allows.

Icons are based on Lucide, ISC License: https://lucide.dev/license
