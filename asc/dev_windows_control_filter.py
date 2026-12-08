"""Ephemeral WFP block controls for a disposable local Windows calibration.

The Windows SDK defines FWPM_FILTER0, FWPM_SESSION0 and FWPM_ACTION0:
https://learn.microsoft.com/windows/win32/api/fwpmtypes/ns-fwpmtypes-fwpm_filter0
https://learn.microsoft.com/windows/win32/api/fwpmtypes/ns-fwpmtypes-fwpm_session0
https://learn.microsoft.com/windows/win32/fwp/object-management
https://learn.microsoft.com/windows/win32/fwp/application-layer-enforcement--ale-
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
_DEFAULT_LAYERS = {"ipv4": _LAYER, "ipv6": UUID("4a72393b-319f-44bc-84c3-ba54dcb3b6b4").bytes_le}
_SUBLAYER = UUID("eebecc03-ced4-4380-819a-2734397b2b74").bytes_le  # UNIVERSAL
_BLOCK = 0x1001  # FWP_ACTION_BLOCK
_INDEXED = 0x40  # FWPM_FILTER_FLAG_INDEXED, a lookup optimization (fwpmtypes.h)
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


def _stage_exe(stage, *, arithmetic_worker=False, default_profile=False):
    if type(stage) is not staging.StagedPython:
        raise ControlFilterError("STAGE_RECORD_TYPE")
    exe, directory = stage.executable, stage.executable.parent
    if not exe.is_absolute() or not re.fullmatch(r"asc-cpython-[a-z0-9_]{8}", directory.name):
        raise ControlFilterError("STAGE_TEMP_NAME")
    entry = "dev_windows_default_child.py" if default_profile else "dev_windows_python_child.py"
    if exe.name != "python.exe" or stage.child != directory / "asc" / entry:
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
    return _block_filter(_LAYER, entries, "ASC disposable IPv4 loopback calibration")


def _default_filter(app, family):
    return _block_filter(_DEFAULT_LAYERS[family], [("app", 12, _Union(pointer=app))],
                         "ASC staged worker outbound block")


def _block_filter(layer, entries, name):
    conditions = (_Condition * len(entries))()
    for condition, (key, tag, value) in zip(conditions, entries):
        condition.key[:] = UUID(_KEYS[key]).bytes_le
        condition.value = _Value(tag, value)  # zero-initialized matchType is FWP_MATCH_EQUAL
    rule = _Filter()
    rule.display.name = name
    rule.layer[:], rule.sublayer[:] = layer, _SUBLAYER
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


def _expected_default(filter_id, app_sha256, family):
    return {"filter_id": filter_id, "flags": 0, "layer": str(UUID(bytes_le=_DEFAULT_LAYERS[family])),
            "sublayer": str(UUID(bytes_le=_SUBLAYER)), "action": _BLOCK, "count": 1, "conditions_present": True,
            "key": _KEYS["app"], "match": 0, "type": 12, "app_id_sha256": app_sha256}


def _default_readback(rule, filter_id, app_id, family):
    """Compare only the returned owned rule. Never expose native pointers or path bytes."""
    expected = _expected_default(filter_id, hashlib.sha256(app_id).hexdigest(), family)
    observed = {}
    app_bytes_match = False
    if rule is not None:
        observed = {"filter_id": rule.id, "flags": rule.flags, "layer": str(UUID(bytes_le=bytes(rule.layer))),
                    "sublayer": str(UUID(bytes_le=bytes(rule.sublayer))), "action": rule.action.type,
                    "count": rule.count, "conditions_present": bool(rule.conditions)}
        if rule.count == 1 and rule.conditions:
            condition = rule.conditions[0]
            observed.update(key=str(UUID(bytes_le=bytes(condition.key))), match=condition.match, type=condition.value.type)
            if observed["key"] == expected["key"] and observed["type"] == expected["type"]:
                try:
                    data = _app_bytes(condition.value.value.pointer)
                except ControlFilterError:
                    observed["app_id_sha256"] = None
                else:
                    app_bytes_match = data == app_id
                    observed["app_id_sha256"] = hashlib.sha256(data).hexdigest()
    mismatches = []
    for field, wanted in expected.items():
        value = observed.get(field)
        if field == "flags" and value is not None:
            # SDK indexing speeds lookup. Every other unsolicited bit, including
            # persistence, disabled, boot-time and override flags, fails closed.
            value &= ~_INDEXED
        if value != wanted or (field == "app_id_sha256" and not app_bytes_match):
            mismatches.append(field)
    return {"expected": expected, "observed": observed, "allowed_flag_mask": _INDEXED, "mismatches": mismatches}


def _matches_default(rule, filter_id, app_id, family):
    return bool(filter_id) and not _default_readback(rule, filter_id, app_id, family)["mismatches"]


def _require_default_readback(kernel, filter_id, app_id, family, evidence, phase):
    result = _default_readback(kernel, filter_id, app_id, family)
    if result["mismatches"]:
        evidence["readback_failure"] = {"phase": phase, "family": family, **result}
        code = "DEFAULT_FILTER_NOT_LIVE" if phase == "live" else "DEFAULT_FILTER_READBACK"
        raise ControlFilterError(code + "_" + result["mismatches"][0].upper())
    if phase == "install":
        evidence.setdefault("native_readbacks", {})[family] = result["observed"]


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
def _installed(api, exe, ports, evidence, *, default_network=False):
    rows = evidence["filters"]
    observer = api.open(False)
    try:
        writer = api.open(True)
        owned_ids = {}
        try:
            with api.app(exe) as (app, app_id):
                labels = tuple(_DEFAULT_LAYERS) if default_network else ("tcp", "udp")
                for index, label in enumerate(labels):
                    if default_network:
                        rule = _default_filter(app, label)
                    else:
                        protocol, port = (6, 17)[index], ports[index]
                        rule = _make_filter(app, protocol, port)
                    filter_id = api.add(writer, rule)
                    owned_ids[label] = filter_id
                    row = rows[label]
                    row["filter_id"] = filter_id
                    if not filter_id or len(set(owned_ids.values())) != len(owned_ids):
                        raise ControlFilterError("FILTER_ID_READBACK")
                    with api.read(observer, filter_id) as kernel:
                        if default_network:
                            _require_default_readback(kernel, filter_id, app_id, label, evidence, "install")
                            row["app_id_sha256"] = hashlib.sha256(app_id).hexdigest()
                        elif kernel is None or not _matches(kernel, filter_id, app_id, protocol, port):
                            raise ControlFilterError("FILTER_READBACK")
                    row["readback_verified"] = True
                if default_network:
                    # Confirm IPv4 is still live after the IPv6 installation.
                    with api.read(observer, owned_ids["ipv4"]) as kernel:
                        _require_default_readback(kernel, owned_ids["ipv4"], app_id, "ipv4", evidence, "paired")
            evidence["status"] = "ACTIVE"
            yield
        finally:
            # Use recorded owned IDs even when the body or a partial installation fails.
            # The dynamic session also removes its objects on close or client termination.
            errors = []
            for filter_id in dict.fromkeys(owned_ids.values()):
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


def _manifest_digest(hashes):
    encoded = json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()


def _worker_target(stage, ports=None, *, default_profile=False):
    """Bind the allowlisted stage and its checked-in implementation to the rule target."""
    identity = stage.identity
    hashes = identity["files_sha256"]
    # The calibration child has a separate manifest. Only the existing network
    # worker's complete source allowlist is admitted here, including its ._pth.
    allowlist = staging._sources(True, True, default_profile=True) if default_profile else staging._sources(True, True)
    sources = {name: base / name for base, name in allowlist}
    extras = {"python314._pth"}
    if default_profile:
        from .dev_windows_default_fs import stage_contents
        fixtures = {**stage_contents(), "python314._pth": b"Lib\r\n.\r\n"}
        extras.update(fixtures)
        if any(hashes.get(name) != hashlib.sha256(data).hexdigest() for name, data in fixtures.items()):
            raise ControlFilterError("STAGE_DEFAULT_FIXTURE_DIGEST")
    if set(hashes) != set(sources) | extras:
        raise ControlFilterError("STAGE_NETWORK_MANIFEST")
    if _manifest_digest(hashes) != identity["manifest_sha256"]:
        raise ControlFilterError("STAGE_NETWORK_MANIFEST_DIGEST")
    staging._verify(stage.executable.parent, hashes)
    entry = "asc/dev_windows_default_child.py" if default_profile else "asc/dev_windows_python_child.py"
    core = (entry, "asc/dev_arithmetic.py")
    if any(name not in sources for name in core):
        raise ControlFilterError("STAGE_NETWORK_MANIFEST")
    names = sources if default_profile else core
    for name in names:
        if hashlib.sha256(staging._bounded_bytes(sources[name])).hexdigest() != hashes[name]:
            raise ControlFilterError("STAGE_ARITHMETIC_SOURCE_DIGEST")
    target = {"mode": "STAGED_NETWORK_ARITHMETIC", "program_sha256": hashes["python.exe"],
              "stage_manifest_sha256": identity["manifest_sha256"], "child_sha256": hashes[core[0]],
              "backend_sha256": hashes[core[1]]}
    if default_profile:
        target["default_sources_sha256"] = {name: hashes[name] for name in names if name.startswith("asc/dev_windows_default")}
    else:
        target.update(tcp_dest_port=ports[0], udp_dest_port=ports[1])
    return target


@contextmanager
def controlled_worker_loopback(stage, tcp_listener, udp_receiver, evidence):
    """Install the two exact rules only inside a verified worker audit window."""
    if not hosted_worker_filter_allowed():
        raise ControlFilterError("FILTER_HOST_UNAVAILABLE")
    _require_failure_audit()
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


def hosted_default_network_allowed():
    """Select the dedicated hosted job or an operator-designated disposable Windows lab."""
    from .dev_windows_drop_capture import _hosted
    if os.environ.get("GITHUB_ACTIONS") == "true":
        return (_hosted("ASC_DISPOSABLE_HOSTED_DEFAULT_NETWORK")
                and os.environ.get("ASC_DISPOSABLE_HOSTED_AUDIT") == "1"
                and os.environ.get("GITHUB_JOB") == "windows-failure-audit")
    return (os.environ.get("ASC_DISPOSABLE_OFFLINE_DEFAULT_NETWORK") == "1"
            and sys.platform == "win32" and ct.sizeof(_P) == 8
            and platform.machine().lower() in ("amd64", "x86_64") and staging.container._pinned_runtime())


def _require_failure_audit():
    from .dev_windows_telemetry_status import _read_audit
    audit = {}
    _read_audit(audit)
    if (audit.get("native_status") != 0 or audit.get("subcategory_matched") is not True
            or audit.get("failure_auditing_enabled") is not True):
        raise ControlFilterError("FILTER_AUDIT_UNAVAILABLE", audit.get("native_status"))


@contextmanager
def controlled_default_network(staged, evidence):
    """Own both application-only ALE connect blocks until the caller finishes reaping.

    Exactly two dynamic filters apply to this disposable executable. The process
    entering this context owns the writer session. A guardian can keep the
    context live while supervising a broker. No process may be resumed until
    both readbacks succeed. The caller must maintain protection through exit.
    """
    if not hosted_default_network_allowed():
        raise ControlFilterError("DEFAULT_FILTER_HOST_UNAVAILABLE")
    if type(evidence) is not dict or evidence:
        raise ControlFilterError("CALIBRATION_EVIDENCE")
    evidence.update(status="UNAVAILABLE", session_closed=False, cleanup_verified=False, filters={
        family: {"layer": "ALE_AUTH_CONNECT_" + ("V4" if family == "ipv4" else "V6"), "action": "BLOCK",
                 "conditions": ["ALE_APP_ID"], "filter_id": None, "app_id_sha256": None,
                 "readback_verified": False, "removal_verified": False}
        for family in _DEFAULT_LAYERS})
    _require_failure_audit()
    try:
        exe = _stage_exe(staged, arithmetic_worker=True, default_profile=True)
        evidence["target"] = _worker_target(staged, default_profile=True)
        api = _Native()
    except (OSError, KeyError, AttributeError) as exc:
        raise ControlFilterError("DEFAULT_FILTER_PREREQUISITE", getattr(exc, "winerror", None)) from exc
    with _installed(api, exe, None, evidence, default_network=True):
        yield


def _default_target_bound(staged, target):
    # The entire stage and pinned source were independently read at install,
    # and stage_python re-reads staged bytes on exit. During the timed launch,
    # verify the original digest bindings without re-opening the runtime tree.
    hashes = staged.identity["files_sha256"]
    return (target.get("mode") == "STAGED_NETWORK_ARITHMETIC"
            and target.get("stage_manifest_sha256") == staged.identity["manifest_sha256"] == _manifest_digest(hashes)
            and target.get("program_sha256") == hashes["python.exe"]
            and target.get("child_sha256") == hashes[_DEFAULT_SOURCE_NAMES[0]]
            and target.get("backend_sha256") == hashes["asc/dev_arithmetic.py"]
            and target.get("default_sources_sha256") == {name: hashes[name] for name in _DEFAULT_SOURCE_NAMES})


def verify_default_network_active(staged, evidence):
    """Re-read both active worker filters by owned ID through a fresh observer session."""
    if not hosted_default_network_allowed() or type(evidence) is not dict or evidence.get("status") != "ACTIVE":
        raise ControlFilterError("DEFAULT_FILTER_NOT_ACTIVE")
    exe = _stage_exe(staged, arithmetic_worker=True, default_profile=True)
    if not _default_target_bound(staged, evidence.get("target", {})):
        raise ControlFilterError("DEFAULT_FILTER_TARGET_CHANGED")
    rows = evidence["filters"]
    ids = [rows[family]["filter_id"] for family in _DEFAULT_LAYERS]
    if any(type(i) is not int or not 0 < i < 2**64 for i in ids) or len(set(ids)) != 2:
        raise ControlFilterError("DEFAULT_FILTER_IDS")
    api = _Native()
    observer = api.open(False)
    try:
        with api.app(exe) as (_, app_id):
            for family, filter_id in zip(_DEFAULT_LAYERS, ids):
                row = rows[family]
                if (row["readback_verified"] is not True or row["removal_verified"] is not False
                        or row["app_id_sha256"] != hashlib.sha256(app_id).hexdigest()):
                    raise ControlFilterError("DEFAULT_FILTER_EVIDENCE_CHANGED")
                with api.read(observer, filter_id) as kernel:
                    _require_default_readback(kernel, filter_id, app_id, family, evidence, "live")
    finally:
        api.close(observer)
    return True


_DEFAULT_SOURCE_NAMES = (
    "asc/dev_windows_default_child.py",
    "asc/dev_windows_default_net_child.py",
    "asc/dev_windows_default_fs_child.py",
)


def _source_matches(name, digest):
    """Git can check text files out with either LF or CRLF on Windows."""
    source = (Path(__file__).resolve().parents[1] / name).read_bytes().replace(b"\r\n", b"\n")
    return digest in {hashlib.sha256(data).hexdigest() for data in (source, source.replace(b"\n", b"\r\n"))}


def check_default_filter_evidence(worker):
    """Replay one completed rule lifetime at the checkout that produced the receipt.

    Return diagnostics for incomplete installation, altered restrictions or identity,
    missing guardian observations, and unverified removal. No Windows APIs are used.
    """
    errors = []
    try:
        policy, identity = worker["filter_control"], worker["identity"]
        target, rows = policy["target"], policy["filters"]
        if (worker["scope"] != "WINDOWS_DEFAULT_DENY_DEVELOPER_TRIAL"
                or target["mode"] != "STAGED_NETWORK_ARITHMETIC" or set(rows) != set(_DEFAULT_LAYERS)):
            errors.append("filter target or family coverage")
        if (policy["status"] != "REMOVED" or policy["session_closed"] is not True
                or policy["cleanup_verified"] is not True or worker["cleanup_completed"] is not True
                or policy.get("error") is not None or policy.get("readback_failure") is not None):
            errors.append("filter teardown or native error")
        for field in ("program_sha256", "stage_manifest_sha256", "child_sha256", "backend_sha256"):
            if not re.fullmatch("[a-f0-9]{64}", target[field]) or target[field] != identity[field]:
                errors.append("filter target " + field)
        sources = target["default_sources_sha256"]
        if (set(sources) != set(_DEFAULT_SOURCE_NAMES) or sources.get(_DEFAULT_SOURCE_NAMES[0]) != target["child_sha256"]
                or any(not _source_matches(name, sources[name]) for name in _DEFAULT_SOURCE_NAMES)
                or not _source_matches("asc/dev_arithmetic.py", target["backend_sha256"])):
            errors.append("staged default arithmetic source identity")
        ids = {}
        for family, layer in (("ipv4", "ALE_AUTH_CONNECT_V4"), ("ipv6", "ALE_AUTH_CONNECT_V6")):
            row = rows[family]
            if (set(row) != {"layer", "action", "conditions", "filter_id", "app_id_sha256", "readback_verified", "removal_verified"}
                    or row["layer"] != layer or row["action"] != "BLOCK" or row["conditions"] != ["ALE_APP_ID"]
                    or row["readback_verified"] is not True or row["removal_verified"] is not True
                    or type(row["filter_id"]) is not int or not 0 < row["filter_id"] < 2**64
                    or not re.fullmatch("[a-f0-9]{64}", row["app_id_sha256"])):
                errors.append(family + " filter shape, native verification or teardown")
            actual = policy["native_readbacks"][family]
            expected = _expected_default(row["filter_id"], row["app_id_sha256"], family)
            if (type(actual.get("flags")) is not int or actual["flags"] not in (0, _INDEXED)
                    or {**actual, "flags": 0} != expected
                    or any(type(actual.get(k)) is not type(v) for k, v in expected.items())):
                errors.append(family + " native field readback differs from the required rule")
            ids[family] = row["filter_id"]
        if ids["ipv4"] == ids["ipv6"] or rows["ipv4"]["app_id_sha256"] != rows["ipv6"]["app_id_sha256"]:
            errors.append("independent family IDs and common application identity")
        life, usage, obs = worker["lifecycle"], worker["usage"], worker["observations"]
        pids = [life["supervisor_pid"], life["guardian_pid"], life["worker_pid"]]
        if (any(type(pid) is not int or not 0 < pid < 2**32 for pid in pids) or len(set(pids)) != 3
                or type(usage["worker_pid"]) is not int or life["worker_pid"] != usage["worker_pid"]):
            errors.append("guardian, supervisor or worker PID")
        for label in ("live_filter_ids", "post_reap_filter_ids"):
            if life[label] != ids or any(type(value) is not int for value in life[label].values()):
                errors.append(label + " disagrees with native filter IDs")
        if (usage["worker_reaped"] is not True or type(obs["active_processes_after"]) is not int
                or obs["active_processes_after"] != 0 or obs["stage_pre_post_verified"] is not True):
            errors.append("worker reap, empty Job or stage identity")
        events = life["events"]
        names = [ev["event"] for ev in events]
        times = [ev["monotonic_ns"] for ev in events]
        ordered = ["ACTIVE_BEFORE_RESUME", "WORKER_SIGNALED", "JOB_EMPTY", "ACTIVE_AFTER_REAP", "FILTERS_REMOVED"]
        if (not 5 <= len(events) <= 8 or len(set(names)) != len(names)
                or [event for event in names if event in ordered] != ordered
                or names[0] != ordered[0] or names[-1] != ordered[-1]
                or any(type(t) is not int or t <= 0 for t in times) or times != sorted(times)):
            errors.append("guardian filter readback, reap and removal ordering")
    except (KeyError, TypeError, IndexError, AttributeError, ValueError, OSError):
        errors.append("incomplete or malformed default filter evidence")
    return errors
