"""Build macOS .app bundle with py2app."""

from __future__ import annotations

from setuptools import setup

APP = ["app.py"]
DATA_FILES = ["config.example.toml", "assets/icon.icns"]
ICON_FILE = "assets/icon.icns"
OPTIONS = {
    "iconfile": ICON_FILE,
    "argv_emulation": False,
    "packages": [
        "json",
        "datetime",
        "pathlib",
        "collections",
        "PyQt6",
    ],
    "includes": ["tomllib", "tomli", "usage", "billing", "dashboard"],
    "plist": {
        "CFBundleName": "Kimi Code Usage",
        "CFBundleDisplayName": "Kimi Code Usage",
        "CFBundleIdentifier": "com.kimi-code-usage.app",
        "CFBundleVersion": "1.2.1",
        "CFBundleShortVersionString": "1.2.1",
        "LSMinimumSystemVersion": "11.0",
        # Menu-bar-first app; dashboard is opened on demand
        "LSUIElement": True,
        "NSHighResolutionCapable": True,
    },
}

setup(
    app=APP,
    name="Kimi Code Usage",
    data_files=DATA_FILES,
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
)
