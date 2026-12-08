"""One failure-auditing window for a dedicated GitHub-hosted disposable Windows VM.

AuditQuerySystemPolicy and AuditSetSystemPolicy take one subcategory GUID.
Raw UNCHANGED (0) is a no-op for the setter. When neither success nor failure
was enabled, use explicit NONE (4) for rollback and report the raw readback.
AuditComputeEffectivePolicyByToken measures the broker account's effective
flags independently. Worker evidence comes from its own actual flows.
https://learn.microsoft.com/windows/win32/api/ntsecapi/ns-ntsecapi-audit_policy_information
https://learn.microsoft.com/windows/win32/api/ntsecapi/nf-ntsecapi-auditsetsystempolicy
https://learn.microsoft.com/windows/win32/api/ntsecapi/nf-ntsecapi-auditcomputeeffectivepolicybytoken
"""
from contextlib import contextmanager
import ctypes as ct
import os
import threading
from uuid import UUID

from .dev_windows_drop_capture import _CaptureError, _hosted
from .dev_windows_telemetry_status import _AuditPolicy, _CONNECTION, _GUID
from .dev_windows_wfp import _P, _U8, _U32


class AuditRestoreError(_CaptureError):
    """The raw or effective rollback could not be established on the disposable VM."""


class _Luid(ct.Structure):
    _fields_ = [("low", _U32), ("high", ct.c_int32)]


class _Privilege(ct.Structure):
    _fields_ = [("luid", _Luid), ("attributes", _U32)]


class _TokenPrivileges(ct.Structure):
    _fields_ = [("count", _U32), ("item", _Privilege)]


class _PrivilegeSet(ct.Structure):
    _fields_ = [("count", _U32), ("control", _U32), ("item", _Privilege)]


class _Audit:
    def __init__(self):
        self.api = ct.WinDLL("advapi32", use_last_error=True, winmode=0x800)
        self.kernel = ct.WinDLL("kernel32", use_last_error=True, winmode=0x800)
        self.guid = _GUID.from_buffer_copy(_CONNECTION)
        self.api.AuditSetSystemPolicy.argtypes = [ct.POINTER(_AuditPolicy), _U32]
        self.api.AuditSetSystemPolicy.restype = _U8
        self.api.AuditQuerySystemPolicy.argtypes = [ct.POINTER(_GUID), _U32, ct.POINTER(_P)]
        self.api.AuditQuerySystemPolicy.restype = _U8
        self.api.AuditComputeEffectivePolicyByToken.argtypes = [_P, ct.POINTER(_GUID), _U32, ct.POINTER(_P)]
        self.api.AuditComputeEffectivePolicyByToken.restype = _U8
        self.api.AuditFree.argtypes, self.api.AuditFree.restype = [_P], None
        self.api.OpenProcessToken.argtypes, self.api.OpenProcessToken.restype = [_P, _U32, ct.POINTER(_P)], ct.c_int32
        self.kernel.GetCurrentProcess.argtypes, self.kernel.GetCurrentProcess.restype = [], _P
        self.kernel.CloseHandle.argtypes, self.kernel.CloseHandle.restype = [_P], ct.c_int32

        self.kernel.GetCurrentThread.argtypes, self.kernel.GetCurrentThread.restype = [], _P
        bool32 = ct.c_int32
        security_calls = {
            "OpenThreadToken": [_P, _U32, bool32, ct.POINTER(_P)],
            "ImpersonateSelf": [_U32], "RevertToSelf": [],
            "LookupPrivilegeValueW": [ct.c_wchar_p, ct.c_wchar_p, ct.POINTER(_Luid)],
            "AdjustTokenPrivileges": [_P, bool32, ct.POINTER(_TokenPrivileges), _U32, _P, _P],
            "PrivilegeCheck": [_P, ct.POINTER(_PrivilegeSet), ct.POINTER(bool32)],
        }
        for name, args in security_calls.items():
            fn = getattr(self.api, name)
            fn.argtypes, fn.restype = args, bool32

    def _query(self, api, *args):
        result = _P()
        if not api(*args, ct.byref(self.guid), 1, ct.byref(result)):
            raise _CaptureError("AUDIT_READ", ct.get_last_error())
        if not result:
            raise _CaptureError("AUDIT_EMPTY")
        try:
            row = ct.cast(result, ct.POINTER(_AuditPolicy)).contents
            if bytes(row.subcategory) != _CONNECTION:
                raise _CaptureError("AUDIT_SUBCATEGORY_MISMATCH")
            return row.flags
        finally:
            self.api.AuditFree(result)

    def system(self):
        return self._query(self.api.AuditQuerySystemPolicy)

    def effective(self):
        token = _P()
        if not self.api.OpenProcessToken(self.kernel.GetCurrentProcess(), 0x0008, ct.byref(token)):  # TOKEN_QUERY
            raise _CaptureError("AUDIT_BROKER_TOKEN", ct.get_last_error())
        try:
            return self._query(self.api.AuditComputeEffectivePolicyByToken, token)
        finally:
            if not self.kernel.CloseHandle(token):
                raise _CaptureError("AUDIT_TOKEN_CLOSE", ct.get_last_error())

    def _thread_has_no_token(self):
        token = _P()
        if not self.api.OpenThreadToken(self.kernel.GetCurrentThread(), 8, True, ct.byref(token)):
            code = ct.get_last_error()
            if code == 1008:  # ERROR_NO_TOKEN
                return True
            raise _CaptureError("AUDIT_THREAD_PROBE", code)
        if not self.kernel.CloseHandle(token):
            raise _CaptureError("AUDIT_THREAD_PROBE_CLOSE", ct.get_last_error())
        return False

    def _enable_and_set(self, flags, row):
        # Copy only this thread's own process identity. AdjustTokenPrivileges
        # cannot grant an unassigned privilege. Never modify the primary token.
        # https://learn.microsoft.com/windows/win32/api/securitybaseapi/nf-securitybaseapi-adjusttokenprivileges
        row["original_thread_token_absent"] = self._thread_has_no_token()
        if not row["original_thread_token_absent"]:
            raise _CaptureError("AUDIT_EXISTING_THREAD_TOKEN")
        if not self.api.ImpersonateSelf(2):  # SecurityImpersonation
            raise _CaptureError("AUDIT_IMPERSONATE_SELF", ct.get_last_error())
        try:
            token = _P()
            if not self.api.OpenThreadToken(self.kernel.GetCurrentThread(), 0x28, True, ct.byref(token)):
                raise _CaptureError("AUDIT_OPEN_THREAD_TOKEN", ct.get_last_error())
            try:
                luid = _Luid()
                if not self.api.LookupPrivilegeValueW(None, "SeSecurityPrivilege", ct.byref(luid)):
                    raise _CaptureError("AUDIT_SECURITY_LUID", ct.get_last_error())
                enable = _TokenPrivileges(1, _Privilege(luid, 2))  # SE_PRIVILEGE_ENABLED
                ct.set_last_error(0)
                ok = self.api.AdjustTokenPrivileges(token, False, ct.byref(enable), 0, None, None)
                # ERROR_NOT_ALL_ASSIGNED is returned even when the BOOL is TRUE.
                code = ct.get_last_error()
                if not ok or code:
                    raise _CaptureError("AUDIT_ENABLE_ASSIGNED_PRIVILEGE", code)
                check = _PrivilegeSet(1, 1, _Privilege(luid, 2))
                enabled = ct.c_int32()
                if not self.api.PrivilegeCheck(token, ct.byref(check), ct.byref(enabled)):
                    raise _CaptureError("AUDIT_PRIVILEGE_CHECK", ct.get_last_error())
                if not enabled.value:
                    raise _CaptureError("AUDIT_PRIVILEGE_NOT_ENABLED")
                row["enabled_verified"] = True
                # Exactly one subcategory setter is called under impersonation.
                policy = _AuditPolicy(self.guid, flags)
                row["setter_called"] = True
                if not self.api.AuditSetSystemPolicy(ct.byref(policy), 1):
                    raise _CaptureError("AUDIT_SET", ct.get_last_error())
            finally:
                if not self.kernel.CloseHandle(token):
                    raise _CaptureError("AUDIT_THREAD_HANDLE_CLOSE", ct.get_last_error())
        finally:
            if not self.api.RevertToSelf():
                raise _CaptureError("AUDIT_REVERT_THREAD", ct.get_last_error())
            row["thread_token_restored"] = self._thread_has_no_token()
            if not row["thread_token_restored"]:
                raise _CaptureError("AUDIT_THREAD_STILL_IMPERSONATING")

    def set(self, flags):
        if flags not in (1, 2, 3, 4):
            raise _CaptureError("AUDIT_INVALID_SET_FLAGS")
        row = {"requested_flags": flags, "original_thread_token_absent": False, "enabled_verified": False,
               "setter_called": False, "thread_token_restored": False, "thread_finished": False}
        self.privilege_windows.append(row)
        errors = []

        def perform_set():
            try:
                self._enable_and_set(flags, row)
            except BaseException as exc:
                # The calling broker must see every failure from the one-shot thread.
                errors.append(exc)

        helper = threading.Thread(target=perform_set, name="asc-single-audit-set")
        helper.start()
        helper.join()
        row["thread_finished"] = True
        if errors:
            raise errors[0]


def _known(flags):
    return type(flags) is int and flags in (0, 1, 2, 3, 4)


def _arm(api, row):
    baseline = row["baseline_flags"] = api.system()
    effective = row["baseline_effective_flags"] = api.effective()
    if not _known(baseline) or not _known(effective):
        raise _CaptureError("AUDIT_FLAGS_UNKNOWN")
    required = row["requested_flags"] = (baseline & 1) | 2
    if required != baseline:
        row["rollback_flags"] = baseline or 4
        row["write_attempted"] = True
        api.set(required)
        row["change_applied"] = True
    raw, effective_after = api.system(), api.effective()
    row.update(active_flags=raw, active_effective_flags=effective_after)
    if raw != required or not _known(effective_after) or (effective_after & 3) != ((effective & 1) | 2):
        raise _CaptureError("AUDIT_ACTIVE_MISMATCH")
    row["status"] = "ACTIVE"


def _rollback(api, row):
    baseline, effective = row["baseline_flags"], row["baseline_effective_flags"]
    if row["write_attempted"]:
        rollback = row["rollback_flags"]
        try:
            current = api.system()
        except _CaptureError:
            current = None
        row["pre_rollback_flags"] = current
        if current is None or not _known(current) or current != baseline:
            # Retain a concurrent change to the unrelated success bit; the final
            # comparison reports interference instead of silently overwriting it.
            if _known(current) and (current & 1) != (baseline & 1):
                rollback = (current & 1) or 4
            row["rollback_flags"] = rollback
            api.set(rollback)
    if baseline is None:
        return
    raw = row["restored_flags"] = api.system()
    row["raw_restored"] = raw == baseline
    if effective is None:
        if row["write_attempted"] or raw != baseline:
            raise _CaptureError("AUDIT_RESTORE_UNKNOWN")
        return
    after = row["restored_effective_flags"] = api.effective()
    row["effective_restored"] = (_known(effective) and _known(after) and (after & 3) == (effective & 3))
    # 0 and 4 have distinct raw encodings. On this disposable VM we can reapply
    # no success/failure auditing and independently read the broker's effective flags.
    equivalent = raw == baseline or {raw, baseline} == {0, 4}
    if not equivalent or not row["effective_restored"]:
        raise _CaptureError("AUDIT_RESTORE_MISMATCH")


@contextmanager
def failure_audit_capture(*, hosted_audit=False, evidence):
    """Yield a verified failure-reporting window only in the dedicated hosted job."""
    if type(evidence) is not dict or evidence:
        raise ValueError("An empty failure-audit record is required")
    evidence.update(status="UNAVAILABLE", code=None, native_error=None, cleanup_verified=False,
                    subcategory=str(UUID(bytes_le=_CONNECTION)), baseline_flags=None, requested_flags=None,
                    active_flags=None, rollback_flags=None, pre_rollback_flags=None, restored_flags=None, raw_restored=None,
                    baseline_effective_flags=None, active_effective_flags=None, restored_effective_flags=None,
                    effective_restored=None, write_attempted=False, change_applied=False, privilege_windows=[])
    if hosted_audit is not True or not _hosted("ASC_DISPOSABLE_HOSTED_AUDIT") or os.environ.get("GITHUB_JOB") != "windows-failure-audit":
        evidence["code"] = "HOSTED_AUDIT_NOT_SELECTED" if hosted_audit is not True else "DEDICATED_HOSTED_JOB_REQUIRED"
        yield False
        return
    try:
        api = _Audit()
        api.privilege_windows = evidence["privilege_windows"]
    except (OSError, AttributeError) as error:
        evidence.update(code="AUDIT_API_UNAVAILABLE", native_error=getattr(error, "winerror", None))
        yield False
        return
    try:
        try:
            _arm(api, evidence)
        except _CaptureError as exc:
            evidence.update(code=exc.operation, native_error=exc.native_error)
        yield evidence["status"] == "ACTIVE"
    finally:
        try:
            _rollback(api, evidence)
        except _CaptureError as exc:
            evidence.update(status="RESTORE_FAILED", code=exc.operation, native_error=exc.native_error)
            raise AuditRestoreError(exc.operation, exc.native_error) from exc
        evidence["cleanup_verified"] = True
        if evidence["status"] == "ACTIVE":
            evidence["status"] = "RESTORED"
