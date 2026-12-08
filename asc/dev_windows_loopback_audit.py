"""Optional read-only evidence for one broker-observed Windows loopback attempt.

The local event service applies all predicates before returning a handle. The
broker never renders event contents or reads other events. This helper does
not enable auditing, change firewall policy or open network connections.

Event meaning and supported filter origins:
https://learn.microsoft.com/windows/security/operating-system-security/network-security/windows-firewall/filter-origin-documentation
https://learn.microsoft.com/previous-versions/windows/it-pro/windows-10/security/threat-protection/auditing/event-5157
https://learn.microsoft.com/windows/win32/wes/consuming-events
"""
import ctypes
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
import sys
import time
from xml.etree import ElementTree


_MAX_WINDOW_NS = 30_000_000_000
_ORIGIN = "AppContainer Loopback"
# Named default filters documented for newer Windows event versions. Localized,
# missing, rule-specific or unfamiliar values have no AppContainer attribution.
_OTHER_ORIGINS = ("Boot Time Default", "Quarantine Default", "Query User Default",
                  "Stealth", "UWP Default", "WSH Default")


def _stamp(ns):
    seconds, remainder = divmod(ns, 1_000_000_000)
    stamp = datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    return f"{stamp}.{remainder // 100:07d}Z"


def _query(pid, port, image, start_ns, end_ns, source_port=None, *, protocol=6, filter_id=None,
           origin="APPCONTAINER_LOOPBACK", address_pair=("127.0.0.1", "127.0.0.1")):
    """Build only a bounded provider/flow/image/time/origin query."""
    if (type(pid) is not int or not 0 < pid <= 0xffffffff
            or type(port) is not int or not 0 < port <= 65535
            or (source_port is not None and (type(source_port) is not int or not 0 < source_port <= 65535))
            or type(protocol) is not int or protocol not in (6, 17)
            or origin not in ("APPCONTAINER_LOOPBACK", "OTHER_DOCUMENTED_BLOCK", "EXACT_FLOW")
            or (source_port is None and (protocol != 6 or origin != "APPCONTAINER_LOOPBACK"))
            or (filter_id is not None and origin != "APPCONTAINER_LOOPBACK")
            or (filter_id is not None and (source_port is None or type(filter_id) is not int
                                           or not 0 < filter_id < 2**53))
            or type(start_ns) is not int or type(end_ns) is not int
            or not 0 < start_ns <= end_ns <= 2**63 - 1 or end_ns - start_ns > _MAX_WINDOW_NS
            or type(image) is not str or not image.lower().startswith("\\device\\")
            or not image.lower().endswith("\\python.exe") or len(image) > 32767
            or any(ch in image for ch in ("'", '"')) or any(ord(ch) < 32 for ch in image)):
        raise ValueError("Incomplete scope for loopback audit")
    # Only fixed fixture literals are permitted. Preserve exact VM addresses,
    # protocol and both ports in each query, including IPv4-mapped event forms.
    pairs = (("127.0.0.1", "127.0.0.1"), ("::1", "::1"),
             ("192.168.251.1", "192.168.251.2"), ("fded:4153:4300:29::1", "fded:4153:4300:29::2"),
             ("::ffff:127.0.0.1", "::ffff:127.0.0.1"), ("::ffff:7f00:1", "::ffff:7f00:1"),
             ("::ffff:192.168.251.1", "::ffff:192.168.251.2"), ("::ffff:c0a8:fb01", "::ffff:c0a8:fb02"))
    if address_pair not in pairs or address_pair != pairs[0] and (filter_id is None or source_port is None):
        raise ValueError("Invalid fixed audit address pair")
    # The XML example gives decimal ProcessID, while the event description
    # describes a hexadecimal Pointer. Keep each supported spelling bound to
    # the identical PID; no fallback drops that predicate or broadens time.
    pid_values = [str(pid)] + [repr(value) for value in dict.fromkeys(
        f"0x{pid:0{width}{case}}" for width in (1, 8, 16) for case in ("x", "X"))]
    guard = ""
    if filter_id is not None:
        # A numeric XPath comparison is exact up to this validated 53-bit bound.
        guard = f" and Data[@Name='FilterRTID']={filter_id}"
    elif origin == "APPCONTAINER_LOOPBACK":
        guard = f" and Data[@Name='FilterOrigin']='{_ORIGIN}'"
    elif origin == "OTHER_DOCUMENTED_BLOCK":
        guard = " and (" + " or ".join(f"Data[@Name='FilterOrigin']='{item}'" for item in _OTHER_ORIGINS) + ")"
    source = "" if source_port is None else f" and Data[@Name='SourcePort']={source_port}"
    images = " or ".join(f"Data[@Name='Application']='{value}'" for value in dict.fromkeys((image.lower(), image)))
    document = ElementTree.Element("QueryList")
    query = ElementTree.SubElement(document, "Query", Id="0", Path="Security")
    # Use one native selection for the PID alternatives. Multiple identical
    # selections make Windows walk the same Security records repeatedly.
    process = " or ".join(f"Data[@Name='ProcessID']={value}" for value in pid_values)
    selector = (
        "*[System[Provider[@Name='Microsoft-Windows-Security-Auditing'] and EventID=5157 and "
        f"TimeCreated[@SystemTime >= '{_stamp(start_ns + 99)}' and @SystemTime <= '{_stamp(end_ns)}']] and "
        f"EventData[({process}) and Data[@Name='Protocol']={protocol} and "
        f"({images}) and Data[@Name='Direction']='%%14593' and "
        f"Data[@Name='SourceAddress']='{address_pair[0]}' and Data[@Name='DestAddress']='{address_pair[1]}' and "
        f"Data[@Name='DestPort']={port}{source}{guard}]]"
    )
    ElementTree.SubElement(query, "Select", Path="Security").text = selector
    return ElementTree.tostring(document, encoding="unicode")


def _device_image(executable):
    image = PureWindowsPath(executable)
    if (not image.is_absolute() or len(image.drive) != 2 or image.drive[1] != ":"
            or image.name.lower() != "python.exe" or ".." in image.parts):
        raise ValueError("Expected staged local interpreter")
    # TEMP can contain a DOS 8.3 ancestor alias; the event provider normally
    # records the canonical NT path. Existing ancestors can still be resolved
    # after the disposable leaf has been removed.
    image = PureWindowsPath(Path(executable).resolve(strict=False))
    kernel = ctypes.WinDLL("kernel32", use_last_error=True, winmode=0x800)
    convert = kernel.QueryDosDeviceW
    convert.argtypes = (ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32)
    convert.restype = ctypes.c_uint32
    device = ctypes.create_unicode_buffer(32768)
    if not convert(image.drive, device, len(device)):
        raise ctypes.WinError(ctypes.get_last_error())
    return device.value.rstrip("\\") + "\\" + "\\".join(image.parts[1:])


def _next_match(next_event, results, event, returned):
    """Continue a temporarily busy result cursor without resetting the query."""
    for wait_ms in (750, 1500):
        if next_event(results, 1, ctypes.byref(event), wait_ms, 0, ctypes.byref(returned)):
            return True
        error = ctypes.get_last_error()
        if error == 259:  # ERROR_NO_MORE_ITEMS
            return False
        if error != 1460:  # ERROR_TIMEOUT
            raise ctypes.WinError(error)
    raise ctypes.WinError(1460)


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
        if not _next_match(api.EvtNext, results, event, returned):
            return False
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


def observe_worker_flow_5157(pid, protocol, source_port, dest_port, executable, start_ns, end_ns):
    """Look for this worker's TCP or UDP block, then classify its documented origin.

    All selectors require the complete outbound IPv4 loopback flow, image, PID
    and UTC window. Delayed delivery only causes re-reading of that same window.
    A matching 5157 establishes a WFP block on the flow; origin attribution
    requires a separate matching origin predicate. No raw rule text is read.
    """
    result = {"status": "UNAVAILABLE", "origin_class": None, "native_error": None,
              "event_id": 5157, "policy_modified": False}
    if sys.platform != "win32":
        return result
    try:
        exe = PureWindowsPath(executable)
        if not exe.parent.name.startswith("asc-cpython-") or source_port is None:
            return result
        image = _device_image(executable)
        def query(origin):
            return _query(pid, dest_port, image, start_ns, end_ns, source_port, protocol=protocol, origin=origin)
        exact = query("EXACT_FLOW")
        for delay in (0, 0.35, 0.85):
            if delay:
                time.sleep(delay)
            if _has_match(exact):
                for origin in ("APPCONTAINER_LOOPBACK", "OTHER_DOCUMENTED_BLOCK"):
                    if _has_match(query(origin)):
                        result.update(status="MATCHED", origin_class=origin)
                        return result
                result.update(status="MATCHED", origin_class="UNATTRIBUTED")
                return result
        result["status"] = "NOT_OBSERVED"
    except (OSError, ValueError, TypeError, OverflowError, AttributeError) as error:
        result["native_error"] = getattr(error, "winerror", None)
    return result
