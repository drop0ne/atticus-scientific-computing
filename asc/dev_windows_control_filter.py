"""Ephemeral WFP block controls for a disposable local Windows calibration.

The Windows SDK defines FWPM_FILTER0, FWPM_SESSION0 and FWPM_ACTION0:
https://learn.microsoft.com/windows/win32/api/fwpmtypes/ns-fwpmtypes-fwpm_filter0
https://learn.microsoft.com/windows/win32/api/fwpmtypes/ns-fwpmtypes-fwpm_session0
https://learn.microsoft.com/windows/win32/fwp/object-management
"""
from contextlib import contextmanager
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import socket
import stat
import sys
import tempfile
from uuid import UUID

from . import dev_windows_staging as staging
from .dev_windows_wfp import _Blob, _Condition, _KEYS, _LOOPBACK, _P, _U8, _U32, _U64, _Union, _Value


_GUID = _U8 * 16
_LAYER = UUID("c38d57d1-05a7-4c33-904f-7fbceee60e82").bytes_le  # ALE_AUTH_CONNECT_V4
_SUBLAYER = UUID("eebecc03-ced4-4380-819a-2734397b2b74").bytes_le  # UNIVERSAL
_BLOCK = 0x1001  # FWP_ACTION_BLOCK
_NOT_FOUND = 0x80320003  # FWP_E_FILTER_NOT_FOUND


class _Display(ct.Structure):
    _fields_ = [("name", ct.c_wchar_p), ("description", ct.c_wchar_p)]


class _Session(ct.Structure):
    _fields_ = [("key", _GUID), ("display", _Display), ("flags", _U32), ("timeout_ms", _U32),
                ("pid", _U32), ("sid", _P), ("username", _P), ("kernel_mode", _U32)]


class _Action(ct.Structure):
    _fields_ = [("type", _U32), ("key", _GUID)]


class _Context(ct.Union):
    _fields_ = [("raw", _U64), ("guid", _GUID)]


class _Filter(ct.Structure):
    _fields_ = [("key", _GUID), ("display", _Display), ("flags", _U32), ("provider", _P),
                ("provider_data", _Blob), ("layer", _GUID), ("sublayer", _GUID), ("weight", _Value),
                ("count", _U32), ("conditions", ct.POINTER(_Condition)), ("action", _Action),
                ("context", _Context), ("reserved", _P), ("id", _U64), ("effective_weight", _Value)]


class ControlFilterError(Exception):
    """Named prerequisite or cleanup failure with an optional numeric Win32 status."""
    def __init__(self, operation, native_error=None):
        super().__init__(operation)
        self.operation, self.native_error = operation, native_error


def _check(operation, status):
    if status:
        raise ControlFilterError(operation, status)


def _stage_exe(stage, *, arithmetic_worker=False):
    if type(stage) is not staging.StagedPython:
        raise ControlFilterError("STAGE_RECORD_TYPE")
    exe, directory = stage.executable, stage.executable.parent
    if not exe.is_absolute() or not re.fullmatch(r"asc-cpython-[a-z0-9_]{8}", directory.name):
        raise ControlFilterError("STAGE_TEMP_NAME")
    if exe.name != "python.exe" or stage.child != directory / "asc" / "dev_windows_python_child.py":
        raise ControlFilterError("STAGE_APP_LAYOUT")
    if stage.identity.get("pre_launch_readback") is not True or stage.identity.get("post_run_readback") is not False:
        raise ControlFilterError("STAGE_READBACK_LIFETIME")
    if stage.identity.get("package_sid_matched") is not True:
        raise ControlFilterError("STAGE_PROFILE_IDENTITY")
    if not arithmetic_worker and "asc/dev_windows_block_child.py" not in stage.identity.get("files_sha256", {}):
        raise ControlFilterError("STAGE_CALIBRATION_MANIFEST")
    base = Path(tempfile.gettempdir()).resolve(strict=True)
    if not directory.parent.samefile(base):
        raise ControlFilterError("STAGE_TEMP_PARENT")
    for path in (directory, exe):
        meta = path.lstat()
        if path.is_symlink() or getattr(meta, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ControlFilterError("STAGE_REPARSE_POINT")
    # Windows TEMP can be spelled with an 8.3 alias. Resolve the trusted parent
    # separately, keeping the exact two new path components and matching file ID.
    canonical = exe.resolve(strict=True)
    if canonical != base / directory.name / "python.exe" or not canonical.samefile(exe):
        raise ControlFilterError("STAGE_CANONICAL_LOCATION")
    if canonical.samefile(sys.executable):
        raise ControlFilterError("STAGE_SHARED_INTERPRETER")
    with canonical.open("rb") as stream:
        meta = os.fstat(stream.fileno())
        if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1:
            raise ControlFilterError("STAGE_FILE_LINK_COUNT")
        data = stream.read(staging._MAX_FILE_BYTES + 1)
    if (len(data) > staging._MAX_FILE_BYTES
            or hashlib.sha256(data).hexdigest() != stage.identity["files_sha256"].get("python.exe")):
        raise ControlFilterError("STAGE_EXECUTABLE_DIGEST")
    return canonical


def _ports(tcp, udp):
    ports = []
    for sock, kind in ((tcp, socket.SOCK_STREAM), (udp, socket.SOCK_DGRAM)):
        if not isinstance(sock, socket.socket) or sock.family != socket.AF_INET or sock.type != kind:
            raise ControlFilterError("CALIBRATION_SOCKET")
        host, port = sock.getsockname()
        if host != "127.0.0.1" or not 0 < port <= 65535:
            raise ControlFilterError("CALIBRATION_ENDPOINT")
        if kind == socket.SOCK_STREAM and not sock.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN):
            raise ControlFilterError("CALIBRATION_LISTENER")
        ports.append(port)
    return tuple(ports)


def _make_filter(app, protocol, port):
    entries = [("app", 12, _Union(pointer=app)), ("protocol", 1, _Union(uint8=protocol)),
               ("remote_address", 3, _Union(uint32=_LOOPBACK)), ("remote_port", 2, _Union(uint16=port))]
    conditions = (_Condition * len(entries))()
    for condition, (key, tag, value) in zip(conditions, entries):
        condition.key[:] = UUID(_KEYS[key]).bytes_le
        condition.value = _Value(tag, value)  # zero-initialized matchType is FWP_MATCH_EQUAL
    rule = _Filter()
    rule.display.name = "ASC disposable IPv4 loopback calibration"
    rule.layer[:], rule.sublayer[:] = _LAYER, _SUBLAYER
    rule.count, rule.conditions, rule.action.type = len(conditions), conditions, _BLOCK
    return rule


def _app_bytes(pointer):
    if not pointer:
        raise ControlFilterError("CALIBRATION_APP_ID")
    blob = ct.cast(pointer, ct.POINTER(_Blob)).contents
    if not blob.data or not 0 < blob.size <= 65536:
        raise ControlFilterError("CALIBRATION_APP_ID")
    return ct.string_at(blob.data, blob.size)


def _matches(rule, filter_id, app_id, protocol, port):
    if (rule.id != filter_id or rule.flags & 3 or bytes(rule.layer) != _LAYER
            or bytes(rule.sublayer) != _SUBLAYER or rule.action.type != _BLOCK
            or rule.count != 4 or not rule.conditions):
        return False
    expected = {UUID(_KEYS[k]).bytes_le: (tag, v) for k, tag, v in (
        ("app", 12, app_id), ("protocol", 1, protocol), ("remote_address", 3, _LOOPBACK),
        ("remote_port", 2, port))}
    for index in range(rule.count):
        condition = rule.conditions[index]
        key, field = bytes(condition.key), condition.value
        if key not in expected or condition.match != 0:
            return False
        tag, value = expected.pop(key)
        if tag != field.type:
            return False
        if tag == 12:
            actual = _app_bytes(field.value.pointer)
        else:
            actual = getattr(field.value, {1: "uint8", 2: "uint16", 3: "uint32"}[tag])
        if actual != value:
            return False
    return not expected


class _Native:
    def __init__(self):
        self.api = ct.WinDLL("fwpuclnt", winmode=0x800)
        signatures = {
            "FwpmEngineOpen0": [ct.c_wchar_p, _U32, _P, ct.POINTER(_Session), ct.POINTER(_P)],
            "FwpmEngineClose0": [_P],
            "FwpmGetAppIdFromFileName0": [ct.c_wchar_p, ct.POINTER(_P)],
            "FwpmFilterAdd0": [_P, ct.POINTER(_Filter), _P, ct.POINTER(_U64)],
            "FwpmFilterGetById0": [_P, _U64, ct.POINTER(_P)],
            "FwpmFilterDeleteById0": [_P, _U64],
        }
        for name, args in signatures.items():
            fn = getattr(self.api, name)
            fn.argtypes, fn.restype = args, _U32
        self.api.FwpmFreeMemory0.argtypes, self.api.FwpmFreeMemory0.restype = [ct.POINTER(_P)], None

    def open(self, dynamic):
        handle = _P()
        session = _Session()
        session.flags = 1 if dynamic else 0  # FWPM_SESSION_FLAG_DYNAMIC
        session.timeout_ms = 1000
        _check("ENGINE_OPEN", self.api.FwpmEngineOpen0(None, 10, None, ct.byref(session), ct.byref(handle)))
        return handle

    def close(self, handle):
        _check("ENGINE_CLOSE", self.api.FwpmEngineClose0(handle))

    @contextmanager
    def app(self, executable):
        blob = _P()
        _check("GET_APP_ID", self.api.FwpmGetAppIdFromFileName0(str(executable), ct.byref(blob)))
        try:
            yield blob, _app_bytes(blob)
        finally:
            self.api.FwpmFreeMemory0(ct.byref(blob))

    def add(self, handle, rule):
        filter_id = _U64()
        _check("FILTER_ADD", self.api.FwpmFilterAdd0(handle, ct.byref(rule), None, ct.byref(filter_id)))
        return filter_id.value

    @contextmanager
    def read(self, handle, filter_id):
        result = _P()
        code = self.api.FwpmFilterGetById0(handle, filter_id, ct.byref(result))
        if code == _NOT_FOUND:
            yield None
            return
        _check("FILTER_GET", code)
        try:
            if not result:
                raise ControlFilterError("FILTER_GET_NULL")
            yield ct.cast(result, ct.POINTER(_Filter)).contents
        finally:
            self.api.FwpmFreeMemory0(ct.byref(result))

    def delete(self, handle, filter_id):
        _check("FILTER_DELETE", self.api.FwpmFilterDeleteById0(handle, filter_id))


@contextmanager
def _installed(api, exe, ports, evidence):
    rows = evidence["filters"]
    observer = api.open(False)
    try:
        writer = api.open(True)
        owned_ids = {}
        try:
            with api.app(exe) as (app, app_id):
                for label, protocol, port in zip(("tcp", "udp"), (6, 17), ports):
                    filter_id = api.add(writer, _make_filter(app, protocol, port))
                    owned_ids[label] = filter_id
                    row = rows[label]
                    row["filter_id"] = filter_id
                    with api.read(observer, filter_id) as kernel:
                        if (not filter_id or kernel is None
                                or not _matches(kernel, filter_id, app_id, protocol, port)):
                            raise ControlFilterError("FILTER_READBACK")
                    row["readback_verified"] = True
            evidence["status"] = "ACTIVE"
            yield
        finally:
            # Use recorded owned IDs even when the body or a partial installation fails.
            # The dynamic session also removes its objects on close or client termination.
            errors = []
            for label, filter_id in owned_ids.items():
                try:
                    api.delete(writer, filter_id)
                except ControlFilterError as exc:
                    errors.append(exc)
            try:
                api.close(writer)
                evidence["session_closed"] = True
            except ControlFilterError as exc:
                errors.append(exc)
            for label, filter_id in owned_ids.items():
                try:
                    with api.read(observer, filter_id) as kernel:
                        if kernel is not None:
                            raise ControlFilterError("FILTER_STILL_PRESENT")
                    rows[label]["removal_verified"] = True
                except ControlFilterError as exc:
                    errors.append(exc)
            evidence["cleanup_verified"] = not errors and evidence["session_closed"]
            evidence["status"] = "REMOVED" if evidence["cleanup_verified"] else "CLEANUP_FAILED"
            if errors:
                raise errors[0]
    finally:
        api.close(observer)


@contextmanager
def controlled_loopback(stage, tcp_listener, udp_receiver, evidence):
    """Temporarily block a disposable staged executable at two live local endpoints.

    Inputs come from the fixed calibration broker. Each protocol's record exposes
    its BFE filter ID, native installation readback and post-close absence. A failed
    prerequisite or cleanup raises ControlFilterError. The broker records workload
    outcomes separately from the rule lifecycle.
    """
    with _control(stage, tcp_listener, udp_receiver, evidence, arithmetic_worker=False):
        yield


def hosted_worker_filter_allowed():
    """Admit only the opted-in, dedicated failure-audit job on a disposable VM."""
    from .dev_windows_drop_capture import _hosted
    return (_hosted("ASC_DISPOSABLE_HOSTED_WORKER_FILTER")
            and os.environ.get("ASC_DISPOSABLE_HOSTED_AUDIT") == "1"
            and os.environ.get("GITHUB_JOB") == "windows-failure-audit")


def _worker_target(stage, ports):
    """Bind the genuine network-enabled arithmetic stage and the two live listeners."""
    identity = stage.identity
    hashes = identity["files_sha256"]
    # The calibration child has a separate manifest. Only the existing network
    # worker's complete source allowlist is admitted here, including its ._pth.
    sources = {name: base / name for base, name in staging._sources(True, True)}
    if set(hashes) != set(sources) | {"python314._pth"}:
        raise ControlFilterError("STAGE_NETWORK_MANIFEST")
    encoded = json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode("ascii")
    if hashlib.sha256(encoded).hexdigest() != identity["manifest_sha256"]:
        raise ControlFilterError("STAGE_NETWORK_MANIFEST_DIGEST")
    staging._verify(stage.executable.parent, hashes)
    for name in ("asc/dev_windows_python_child.py", "asc/dev_arithmetic.py"):
        if hashlib.sha256(staging._bounded_bytes(sources[name])).hexdigest() != hashes[name]:
            raise ControlFilterError("STAGE_ARITHMETIC_SOURCE_DIGEST")
    return {"mode": "STAGED_NETWORK_ARITHMETIC", "program_sha256": hashes["python.exe"],
            "stage_manifest_sha256": identity["manifest_sha256"],
            "child_sha256": hashes["asc/dev_windows_python_child.py"],
            "backend_sha256": hashes["asc/dev_arithmetic.py"],
            "tcp_dest_port": ports[0], "udp_dest_port": ports[1]}


@contextmanager
def controlled_worker_loopback(stage, tcp_listener, udp_receiver, evidence):
    """Install the two exact rules only inside a verified worker audit window."""
    if not hosted_worker_filter_allowed():
        raise ControlFilterError("FILTER_HOST_UNAVAILABLE")
    from .dev_windows_telemetry_status import _read_audit
    audit = {}
    _read_audit(audit)
    if (audit.get("native_status") != 0 or audit.get("subcategory_matched") is not True
            or audit.get("failure_auditing_enabled") is not True):
        raise ControlFilterError("FILTER_AUDIT_UNAVAILABLE", audit.get("native_status"))
    with _control(stage, tcp_listener, udp_receiver, evidence, arithmetic_worker=True):
        yield


@contextmanager
def _control(stage, tcp_listener, udp_receiver, evidence, *, arithmetic_worker):
    if type(evidence) is not dict or evidence:
        raise ControlFilterError("CALIBRATION_EVIDENCE")
    evidence.update(status="UNAVAILABLE", session_closed=False, cleanup_verified=False,
                    filters={k: {"filter_id": None, "readback_verified": False, "removal_verified": False}
                             for k in ("tcp", "udp")})
    if (sys.platform != "win32" or ct.sizeof(_P) != 8 or platform.machine().lower() not in ("amd64", "x86_64")
            or not staging.container._pinned_runtime()):
        raise ControlFilterError("UNSUPPORTED_PLATFORM")
    try:
        exe, ports = _stage_exe(stage, arithmetic_worker=arithmetic_worker), _ports(tcp_listener, udp_receiver)
        if arithmetic_worker:
            evidence["target"] = _worker_target(stage, ports)
        api = _Native()
    except (OSError, KeyError, AttributeError) as exc:
        raise ControlFilterError("CALIBRATION_PREREQUISITE", getattr(exc, "winerror", None)) from exc
    with _installed(api, exe, ports, evidence):
        yield
