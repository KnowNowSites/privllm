"""Wrapper entrypoint for PyInstaller.

PyInstaller executes the target file as a standalone script, which breaks
relative imports inside privllm_sup. This wrapper uses absolute imports so
PyInstaller treats privllm_sup as a proper package.

Also forces stdout/stderr to UTF-8 so non-ASCII characters in banners
(e.g. the warning symbol) don't crash on Windows when the process is
spawned without a UTF-8 terminal attached.
"""
import sys

# Reconfigure stdio to UTF-8 BEFORE any other imports that might print.
# The installed app's sidecar is spawned with a pipe, which defaults to
# cp1252 on Windows, and printing any non-Latin-1 char crashes the process.
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

from privllm_sup.app import main

if __name__ == "__main__":
    main()