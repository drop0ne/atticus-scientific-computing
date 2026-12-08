"""Read-only, bounded WFP net-event evidence for one disposable worker's loopback flow.

FWPM_NET_EVENT_ENUM_TEMPLATE0 supports app ID, endpoint addresses/ports,
protocol, event type and time. Package SID is verified on each returned event.
https://learn.microsoft.com/windows/win32/api/fwpmtypes/ns-fwpmtypes-fwpm_net_event_enum_template0
https://learn.microsoft.com/windows/win32/api/fwpmtypes/ns-fwpmtypes-fwpm_net_event2
"""
import ctypes as ct
from contextlib import ExitStack
from pathlib import PureWindowsPath
import sys
import time
from uuid import UUID


_U8, _U16, _U32, _U64, _P = ct.c_uint8, ct.c_uint16, ct.c_uint32, ct.c_uint64, ct.c_void_p
_LOOPBACK = 0x7f000001  # WFP stores IPv4 addresses and ports in host order.
_REQUIRED_FLAGS = 0x053f  # protocol, both addresses/ports, app ID, IP version and package SID
_EPOCH = 116444736000000000  # Unix epoch in 100 ns ticks since 1601-01-01.
_TYPES = {7: "CAPABILITY_DROP", 3: "CLASSIFY_DROP"}
# Windows SDK fwpmu.h condition GUIDs.
_KEYS = {
    "protocol": "3971ef2b-623e-4f9a-8cb1-6e79b806b9a7", "app": "d78e1e87-8644-4ea5-9437-d809ecefc971",
    "local_address": "d9ee00de-c1ef-4617-bfe3-ffd8f5a08957", "remote_address": "b235ae9a-1d64-49b8-a44c-5ff3d9095045",
    "local_port": "0c1ba1af-5765-453f-af22-a8f791ac775b", "remote_port": "c35a604d-d22b-4e1a-91b4-68f674ee674b",
    "event_type": "206e9996-490e-40cf-b831-b38641eb6fcb",
}


class _FileTime(ct.Structure):
    _fields_ = [("low", _U32), ("high", _U32)]

    @classmethod
    def from_ticks(cls, ticks):
        return cls(ticks & 0xffffffff, ticks >> 32)


class _Blob(ct.Structure):
    _fields_ = [("size", _U32), ("data", _P)]


class _Union(ct.Union):
    _fields_ = [("uint8", _U8), ("uint16", _U16), ("uint32", _U32), ("pointer", _P)]


class _Value(ct.Structure):
    _fields_ = [("type", _U32), ("value", _Union)]


class _Condition(ct.Structure):
    _fields_ = [("key", _U8 * 16), ("match", _U32), ("value", _Value)]


class _Template(ct.Structure):
    _fields_ = [("start", _FileTime), ("end", _FileTime), ("count", _U32), ("conditions", ct.POINTER(_Condition))]


class _Address(ct.Union):
    _fields_ = [("v4", _U32), ("v6", _U8 * 16)]


class _Header(ct.Structure):
    _fields_ = [("time", _FileTime), ("flags", _U32), ("version", _U32), ("protocol", _U8),
                ("local", _Address), ("remote", _Address), ("local_port", _U16), ("remote_port", _U16),
                ("scope", _U32), ("app", _Blob), ("user_sid", _P), ("family", _U32), ("package_sid", _P)]


class _Event(ct.Structure):
    _fields_ = [("header", _Header), ("type", _U32), ("detail", _P)]


class _CapabilityDrop(ct.Structure):
    _fields_ = [("capability", _U32), ("filter", _U64), ("loopback", _U32)]


class _ClassifyDrop(ct.Structure):
    # Only the SDK fields through isLoopback are used.
    _fields_ = [("filter", _U64), ("layer", _U16), ("reauth", _U32), ("original_profile", _U32),
                ("current_profile", _U32), ("direction", _U32), ("loopback", _U32)]


def _native():
    api = ct.WinDLL("fwpuclnt", winmode=0x800)
    signatures = {
        "FwpmEngineOpen0": [ct.c_wchar_p, _U32, _P, _P, ct.POINTER(_P)],
        "FwpmEngineClose0": [_P],
        "FwpmGetAppIdFromFileName0": [ct.c_wchar_p, ct.POINTER(_P)],
        "FwpmNetEventCreateEnumHandle0": [_P, ct.POINTER(_Template), ct.POINTER(_P)],
        "FwpmNetEventEnum2": [_P, _P, _U32, ct.POINTER(_P), ct.POINTER(_U32)],
        "FwpmNetEventDestroyEnumHandle0": [_P, _P],
    }
    for name, args in signatures.items():
        fn = getattr(api, name)
        fn.argtypes, fn.restype = args, _U32
    api.FwpmFreeMemory0.argtypes, api.FwpmFreeMemory0.restype = [ct.POINTER(_P)], None
    security = ct.WinDLL("advapi32", winmode=0x800)
    security.EqualSid.argtypes, security.EqualSid.restype = [_P, _P], ct.c_int32
    return api, security.EqualSid


class _NativeError(Exception):
    """Capture the numeric API status without returning path or account data."""


def _check(code):
    if code:
        raise _NativeError(code)


def _template(app, protocol, local_port, remote_port, start, end, event_type):
    """All seven conditions are sent to BFE as FWP_MATCH_EQUAL predicates."""
    values = [("protocol", 1, _Union(uint8=protocol)), ("local_address", 3, _Union(uint32=_LOOPBACK)),
              ("remote_address", 3, _Union(uint32=_LOOPBACK)), ("local_port", 2, _Union(uint16=local_port)),
              ("remote_port", 2, _Union(uint16=remote_port)), ("app", 12, _Union(pointer=app)),
              ("event_type", 3, _Union(uint32=event_type))]
    conditions = (_Condition * len(values))()
    for condition, (key, tag, value) in zip(conditions, values):
        condition.key[:] = UUID(_KEYS[key]).bytes_le
        condition.value = _Value(tag, value)
    return _Template(_FileTime.from_ticks(start), _FileTime.from_ticks(end), len(values), conditions)


def _matches(event, kind, app_id, sid, equal_sid, protocol, local_port, remote_port, start, end, filter_id=None):
    h = event.header
    stamp = (h.time.high << 32) | h.time.low
    # A desktop calibration matches the installed filter instead of a package SID.
    # addressFamily is defined only for IP_VERSION_NONE; IPv4 uses ipVersion.
    required = _REQUIRED_FLAGS if filter_id is None else _REQUIRED_FLAGS & ~0x0400
    if (event.type != kind or not event.detail or h.flags & required != required
            or h.version != 0 or h.protocol != protocol or not start <= stamp <= end
            or h.local.v4 != _LOOPBACK or h.remote.v4 != _LOOPBACK or h.local_port != local_port
            or h.remote_port != remote_port
            or h.app.size != len(app_id) or not h.app.data
            or ct.string_at(h.app.data, h.app.size) != app_id):
        return False
    if filter_id is None:
        if not h.package_sid or not equal_sid(h.package_sid, sid):
            return False
    elif kind != 3:
        return False
    if kind == 7:
        detail = ct.cast(event.detail, ct.POINTER(_CapabilityDrop)).contents
        return bool(detail.filter and detail.loopback == 1 and detail.capability in (0, 1, 2))
    detail = ct.cast(event.detail, ct.POINTER(_ClassifyDrop)).contents
    return bool(detail.filter and (filter_id is None or detail.filter == filter_id)
                and detail.loopback == 1 and detail.direction == 0x3901)


def _read(exe, sid, protocol, local_port, remote_port, start, end, filter_id=None):
    api, equal_sid = _native()
    engine, app = _P(), _P()
    with ExitStack() as session:
        _check(api.FwpmEngineOpen0(None, 10, None, None, ct.byref(engine)))  # local RPC_C_AUTHN_WINNT
        session.callback(lambda: _check(api.FwpmEngineClose0(engine)))
        _check(api.FwpmGetAppIdFromFileName0(str(exe), ct.byref(app)))
        session.callback(api.FwpmFreeMemory0, ct.byref(app))
        if not app:
            raise ValueError("Missing staged app identity")
        blob = ct.cast(app, ct.POINTER(_Blob)).contents
        if not blob.data or not 0 < blob.size <= 65536:
            raise ValueError("Invalid staged app identity")
        app_id = ct.string_at(blob.data, blob.size)
        for kind, label in _TYPES.items():
            if filter_id is not None and kind != 3:
                continue
            template = _template(app, protocol, local_port, remote_port, start, end, kind)
            with ExitStack() as query:
                handle, rows, count = _P(), _P(), _U32()
                _check(api.FwpmNetEventCreateEnumHandle0(engine, ct.byref(template), ct.byref(handle)))
                query.callback(lambda: _check(api.FwpmNetEventDestroyEnumHandle0(engine, handle)))
                _check(api.FwpmNetEventEnum2(engine, handle, 4, ct.byref(rows), ct.byref(count)))
                if rows:
                    query.callback(api.FwpmFreeMemory0, ct.byref(rows))
                if count.value > 4 or (count.value and not rows):
                    raise ValueError("Invalid WFP response")
                items = ct.cast(rows, ct.POINTER(ct.POINTER(_Event)))
                for i in range(count.value):
                    if items[i] and _matches(items[i].contents, kind, app_id, sid, equal_sid,
                                              protocol, local_port, remote_port, start, end, filter_id):
                        return label
    return None


def observe_wfp_drop(executable, sid, protocol, local_port, remote_port, start_ns, end_ns):
    """Match a WFP drop to one probe; missing source ports or data yield no positive claim.

    The broker passes its live temporary profile SID, staged app, both exact
    flow ports and the UTC launch/exit window in Unix nanoseconds. Each of two
    event kinds returns up to four rows. One delayed read repeats the same
    closed window if neither kind was immediately visible.
    """
    row = {"status": "UNAVAILABLE", "event_type": None, "package_sid_matched": False,
           "app_id_matched": False, "flow_time_matched": False, "loopback": False,
           "policy_modified": False, "native_error": None}
    if sys.platform != "win32" or ct.sizeof(_P) != 8:
        return row
    try:
        exe = PureWindowsPath(executable)
        if (not exe.is_absolute() or len(exe.drive) != 2 or not exe.parent.name.startswith("asc-cpython-")
                or exe.name.lower() != "python.exe" or ".." in exe.parts or not isinstance(sid, _P) or not sid.value
                or type(protocol) is not int or protocol not in (6, 17)
                or not all(type(p) is int and 0 < p <= 65535 for p in (local_port, remote_port))
                or type(start_ns) is not int or type(end_ns) is not int or not 0 < start_ns <= end_ns <= 2**63-1
                or end_ns - start_ns > 30_000_000_000):
            return row
        args = (exe, sid, protocol, local_port, remote_port, _EPOCH + (start_ns + 99) // 100,
                _EPOCH + end_ns // 100)
        result = _read(*args)
        if result is None:
            time.sleep(0.35)
            result = _read(*args)
    except _NativeError as error:
        row["native_error"] = error.args[0]
        return row
    except (OSError, TypeError, ValueError, AttributeError) as error:
        row["native_error"] = getattr(error, "winerror", None)
        return row
    if result:
        row.update(status="MATCHED", event_type=result, package_sid_matched=True,
                   app_id_matched=True, flow_time_matched=True, loopback=True)
    else:
        row["status"] = "NOT_OBSERVED"
    return row


def observe_calibration_drop(executable, pid, protocol, local_port, remote_port, start_ns, end_ns, filter_id,
                             *, wait_for_audit=False):
    """Check for a disposable filter's outbound drop in two read-only providers.

    WFP must match the unique staged image, exact installed filter ID, IPv4
    loopback five-tuple and UTC child lifetime. Event 5157 additionally binds
    the child PID. Retry both for the same closed interval after 350 ms. The
    dedicated failure-audit run polls the identical Security selector for up to
    six seconds of additional scheduled wait in total. Provider errors stop
    that reader. Neither reader changes settings or returns image paths or logs.
    """
    from . import dev_windows_loopback_audit as audit

    wfp = {"status": "UNAVAILABLE", "matched_filter_id": None, "event_type": None, "native_error": None}
    security = {"status": "UNAVAILABLE", "matched_filter_id": None, "native_error": None}
    row = {"wfp": wfp, "security_5157": security, "security_query_attempts": 0, "read_only": True}
    if sys.platform != "win32" or ct.sizeof(_P) != 8:
        return row
    try:
        exe = PureWindowsPath(executable)
    except TypeError:
        return row
    if (not exe.is_absolute() or len(exe.drive) != 2 or exe.drive[1] != ":" or ".." in exe.parts
            or not exe.parent.name.startswith("asc-cpython-") or exe.name.lower() != "python.exe"
            or type(pid) is not int or not 0 < pid <= 0xffffffff
            or type(protocol) is not int or protocol not in (6, 17)
            or not all(type(port) is int and 0 < port <= 65535 for port in (local_port, remote_port))
            or type(filter_id) is not int or not 0 < filter_id <= 0xffffffffffffffff
            or type(start_ns) is not int or type(end_ns) is not int or not 0 < start_ns <= end_ns <= 2**63 - 1
            or end_ns - start_ns > 30_000_000_000):
        return row
    start_tick = _EPOCH + (start_ns + 99) // 100
    end_tick = _EPOCH + end_ns // 100
    if start_tick > end_tick:
        return row
    delays = (0, 0.35, 0.85, 1.8, 3.0) if wait_for_audit is True else (0, 0.35)
    query = None
    for attempt, delay in enumerate(delays):
        read_wfp = attempt == 0 or (attempt == 1 and wfp["status"] == "NOT_OBSERVED")
        read_security = attempt == 0 or security["status"] == "NOT_OBSERVED"
        if not (read_wfp or read_security):
            break
        if delay:
            time.sleep(delay)
        if read_wfp:
            try:
                event = _read(exe, None, protocol, local_port, remote_port, start_tick, end_tick, filter_id)
            except _NativeError as error:
                wfp.update(status="UNAVAILABLE", native_error=error.args[0])
            except (OSError, ValueError, TypeError, AttributeError) as error:
                wfp.update(status="UNAVAILABLE", native_error=getattr(error, "winerror", None))
            else:
                if event == "CLASSIFY_DROP":
                    wfp.update(status="MATCHED", matched_filter_id=filter_id, event_type=event)
                else:
                    wfp["status"] = "NOT_OBSERVED"
        if read_security:
            try:
                if query is None:
                    query = audit._query(pid, remote_port, audit._device_image(exe), start_ns, end_ns, local_port,
                                         protocol=protocol, filter_id=filter_id)
                row["security_query_attempts"] += 1
                matched = audit._has_match(query)
            except (OSError, ValueError, TypeError, OverflowError, AttributeError) as error:
                security.update(status="UNAVAILABLE", native_error=getattr(error, "winerror", None))
            else:
                if matched:
                    security.update(status="MATCHED", matched_filter_id=filter_id)
                else:
                    security["status"] = "NOT_OBSERVED"
    return row
