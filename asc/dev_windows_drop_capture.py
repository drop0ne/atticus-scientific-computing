"""Observe one genuine worker with the capability-drop keyword on a disposable CI VM.

A WFP engine option is machine-wide and survives a reboot. It requires a
non-dynamic session. The normal developer worker never calls this context.
https://learn.microsoft.com/windows/win32/api/fwpmu/nf-fwpmu-fwpmenginesetoption0
https://learn.microsoft.com/windows/win32/api/fwpmu/nf-fwpmu-fwpmenginegetoption0
https://docs.github.com/actions/reference/workflows-and-actions/variables
"""
from contextlib import contextmanager
import ctypes as ct
import os
import platform
import sys

from .dev_windows_appcontainer import _pinned_runtime
from .dev_windows_telemetry_status import _CAPABILITY_DROP, _query_option
from .dev_windows_wfp import _P, _U32, _Union, _Value


class _CaptureError(Exception):
    def __init__(self, operation, native_error=None):
        super().__init__(operation)
        self.operation, self.native_error = operation, native_error


class CaptureRestoreError(_CaptureError):
    """A verified restoration or native handle close could not be completed."""


def _check(operation, status):
    if status:
        raise _CaptureError(operation, status)


class _Options:
    def __init__(self):
        self.api = ct.WinDLL("fwpuclnt", winmode=0x800)
        self.handle = _P()
        funcs = {
            "FwpmEngineOpen0": [ct.c_wchar_p, _U32, _P, _P, ct.POINTER(_P)],
            "FwpmEngineGetOption0": [_P, _U32, ct.POINTER(_P)],
            "FwpmEngineSetOption0": [_P, _U32, ct.POINTER(_Value)],
            "FwpmEngineClose0": [_P],
        }
        for name, args in funcs.items():
            fn = getattr(self.api, name)
            fn.argtypes, fn.restype = args, _U32
        self.api.FwpmFreeMemory0.argtypes, self.api.FwpmFreeMemory0.restype = [ct.POINTER(_P)], None
        # Local Windows authentication, no transaction, ordinary (non-dynamic) session.
        _check("ENGINE_OPEN", self.api.FwpmEngineOpen0(None, 10, None, None, ct.byref(self.handle)))

    def get(self, option):
        row = _query_option(self.api, self.handle, option)
        _check("ENGINE_GET_OPTION", row["native_status"])
        if row["value_type"] != 3 or row["value"] is None:
            raise _CaptureError("ENGINE_OPTION_TYPE")
        return row["value"]

    def set_keywords(self, mask):
        value = _Value(3, _Union(uint32=mask))
        _check("ENGINE_SET_KEYWORDS", self.api.FwpmEngineSetOption0(self.handle, 1, ct.byref(value)))

    def close(self):
        _check("ENGINE_CLOSE", self.api.FwpmEngineClose0(self.handle))


def _record():
    return {"status": "UNAVAILABLE", "code": None, "native_error": None, "cleanup_verified": False,
            "session_closed": False, "collection_before": None, "collection_after": None,
            "original_mask": None, "requested_mask": None, "active_mask": None, "restored_mask": None,
            "write_attempted": False, "change_applied": False}


def _hosted(marker="ASC_DISPOSABLE_HOSTED_CAPTURE"):
    return (sys.platform == "win32" and ct.sizeof(_P) == 8
            and platform.machine().lower() in ("amd64", "x86_64")
            and os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and os.environ.get("RUNNER_OS") == "Windows"
            and os.environ.get("GITHUB_REPOSITORY") == "drop0ne/atticus-scientific-computing"
            and os.environ.get(marker) == "1"
            and _pinned_runtime())


def _arm(options, row):
    row["collection_before"] = options.get(0)
    if row["collection_before"] != 1:
        raise _CaptureError("COLLECTION_DISABLED" if row["collection_before"] == 0 else "COLLECTION_UNKNOWN")
    original = row["original_mask"] = options.get(1)
    required = row["requested_mask"] = original | _CAPABILITY_DROP
    if required != original:
        row["write_attempted"] = True
        options.set_keywords(required)
        row["change_applied"] = True
    row["active_mask"] = options.get(1)
    if row["active_mask"] != required:
        raise _CaptureError("ACTIVE_MASK_MISMATCH")
    if options.get(0) != 1:
        raise _CaptureError("COLLECTION_CHANGED")
    row["status"] = "ACTIVE"


def _restore(options, row):
    original = row["original_mask"]
    if row["write_attempted"]:
        # Roll back even when an initial RPC returned an error after application.
        # If another writer changed other bits, preserve them and report a mismatch.
        try:
            current = options.get(1)
        except _CaptureError:
            # The explicitly exclusive VM still has a captured pre-change value.
            options.set_keywords(original)
        else:
            if current & _CAPABILITY_DROP:
                options.set_keywords(current & ~_CAPABILITY_DROP)
    if original is not None:
        row["restored_mask"] = options.get(1)
        if row["restored_mask"] != original:
            raise _CaptureError("RESTORED_MASK_MISMATCH")
    if row["collection_before"] is not None:
        row["collection_after"] = options.get(0)
        if row["collection_after"] != row["collection_before"]:
            raise _CaptureError("RESTORED_COLLECTION_MISMATCH")


@contextmanager
def capability_drop_capture(*, hosted_capture=False, evidence):
    """Yield whether the genuine worker may run under the recorded keyword mask.

    The only writable field is FWPM_ENGINE_NET_EVENT_MATCH_ANY_KEYWORDS. A
    successful readback is required before yielding True. The receipt records
    setup failures and an exact final mask readback. Failed restoration raises
    CaptureRestoreError, including when a prior worker operation also failed.
    """
    if type(evidence) is not dict or evidence:
        raise ValueError("An empty capture evidence object is required")
    evidence.update(_record())
    if hosted_capture is not True or not _hosted():
        evidence["code"] = "HOSTED_CAPTURE_NOT_SELECTED" if hosted_capture is not True else "HOSTED_RUNNER_REQUIRED"
        yield False
        return
    try:
        options = _Options()
    except (_CaptureError, OSError, AttributeError) as exc:
        evidence.update(code=getattr(exc, "operation", "NATIVE_API_UNAVAILABLE"),
                        native_error=getattr(exc, "native_error", getattr(exc, "winerror", None)))
        yield False
        return

    before_restore = None
    try:
        try:
            _arm(options, evidence)
        except _CaptureError as exc:
            evidence.update(code=exc.operation, native_error=exc.native_error)
        yield evidence["status"] == "ACTIVE"
    finally:
        try:
            _restore(options, evidence)
        except _CaptureError as exc:
            before_restore = exc
        finally:
            try:
                options.close()
                evidence["session_closed"] = True
            except _CaptureError as exc:
                before_restore = before_restore or exc
        if before_restore:
            evidence.update(status="RESTORE_FAILED", code=before_restore.operation,
                            native_error=before_restore.native_error)
            raise CaptureRestoreError(before_restore.operation, before_restore.native_error) from before_restore
        evidence["cleanup_verified"] = True
        if evidence["status"] == "ACTIVE":
            evidence["status"] = "RESTORED"
