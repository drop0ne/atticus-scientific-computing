"""Query only exact developer-fixture endpoints and read-back WFP filter IDs."""
from pathlib import PureWindowsPath
import sys
import time

from . import dev_windows_loopback_audit as audit
from .dev_windows_default_net_child import ROUTES
from .dev_windows_default_net_peer import exact_ip


def layer(family):
    return {"ipv4": "ALE_AUTH_CONNECT_V4", "ipv6": "ALE_AUTH_CONNECT_V6"}[family]


def rule_id(filters, family):
    rule = filters.get(family, {})
    value = rule.get("filter_id")
    if (type(value) is int and 0 < value < 2**53 and rule.get("readback_verified") is True
            and rule.get("layer") == layer(family) and rule.get("action") == "BLOCK"
            and rule.get("conditions") == ["ALE_APP_ID"]):
        return value
    return None


def address_pairs(route, family):
    form, source, target, _ = ROUTES[route]
    if form != "mapped":
        return [(source, target)] if family == form else []
    # The application used AF_INET6; Windows may authorize IPv4 traffic.
    v4 = (exact_ip(source), exact_ip(target))
    if family == "ipv4":
        return [v4]
    # Both IPv6 spellings below represent the same literal mapped endpoint.
    import ipaddress
    return [(source, target), (str(ipaddress.ip_address(source)), str(ipaddress.ip_address(target)))]


def empty_event():
    return {"provider": "SECURITY_5157", "status": "UNAVAILABLE", "matches": [], "attempts": 0}


def events_for_cells(queries, executable, filters):
    """Poll the complete cohort together; each immutable query retains its child time window."""
    results = {cell: empty_event() for cell in queries}
    if sys.platform != "win32" or not queries:
        return results
    exe = PureWindowsPath(executable)
    if not exe.parent.name.startswith("asc-cpython-") or exe.name.lower() != "python.exe":
        return results
    try:
        image = audit._device_image(exe)
    except (OSError, ValueError, AttributeError):
        return results
    pending = {}
    for cell, query in queries.items():
        route = cell.rsplit("_", 1)[0]
        form = ROUTES[route][0]
        candidates = []
        for family in (("ipv4", "ipv6") if form == "mapped" else (form,)):
            number = rule_id(filters, family)
            if number is None:
                candidates = []
                break
            try:
                for addresses in address_pairs(route, family):
                    selector = audit._query(query["pid"], query["destination_port"], image,
                                            query["start_utc_ns"], query["end_utc_ns"], query["source_port"],
                                            protocol=query["protocol"], filter_id=number, address_pair=addresses)
                    match = dict(query, source_address=addresses[0], destination_address=addresses[1],
                                 family=family, layer=layer(family), filter_id=number)
                    candidates.append((selector, match))
            except (ValueError, TypeError, OverflowError):
                candidates = []
                break
        if candidates:
            pending[cell] = candidates
    for delay in (0, 0.35, 0.85, 1.8, 3.0):
        if not pending:
            break
        if delay:
            time.sleep(delay)
        for cell in tuple(pending):
            row = results[cell]
            row["attempts"] += 1
            matched = {}
            try:
                for selector, match in pending[cell]:
                    if audit._has_match(selector):
                        matched[match["filter_id"]] = match
            except (ValueError, TypeError, OSError, AttributeError):
                row["status"] = "UNAVAILABLE"
                del pending[cell]
                continue
            row["matches"] = list(matched.values())
            if matched:
                row["status"] = "MATCHED" if len(matched) == 1 else "AMBIGUOUS"
                del pending[cell]
            else:
                row["status"] = "NOT_OBSERVED"
    return results
