"""Read two WFP engine options and one system audit subcategory before a calibration.

These settings give context for interpreting missing events. Correlation with
the actual flow is measured independently by the WFP and Security readers.
https://learn.microsoft.com/windows/win32/api/fwpmu/nf-fwpmu-fwpmenginegetoption0
https://learn.microsoft.com/windows/win32/api/ntsecapi/nf-ntsecapi-auditquerysystempolicy
https://learn.microsoft.com/windows/win32/fwp/auditing-and-logging
"""
import ctypes as ct
import sys
from uuid import UUID

from .dev_windows_wfp import _P, _U8, _U32, _Value


_GUID = _U8 * 16
_CONNECTION = UUID("0cce9226-69ae-11d9-bed3-505054503030").bytes_le
_CAPABILITY_DROP = 0x04  # FWPM_NET_EVENT_KEYWORD_CAPABILITY_DROP, fwpmtypes.h


class _AuditPolicy(ct.Structure):
    _fields_ = [("subcategory", _GUID), ("flags", _U32), ("category", _GUID)]


def _empty_option():
    return {"native_status": None, "value_type": None, "value": None}


def _query_option(api, engine, option):
    row = _empty_option()
    buffer = _P()
    row["native_status"] = api.FwpmEngineGetOption0(engine, option, ct.byref(buffer))
    if row["native_status"] == 0 and buffer:
        try:
            result = ct.cast(buffer, ct.POINTER(_Value)).contents
            row["value_type"] = result.type
            if result.type == 3:  # FWP_UINT32
                row["value"] = result.value.uint32
        finally:
            api.FwpmFreeMemory0(ct.byref(buffer))
    return row


def _read_wfp(row):
    api = ct.WinDLL("fwpuclnt", winmode=0x800)
    api.FwpmEngineOpen0.argtypes = [ct.c_wchar_p, _U32, _P, _P, ct.POINTER(_P)]
    api.FwpmEngineOpen0.restype = _U32
    api.FwpmEngineGetOption0.argtypes = [_P, _U32, ct.POINTER(_P)]
    api.FwpmEngineGetOption0.restype = _U32
    api.FwpmFreeMemory0.argtypes, api.FwpmFreeMemory0.restype = [ct.POINTER(_P)], None
    api.FwpmEngineClose0.argtypes, api.FwpmEngineClose0.restype = [_P], _U32
    engine = _P()
    row["open_status"] = api.FwpmEngineOpen0(None, 10, None, None, ct.byref(engine))
    if row["open_status"] != 0 or not engine:
        return
    try:
        row["collect_net_events"] = _query_option(api, engine, 0)
        row["match_any_keywords"] = _query_option(api, engine, 1)
        collect = row["collect_net_events"]["value"]
        keywords = row["match_any_keywords"]["value"]
        if collect in (0, 1):
            row["collection_enabled"] = bool(collect)
        if keywords is not None:
            row["capability_drop_keyword"] = bool(keywords & _CAPABILITY_DROP)
    finally:
        row["close_status"] = api.FwpmEngineClose0(engine)


def _read_audit(row):
    api = ct.WinDLL("advapi32", use_last_error=True, winmode=0x800)
    api.AuditQuerySystemPolicy.argtypes = [ct.POINTER(_GUID), _U32, ct.POINTER(_P)]
    api.AuditQuerySystemPolicy.restype = _U8  # BOOLEAN
    api.AuditFree.argtypes, api.AuditFree.restype = [_P], None
    requested = _GUID.from_buffer_copy(_CONNECTION)
    buffer = _P()
    success = api.AuditQuerySystemPolicy(ct.byref(requested), 1, ct.byref(buffer))
    if not success:
        row["native_status"] = ct.get_last_error()
        return
    row["native_status"] = 0
    if buffer:
        try:
            result = ct.cast(buffer, ct.POINTER(_AuditPolicy)).contents
            row["subcategory_matched"] = bytes(result.subcategory) == _CONNECTION
            if row["subcategory_matched"]:
                row["auditing_information"] = flags = result.flags
                # 1=success, 2=failure, 3=both, 4=none. 0=unchanged.
                if flags in (1, 2, 3, 4):
                    row["failure_auditing_enabled"] = bool(flags & 2)
        finally:
            api.AuditFree(buffer)


def observe_telemetry_readiness():
    """Snapshot local Windows x64 telemetry configuration with a fixed query count.

    Numeric Win32 status zero means the call succeeded. A null derived flag
    means its setting could not be established. The audit flags describe
    system policy for Filtering Platform Connection (including event 5157).
    """
    wfp = {"open_status": None, "close_status": None, "api_error": None,
           "collect_net_events": _empty_option(), "match_any_keywords": _empty_option(),
           "collection_enabled": None, "capability_drop_keyword": None}
    audit = {"native_status": None, "api_error": None, "subcategory_matched": None,
             "auditing_information": None, "failure_auditing_enabled": None}
    receipt = {"read_only": True, "wfp": wfp, "filtering_platform_connection": audit}
    if sys.platform != "win32" or ct.sizeof(_P) != 8:
        return receipt
    for reader, row in ((_read_wfp, wfp), (_read_audit, audit)):
        try:
            reader(row)
        except (AttributeError, OSError) as error:
            row["api_error"] = getattr(error, "winerror", None) or "API_UNAVAILABLE"
    return receipt
