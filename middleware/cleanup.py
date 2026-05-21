"""
middleware/cleanup.py
Auto-schedule deletion of temp files after responses are sent.
"""

import os
import time
import threading

from flask import g


def cleanup_after_response(paths: list, delay_seconds: int = 60):
    """
    Schedule deletion of a list of file paths in a background thread.
    Called from route handlers after sending the file response.
    """
    def _run():
        time.sleep(delay_seconds)
        for p in paths:
            try:
                if p and os.path.exists(p):
                    os.remove(p)
            except Exception as e:
                print(f"[cleanup] Failed to delete {p}: {e}")

    t = threading.Thread(target=_run, daemon=True)
    t.start()
