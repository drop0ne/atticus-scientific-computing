"""Optional read-only evidence for one broker-observed Windows loopback attempt.

The local event service applies all predicates before returning a handle. The
broker never renders event contents or reads other events. This helper does
not enable auditing, change firewall policy or open network connections.

Event meaning and supported filter origins:
https://learn.microsoft.com/windows/security/operating-system-security/network-security/windows-firewall/filter-origin-documentation
https://learn.microsoft.com/windows/win32/api/winevt/nf-winevt-evtquery
"""
import ctypes
from datetime import datetime, timezone
from pathlib import PureWindowsPath
import sys
from xml.etree import ElementTree


_MAX_WINDOW_NS = 30_000_000_000
_ORIGIN = "AppContainer Loopback"


def _stamp(ns):
    seconds, remainder = divmod(ns, 1_000_000_000)
    stamp = datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    return f"{stamp}.{remainder // 100:07d}Z"


def _query(pid, port, image, start_ns, end_ns, source_port=None, *, protocol=6, filter_id=None):
    """Build only a bounded provider/flow/image/time/origin query."""
    if (type(pid) is not int or not 0 < pid <= 0xffffffff
            or type(port) is not int or not 0 < port <= 65535
            or (source_port is not None and (type(source_port) is not int or not 0 < source_port <= 65535))
            or type(protocol) is not int or protocol not in (6, 17)
            or (filter_id is None and protocol != 6)
            or (filter_id is not None and (source_port is None or type(filter_id) is not int
                                           or not 0 < filter_id < 2**53))
            or type(start_ns) is not int or type(end_ns) is not int
            or not 0 < start_ns <= end_ns <= 2**63 - 1 or end_ns - start_ns > _MAX_WINDOW_NS
            or type(image) is not str or not image.lower().startswith("\\device\\")
            or not image.lower().endswith("\\python.exe") or len(image) > 32767
            or any(ch in image for ch in ("'", '"')) or any(ord(ch) < 32 for ch in image)):
        raise ValueError("Incomplete scope for loopback audit")
    # The native Security provider normally emits the lower-case NT image path.
    # Match only this staged image. No basename or suffix search is permitted.
    source_clause = "" if source_port is None else f"Data[@Name='SourcePort']={source_port} and "
    # Event XPath numeric comparison is exact for integers below 2**53. Larger
    # native filter IDs remain verifiable through the WFP UINT64 comparison.
    filter_clause = (f"Data[@Name='FilterOrigin']='{_ORIGIN}'" if filter_id is None
                     else f"Data[@Name='FilterRTID']={filter_id}")
    selector = (
        "*[System[Provider[@Name='Microsoft-Windows-Security-Auditing'] and EventID=5157 and "
        f"TimeCreated[@SystemTime >= '{_stamp(start_ns + 99)}' and @SystemTime <= '{_stamp(end_ns)}']] and "
        f"EventData[Data[@Name='ProcessID']={pid} and Data[@Name='Protocol']={protocol} and "
        f"Data[@Name='Application']='{image.lower()}' and Data[@Name='Direction']='%%14593' and "
        "Data[@Name='SourceAddress']='127.0.0.1' and Data[@Name='DestAddress']='127.0.0.1' and "
        f"{source_clause}Data[@Name='DestPort']={port} and {filter_clause}]]"
    )
    document = ElementTree.Element("QueryList")
    query = ElementTree.SubElement(document, "Query", Id="0", Path="Security")
    ElementTree.SubElement(query, "Select", Path="Security").text = selector
    return ElementTree.tostring(document, encoding="unicode")


def _device_image(executable):
    image = PureWindowsPath(executable)
    if (not image.is_absolute() or len(image.drive) != 2 or image.drive[1] != ":"
            or image.name.lower() != "python.exe" or ".." in image.parts):
        raise ValueError("Expected staged local interpreter")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True, winmode=0x800)
    convert = kernel.QueryDosDeviceW
    convert.argtypes = (ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32)
    convert.restype = ctypes.c_uint32
    device = ctypes.create_unicode_buffer(32768)
    if not convert(image.drive, device, len(device)):
        raise ctypes.WinError(ctypes.get_last_error())
    return device.value.rstrip("\\") + "\\" + "\\".join(image.parts[1:])


def _has_match(query):
    """Return an existence check. EvtNext gets at most one matching handle."""
    api = ctypes.WinDLL("wevtapi", use_last_error=True, winmode=0x800)
    handle, dword = ctypes.c_void_p, ctypes.c_uint32
    api.EvtQuery.argtypes = (handle, ctypes.c_wchar_p, ctypes.c_wchar_p, dword)
    api.EvtQuery.restype = handle
    api.EvtNext.argtypes = (handle, dword, ctypes.POINTER(handle), dword, dword, ctypes.POINTER(dword))
    api.EvtNext.restype = ctypes.c_int32
    api.EvtClose.argtypes = (handle,)
    api.EvtClose.restype = ctypes.c_int32
    results = api.EvtQuery(None, None, query, 0x201)  # channel path, newest first
    if not results:
        raise ctypes.WinError(ctypes.get_last_error())
    event = handle()
    returned = dword()
    try:
        if not api.EvtNext(results, 1, ctypes.byref(event), 250, 0, ctypes.byref(returned)):
            error = ctypes.get_last_error()
            if error == 259:  # ERROR_NO_MORE_ITEMS
                return False
            raise ctypes.WinError(error)
        if not event or returned.value != 1:
            raise ValueError("Unexpected event query result")
        return True
    finally:
        try:
            if event and not api.EvtClose(event):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            if not api.EvtClose(results):
                raise ctypes.WinError(ctypes.get_last_error())


def observe_loopback_block(pid, port, executable, start_ns, end_ns, *, source_port=None):
    """Check an already generated 5157 for this confined worker, TCP peer and time window.

    Times are UTC Unix nanoseconds around the single child launch and exit.
    Missing events, access, fields or a recognized filter origin have no
    positive evidentiary value. Only a matched event attributes this flow.
    """
    result = {"status": "UNAVAILABLE", "event_id": 5157, "filter_origin": None,
              "native_error": None, "policy_modified": False}
    if sys.platform != "win32":
        return result
    try:
        matched = _has_match(_query(pid, port, _device_image(executable), start_ns, end_ns, source_port))
    except (OSError, ValueError, TypeError, OverflowError, AttributeError) as error:
        result["native_error"] = getattr(error, "winerror", None)
        return result
    if matched:
        result.update(status="MATCHED", filter_origin=_ORIGIN)
    else:
        result["status"] = "NOT_OBSERVED"
    return result
