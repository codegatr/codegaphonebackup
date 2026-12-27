import PyInstaller.__main__

PyInstaller.__main__.run(
    [
        "--clean",
        "--noconfirm",
        "--onefile",
        "--windowed",
        "--name",
        "CODEGA-Setup",
        "--icon",
        "codega.ico",
        "--add-data",
        "*.png:.",
        "--add-data",
        "codega.ico:.",
        "--hidden-import",
        "win32timezone",
        "--exclude-module",
        "numpy",
        "--exclude-module",
        "PIL",
        "setup.py",
    ]
)
