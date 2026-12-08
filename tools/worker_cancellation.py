"""Coordinate caller cancellation with the confined Linux worker's input acknowledgement."""
import threading

from asc.dev_worker import run_probe


def diagnostic(row):
    """Return lifecycle evidence for one fixed worker, omitting the repeated identity manifest."""
    fields = ("scope", "kind", "status", "code", "request_sha256", "worker_request_sha256",
              "limits", "usage", "output", "checks")
    return {field: row[field] for field in fields}


def cancel_wait_probe(payload):
    """Return (receipt, acknowledged, cancellation_requested) for one real timeout probe.

    The worker retains the request's deadline. A failure before acknowledgement
    wakes the controller for cleanup without treating that wakeup as cancellation.
    """
    started, cancel, done = threading.Event(), threading.Event(), threading.Event()

    def controller():
        started.wait()
        if not done.is_set():
            cancel.set()

    thread = threading.Thread(target=controller)
    thread.start()
    try:
        row = run_probe("timeout", payload, cancel=cancel, started=started)
        return row, started.is_set(), cancel.is_set()
    finally:
        done.set()
        started.set()
        thread.join()
