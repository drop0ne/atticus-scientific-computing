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

    Start the independent cancellation controller only when the supervisor has
    validated the worker's ready frame and exact-input acknowledgement.
    """
    cancel = threading.Event()
    controller = threading.Thread(target=cancel.set, name="asc-caller-cancellation")

    class Acknowledgement(threading.Event):
        def set(self):
            super().set()
            controller.start()

    started = Acknowledgement()
    try:
        row = run_probe("timeout", payload, cancel=cancel, started=started)
    finally:
        if controller.ident is not None:
            controller.join()
    return row, started.is_set(), cancel.is_set()
