"""Coordinate caller cancellation with the confined Linux worker's input acknowledgement."""
import threading

from asc.dev_worker import run_probe


def diagnostic(row):
    """Return lifecycle evidence for one fixed worker, omitting the repeated identity manifest."""
    fields = ("scope", "kind", "status", "code", "request_sha256", "worker_request_sha256",
              "limits", "usage", "output", "checks")
    return {field: row[field] for field in fields}


def cancel_wait_probe(payload, *, on_acknowledged=None, on_launch=None, on_requested=None):
    """Return (receipt, acknowledged, cancellation_requested) for one real timeout probe.

    Start the independent cancellation controller only when the supervisor has
    validated the worker's ready frame and exact-input acknowledgement.
    """
    cancel = threading.Event()
    def request_cancellation():
        if on_requested is not None:
            on_requested()
        cancel.set()

    controller = threading.Thread(target=request_cancellation, name="asc-caller-cancellation")

    class Acknowledgement(threading.Event):
        def set(self):
            if on_acknowledged is not None:
                on_acknowledged()
            super().set()
            controller.start()

    started = Acknowledgement()
    try:
        row = run_probe("timeout", payload, cancel=cancel, started=started, on_launch=on_launch)
    finally:
        if controller.ident is not None:
            controller.join()
    return row, started.is_set(), cancel.is_set()
