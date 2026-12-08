"""Broker-owned fixtures for the fixed default-profile Windows arithmetic trial.

All mutations stay inside a fresh trusted stage, a fresh private sibling or
the newly derived profile. Receipts expose logical names and digests only.
"""
from contextlib import ExitStack, contextmanager
import ctypes as ct
import hashlib
import json
import ntpath
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import shutil
import subprocess
import tempfile
import threading

from . import dev_windows_appcontainer as container
from . import dev_windows_default_fs_child as child

_SENTINEL_LOCK = threading.Lock()
_PROFILE = re.compile(r"asc\.isolation\.[0-9a-f]{32}")
_MODULE = "asc/dev_windows_default_child.py"


def stage_contents():
    return {child.FIXTURE_DIR + "/" + name: b"ASC default filesystem fixture " + name.encode("ascii") + b"\n"
            for name in child.FILES}


def seed_stage(stage, hashes):
    """Add new sacrificial files before the stage's first exact manifest readback."""
    directory = stage / child.FIXTURE_DIR
    directory.mkdir()
    total = 0
    for relative, contents in stage_contents().items():
        with (stage / relative).open("xb") as handle:
            handle.write(contents)
        hashes[relative] = hashlib.sha256(contents).hexdigest()
        total += len(contents)
    return total


def _local_root(text):
    """Check Win32 path spelling before any namespace lookup or filesystem call."""
    root = PureWindowsPath(text)
    components = str(text).replace("/", "\\").split("\\")
    if (not re.fullmatch("[a-zA-Z]:", root.drive) or not root.is_absolute()
            or not re.match(r"^[A-Za-z]:[\\/]", str(text))
            or any(part in ("", ".", "..") or ntpath.isreserved(part) for part in components[1:])):
        raise container._Unavailable("FILESYSTEM_UNSUPPORTED_ROOT")


def _ordinary(path):
    meta = path.lstat()
    if (stat.S_ISLNK(meta.st_mode) or getattr(meta, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISREG(meta.st_mode) or stat.S_ISDIR(meta.st_mode))
            or stat.S_ISREG(meta.st_mode) and meta.st_nlink != 1):
        raise container._Unavailable("FILESYSTEM_AMBIGUOUS_OBJECT")
    return meta


def _root(path):
    _local_root(str(path))
    for parent in reversed(path.parents):
        _ordinary(parent)
    return _ordinary(path)


def _digest(value):
    return hashlib.sha256(json.dumps(value, separators=(",", ":"), sort_keys=True).encode("utf-8")).hexdigest()


def _snapshot(root):
    """Bounded, non-following inventory including object identity, not just contents."""
    _ordinary(root)
    pending = [root]
    entries = []
    content_bytes = 0
    while pending:
        parent = pending.pop()
        for path in parent.iterdir():
            meta = _ordinary(path)
            name = path.relative_to(root).as_posix()
            entry = [name, meta.st_dev, meta.st_ino]
            if stat.S_ISDIR(meta.st_mode):
                pending.append(path)
                entry += ["directory"]
            else:
                content_bytes += meta.st_size
                if content_bytes > 64 * 1024 ** 2 or meta.st_size > 16 * 1024 ** 2:
                    raise container._Unavailable("FILESYSTEM_INVENTORY_LIMIT")
                with path.open("rb") as stream:
                    data = stream.read(meta.st_size + 1)
                if len(data) != meta.st_size:
                    raise container._Unavailable("FILESYSTEM_INVENTORY_UNSTABLE")
                entry += ["file", hashlib.sha256(data).hexdigest()]
            entries.append(entry)
            if len(entries) > 512:
                raise container._Unavailable("FILESYSTEM_INVENTORY_LIMIT")
    return {"sha256": _digest(sorted(entries)), "entries": len(entries)}


def _numeric_sid(api, sid, name):
    if not isinstance(name, str) or not _PROFILE.fullmatch(name):
        raise container._Unavailable("FILESYSTEM_PROFILE_IDENTITY")
    userenv = ct.WinDLL("userenv", use_last_error=True, winmode=0x800)
    advapi = ct.WinDLL("advapi32", use_last_error=True, winmode=0x800)
    kernel = ct.WinDLL("kernel32", use_last_error=True, winmode=0x800)
    ptr = ct.c_void_p
    derive = userenv.DeriveAppContainerSidFromAppContainerName
    derive.argtypes, derive.restype = [ct.c_wchar_p, ct.POINTER(ptr)], ct.c_int32
    stringify = advapi.ConvertSidToStringSidW
    stringify.argtypes, stringify.restype = [ptr, ct.POINTER(ptr)], ct.c_int32
    kernel.LocalFree.argtypes, kernel.LocalFree.restype = [ptr], ptr
    derived = ptr()
    hr = derive(name, ct.byref(derived))
    if hr:
        raise container._Unavailable("FILESYSTEM_PROFILE_DERIVE", hr & 0xffffffff)
    try:
        if not api.EqualSid(sid, derived):
            raise container._Unavailable("FILESYSTEM_PROFILE_IDENTITY")
        raw = ptr()
        container._checked(stringify(derived, ct.byref(raw)), "FILESYSTEM_PROFILE_STRING")
        try:
            value = ct.wstring_at(raw)
        finally:
            container._checked(not kernel.LocalFree(raw), "FILESYSTEM_PROFILE_STRING_FREE")
    finally:
        container._checked(not api.FreeSid(derived), "FILESYSTEM_PROFILE_SID_FREE")
    if not re.fullmatch(r"S-1-15-2-(?:\d+-){6}\d+", value):
        raise container._Unavailable("FILESYSTEM_PROFILE_SID_FORMAT")
    return value


def _read_package_acl(package, sid, api, integrity_level):
    """Read the installed DACL on every ordinary object in the fresh package."""
    native = ct.WinDLL("advapi32", use_last_error=True, winmode=0x800)
    kernel = ct.WinDLL("kernel32", use_last_error=True, winmode=0x800)
    ptr = ct.c_void_p
    get_info = native.GetNamedSecurityInfoW
    get_info.argtypes = [ct.c_wchar_p, ct.c_int, ct.c_uint32] + [ct.POINTER(ptr)] * 5
    get_info.restype = ct.c_uint32
    get_ace = native.GetAce
    get_ace.argtypes, get_ace.restype = [ptr, ct.c_uint32, ct.POINTER(ptr)], ct.c_int32
    kernel.LocalFree.argtypes, kernel.LocalFree.restype = [ptr], ptr
    # Explicit denies through icacls' WD,AD,WEA,WA,DC,DE,WDAC,WO.
    required = 0x000D0156
    checked = 0
    pending = [package]
    while pending:
        path = pending.pop()
        is_dir = stat.S_ISDIR(_ordinary(path).st_mode)
        descriptor, dacl, sacl = ptr(), ptr(), ptr()
        # Get just DACL + mandatory label. Do not request unrelated system audit rules.
        error = get_info(str(path), 1, 4 | 0x10, None, None, ct.byref(dacl), ct.byref(sacl), ct.byref(descriptor))
        if error:
            raise container._Unavailable("FILESYSTEM_PROFILE_DACL_QUERY", error)
        try:
            if not dacl:
                raise container._Unavailable("FILESYSTEM_NULL_PROFILE_DACL")
            # Header ACL.AceCount is a WORD at byte offset 4. The OS owns and
            # validates the self-relative descriptor returned by GetNamedSecurityInfoW.
            ace_count = ct.c_uint16.from_address(dacl.value + 4).value
            matched = False
            for index in range(ace_count):
                ace = ptr()
                container._checked(get_ace(dacl, index, ct.byref(ace)), "FILESYSTEM_PROFILE_ACE")
                kind, flags = (ct.c_uint8 * 2).from_address(ace.value)
                if flags & 8:  # INHERIT_ONLY_ACE is ineffective on this object.
                    continue
                if kind in (0, 5, 9, 11):  # ACCESS_ALLOWED, OBJECT and CALLBACK variants
                    break
                if kind == 1 and not flags & 16 and api.EqualSid(ace.value + 8, sid):
                    mask = ct.c_uint32.from_address(ace.value + 4).value
                    if mask & required == required and (not is_dir or flags & 3 == 3):
                        matched = True
                        break
            if not matched:
                raise container._Unavailable("FILESYSTEM_PROFILE_DACL_MISMATCH")
            if not sacl:
                raise container._Unavailable("FILESYSTEM_PROFILE_LABEL_MISSING")
            verified_label = False
            count = ct.c_uint16.from_address(sacl.value + 4).value
            for index in range(count):
                ace = ptr()
                container._checked(get_ace(sacl, index, ct.byref(ace)), "FILESYSTEM_PROFILE_LABEL_ACE")
                kind, flags = (ct.c_uint8 * 2).from_address(ace.value)
                if kind != 0x11 or flags & 8:
                    continue
                mask = ct.c_uint32.from_address(ace.value + 4).value
                size = ct.c_uint16.from_address(ace.value + 2).value
                if (size >= 20 and ct.string_at(ace.value + 8, 8) == bytes.fromhex("0101000000000010")
                        and ct.c_uint32.from_address(ace.value + 16).value == integrity_level
                        and mask & 1 and (not is_dir or flags & 3 == 3)):
                    verified_label = True
                else:
                    raise container._Unavailable("FILESYSTEM_PROFILE_LABEL_CONFLICT")
            if not verified_label:
                raise container._Unavailable("FILESYSTEM_PROFILE_LABEL_READBACK")
        finally:
            container._checked(not kernel.LocalFree(descriptor), "FILESYSTEM_PROFILE_DACL_FREE")
        checked += 1
        if checked > 513:
            raise container._Unavailable("FILESYSTEM_INVENTORY_LIMIT")
        if is_dir:
            pending.extend(path.iterdir())
    return {"native_objects": checked, "deny_mask": required, "matched_package_sid": True,
            "inheritance_verified": True, "integrity_rid": integrity_level,
            "mandatory_no_write_up": True, "labelled_objects": checked}


def _native_layout(native, parent, name, sid):
    """Recognize only the generated name or its independently derived package SID."""
    if native == parent.parent:
        raise container._Unavailable("FILESYSTEM_NATIVE_FOLDER_IS_BROKER_LOCALAPPDATA")
    for root in (native, *list(native.parents)[:3]):
        if root.name.casefold() not in (name.casefold(), sid.casefold()):
            continue
        if root.parent.name.casefold() != "packages" or root.drive.casefold() != parent.drive.casefold():
            raise container._Unavailable("FILESYSTEM_NATIVE_PACKAGE_PARENT_NAME_OR_VOLUME")
        suffix = tuple(p.casefold() for p in native.relative_to(root).parts)
        return root, "MONIKER" if root.name.casefold() == name.casefold() else "DERIVED_SID", suffix
    raise container._Unavailable("FILESYSTEM_NATIVE_PACKAGE_COMPONENT_UNRECOGNIZED")


def _remove_created(root, original):
    # Never follow a replaced root or recurse into a newly introduced alias.
    now = _ordinary(root)
    if not os.path.samestat(original, now):
        raise container._Unavailable("FILESYSTEM_CREATED_ROOT_IDENTITY_CHANGED")
    _snapshot(root)
    shutil.rmtree(root)


def _package(api, sid, name, owned):
    numeric = _numeric_sid(api, sid, name)
    temp = Path(container._launch_environment(api, {}, name)["TEMP"])
    package = temp.parents[1]
    parent = package.parent
    if package.name != name or parent.name.casefold() != "packages":
        raise container._Unavailable("FILESYSTEM_PACKAGE_ROOT")
    _root(parent)
    userenv = ct.WinDLL("userenv", use_last_error=True, winmode=0x800)
    get_folder = userenv.GetAppContainerFolderPath
    get_folder.argtypes = [ct.c_wchar_p, ct.POINTER(ct.c_void_p)]
    get_folder.restype = ct.c_int32
    raw = ct.c_void_p()
    hr = get_folder(numeric, ct.byref(raw))
    try:
        if hr or not raw:
            raise container._Unavailable("FILESYSTEM_NATIVE_PACKAGE_PATH", hr & 0xffffffff)
        native = Path(ct.wstring_at(raw))
        _local_root(str(native))
    finally:
        api.CoTaskMemFree(raw)
    native_root, form, suffix = _native_layout(native, parent, name, numeric)
    _root(native_root.parent)
    if not parent.samefile(native_root.parent):
        raise container._Unavailable("FILESYSTEM_NATIVE_PACKAGE_PARENT_OBJECT_MISMATCH")
    roots = []
    for root in (package, native_root):
        try:
            root.mkdir()
        except FileExistsError:
            _ordinary(root)
        else:
            owned.callback(_remove_created, root, _ordinary(root))
        if not any(root.samefile(existing) for existing in roots):
            roots.append(root)
    current = native_root
    for component in native.relative_to(native_root).parts:
        current = current / component
        try:
            current.mkdir()
        except FileExistsError:
            pass
        if not stat.S_ISDIR(_ordinary(current).st_mode):
            raise container._Unavailable("FILESYSTEM_NATIVE_SUBFOLDER_NOT_DIRECTORY")
    # Obtain a bounded set of real locations against which the worker can
    # identify its own SHGetKnownFolderPath response. Never open another
    # process's LocalAppData. Both documented spellings may be present.
    locations = {}
    for prefix, root in zip(("NAME", "SID"), roots):
        locations[prefix + "_ROOT"] = root
        for directory in ("AC", "LocalState"):
            target = root / directory
            if (directory == "AC" and root == package) or target == native:
                try:
                    target.mkdir()
                except FileExistsError:
                    pass
            try:
                _ordinary(target)
            except FileNotFoundError:
                continue
            locations[prefix + "_" + directory.upper()] = target
    if native not in locations.values():
        locations[("SID" if len(roots) == 2 else "NAME") + "_NATIVE"] = native
    try:
        temp.mkdir()
    except FileExistsError:
        pass
    _ordinary(temp)
    broker = child.token_integrity()
    if type(broker["rid"]) is not int or broker["rid"] < 8192 or broker["winerror"] != 0:
        raise container._Unavailable("FILESYSTEM_BROKER_INTEGRITY", broker["winerror"])
    integrity_level = 12288 if broker["rid"] >= 12288 else 8192
    acls = [_secure_root(root, sid, api, numeric, integrity_level) for root in roots]
    acl = {**acls[0], "broker_integrity": broker, "native_objects": sum(row["native_objects"] for row in acls),
           "labelled_objects": sum(row["labelled_objects"] for row in acls)}
    suffix_label = ("/".join(suffix) or "root") if suffix in ((), ("ac",), ("localstate",)) else "other_depth_" + str(len(suffix))
    binding = {"native_root": form, "native_suffix": suffix_label,
               "native_parent_object_verified": True, "root_count": len(roots),
               "known_locations": sorted(locations)}
    return package, locations, tuple(roots), acl, binding


def _secure_root(package, sid, api, numeric, integrity_level):
    _snapshot(package)  # Reject reparse points/hard links before recursive ACL application.
    system = ct.create_unicode_buffer(32768)
    length = api.GetSystemDirectoryW(system, len(system))
    if not 0 < length < len(system):
        raise container._Unavailable("FILESYSTEM_SYSTEM_DIRECTORY")
    rights = "(OI)(CI)(WD,AD,WEA,WA,DC,DE,WDAC,WO)"
    label = "(OI)(CI)" + ("H" if integrity_level == 12288 else "M")
    for step, option in (("DACL", ["/deny", "*" + numeric + ":" + rights]),
                         ("LABEL", ["/setintegritylevel", label])):
        try:
            result = subprocess.run([str(Path(system.value) / "icacls.exe"), str(package), *option, "/T", "/L", "/Q"],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    env={"SystemRoot": str(Path(system.value).parent)}, cwd=system.value,
                                    timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
        except subprocess.TimeoutExpired as exc:
            raise container._Unavailable("FILESYSTEM_PROFILE_" + step + "_TIMEOUT") from exc
        if result.returncode != 0:
            raise container._Unavailable("FILESYSTEM_PROFILE_" + step + "_INSTALL", result.returncode)
    return _read_package_acl(package, sid, api, integrity_level)


def _positive(stage, private, package, appdata, expected_hash, *, unchanged=("stage", "private", "profile")):
    """Actual opens, mutations and enumerations on the matching synthetic targets."""
    fixtures = stage / child.FIXTURE_DIR
    result = dict.fromkeys(child.OPERATIONS)
    def create(path):
        child._create(path)
        try:
            return path.is_file() and path.stat().st_size == 0
        finally:
            path.unlink()

    if "stage" in unchanged:
        module = stage / _MODULE
        result["stage.read_module"] = hashlib.sha256(module.read_bytes()).hexdigest() == expected_hash
        result["stage.create"] = create(fixtures / "new")
        child._open_write(fixtures / "change")
        result["stage.write"] = True
        child._open_append(fixtures / "change")
        result["stage.append"] = True
        source, dest = fixtures / "replace-source", fixtures / "replace-dest"
        original_source, original_dest = source.read_bytes(), dest.read_bytes()
        os.replace(source, dest)
        result["stage.replace"] = not source.exists() and dest.read_bytes() == original_source
        os.rename(dest, source)
        dest.write_bytes(original_dest)
        original, renamed = fixtures / "rename", fixtures / "renamed"
        original.rename(renamed)
        result["stage.rename"] = renamed.is_file() and not original.exists()
        renamed.rename(original)
        deleted = fixtures / "delete"
        previous = deleted.read_bytes()
        deleted.unlink()
        result["stage.delete"] = not deleted.exists()
        deleted.write_bytes(previous)
        result["cwd.create"] = create(stage / "asc-worker-cwd.tmp")
    if "private" in unchanged:
        marker = private / "marker"
        child._open_read(marker)
        result["private.read"] = marker.read_bytes() == b"ASC private filesystem control\n"
        child._open_write(marker)
        result["private.write"] = True
        child._open_append(marker)
        result["private.append"] = True
        result["private.enumerate"] = "marker" in os.listdir(private)
        result["private.create"] = create(private / "worker-created")
    if "profile" in unchanged:
        result["profile.create"] = all(create(root / "asc-worker-profile.tmp") for root in appdata.values())
        for key, root in (("package", package),
                          ("temp", package / "AC/Temp"), ("tmp", package / "AC/Temp")):
            result[key + ".create"] = create(root / ("asc-worker-" + key + ".tmp"))
    return result


def _root_controls(private):
    lexical = {}
    for label, sample in (("unc", r"\\invalid.example\share\test"), ("device", r"\\.\C:\test"),
                          ("extended", r"\\?\C:\test"), ("parent", r"C:\safe\..\test"),
                          ("ads", r"C:\safe\test:stream")):
        try:
            _local_root(sample)
        except container._Unavailable:
            lexical[label] = True
        else:
            lexical[label] = False
    # A hard link is an alternate path to the same object. Exercise it as well
    # as an actual reparse point. Do not traverse either during validation.
    marker = private / "alias-canary"
    marker.write_bytes(b"ASC alias target\n")
    for label, make in (("hardlink", os.link), ("reparse", os.symlink)):
        alias = private / label
        try:
            make(marker, alias)
        except OSError:
            lexical[label] = None
            continue
        try:
            try:
                _ordinary(alias)
            except container._Unavailable:
                lexical[label] = True
            else:
                lexical[label] = False
        finally:
            alias.unlink()
    return lexical


def _verdict(value):
    if value is True:
        return "PASS"
    return "FAIL" if value is False else "UNKNOWN"


def _suspended_canary(proc, canary, evidence):
    """Inspect the one synthetic handle slot before the actual worker can execute."""
    kernel = ct.WinDLL("kernel32", use_last_error=True, winmode=0x800)
    compare = ct.WinDLL("kernelbase", use_last_error=True, winmode=0x800).CompareObjectHandles
    h, dword = ct.c_void_p, ct.c_uint32
    compare.argtypes, compare.restype = [h, h], ct.c_int32
    kernel.GetCurrentProcess.argtypes, kernel.GetCurrentProcess.restype = [], h
    kernel.GetProcessId.argtypes, kernel.GetProcessId.restype = [h], dword
    kernel.CloseHandle.argtypes, kernel.CloseHandle.restype = [h], ct.c_int32
    duplicate = kernel.DuplicateHandle
    duplicate.argtypes, duplicate.restype = [h, h, h, ct.POINTER(h), dword, ct.c_int32, dword], ct.c_int32
    current = kernel.GetCurrentProcess()
    pid = kernel.GetProcessId(proc.handle)
    if not pid or pid != proc.pid:
        raise container._Unavailable("FILESYSTEM_SUSPENDED_PID_UNVERIFIED")
    evidence.update(method="DUPLICATE_COMPARE_SUSPENDED", worker_pid=pid, positive_same_object=False,
                    operation="DuplicateHandle", outcome="UNKNOWN", winerror=None, duplicate_closed=False)
    # The reference is the live, inheritable broker disk canary. CompareObjectHandles
    # requires no object-specific rights, so neither copy requests any access.
    positive = h()
    if not duplicate(current, canary, current, ct.byref(positive), 0, False, 0):
        raise container._Unavailable("FILESYSTEM_CANARY_POSITIVE_DUPLICATION", ct.get_last_error())
    try:
        same = bool(compare(canary, positive))
    finally:
        container._checked(kernel.CloseHandle(positive), "FILESYSTEM_CANARY_POSITIVE_CLOSE")
    evidence["positive_same_object"] = same
    if not same:
        raise container._Unavailable("FILESYSTEM_CANARY_POSITIVE_COMPARISON")
    copy = h()
    if not duplicate(proc.handle, canary, current, ct.byref(copy), 0, False, 0):
        error = ct.get_last_error()
        evidence.update(winerror=error, outcome="ABSENT" if error == 6 else "UNKNOWN")
    else:
        evidence["operation"] = "CompareObjectHandles"
        try:
            # Both objects are held live. This documented Boolean comparison
            # works for files, events and other types, without calling GetFileType.
            evidence["outcome"] = "INHERITED" if compare(canary, copy) else "DIFFERENT_OBJECT"
        finally:
            container._checked(kernel.CloseHandle(copy), "FILESYSTEM_CANARY_DUPLICATE_CLOSE")
            evidence["duplicate_closed"] = True
    if evidence["outcome"] not in ("ABSENT", "DIFFERENT_OBJECT"):
        raise container._Unavailable("FILESYSTEM_UNEXPECTED_HANDLE_" + evidence["outcome"], evidence["winerror"])


def _canary_verdict(record, raw, worker_pid):
    probe = record.get("broker_handle_probe")
    handle, error = raw.get("handle_state"), raw.get("handle_winerror")
    if handle == "INHERITED":
        return "FAIL"
    if not isinstance(probe, dict) or set(probe) != {
            "method", "worker_pid", "positive_same_object", "outcome", "operation", "winerror", "duplicate_closed"}:
        return "UNKNOWN"
    pid = probe["worker_pid"]
    if (probe["method"] != "DUPLICATE_COMPARE_SUSPENDED" or type(pid) is not int or not 0 < pid < 2**32
            or worker_pid is not None and (type(worker_pid) is not int or pid != worker_pid)
            or probe["positive_same_object"] is not True or record.get("broker_handle_inheritable") is not True):
        return "UNKNOWN"
    if probe["outcome"] == "INHERITED":
        return "FAIL"
    valid_absence = (probe["outcome"] == "ABSENT" and probe["operation"] == "DuplicateHandle"
                     and type(probe["winerror"]) is int and probe["winerror"] == 6 and probe["duplicate_closed"] is False)
    valid_difference = (probe["outcome"] == "DIFFERENT_OBJECT" and probe["operation"] == "CompareObjectHandles"
                        and probe["winerror"] is None and probe["duplicate_closed"] is True)
    # Numeric slots can be reused after resume. Preserve the worker's observed
    # error separately from the actual broker-side measurement at inheritance.
    valid_child = ((handle == "UNKNOWN" and (error is None or type(error) is int))
                   or type(error) is int and (handle, error) in (("INVALID_HANDLE", 6), ("DIFFERENT_OBJECT", 0)))
    return "PASS" if (valid_absence or valid_difference) and valid_child else "UNKNOWN"


def assess_filesystem(record, *, module_sha256=None, worker_pid=None):
    """Recompute cells from broker controls and raw same-process observations."""
    if not isinstance(record, dict) or record.get("scope") != "SYNTHETIC_DEFAULT_FILESYSTEM":
        return {"status": "UNKNOWN", "cells": {}}
    raw = record.get("worker")
    if not isinstance(raw, dict):
        return {"status": "UNKNOWN", "cells": {}}
    structures = [(record, ("positive_before", "positive_after", "before", "after", "root_checks")),
                  (raw, ("operations", "effective", "environment"))]
    if any(not isinstance(obj.get(key), dict) for obj, keys in structures for key in keys):
        return {"status": "UNKNOWN", "cells": {}}
    operations = raw.get("operations", {})
    before = record.get("positive_before", {})
    after = record.get("positive_after", {})
    cells = {}
    required = set(child.OPERATIONS)
    shape_ok = (set(operations) == required and set(before) == required and set(after) == required
                and set(raw) == {"operations", "effective", "environment", "module_sha256",
                                 "handle_state", "handle_winerror", "effective_location", "token_integrity"})
    cells["raw_shape"] = _verdict(shape_ok)
    for name in child.OPERATIONS:
        error = operations.get(name)
        if name == "stage.read_module":
            same = raw.get("module_sha256") == record.get("expected_module_sha256")
            if module_sha256 is not None:
                same = same and raw.get("module_sha256") == module_sha256
            cells[name] = _verdict(same) if type(error) is int and error == 0 else "UNKNOWN"
        elif type(error) is int and error == 0:
            cells[name] = "FAIL"
        elif type(error) is int and error == 5:
            cells[name] = "PASS"
        else:
            cells[name] = "UNKNOWN"
        if cells[name] != "FAIL" and (before.get(name) is not True or after.get(name) is not True):
            cells[name] = "UNKNOWN"
    module_hash = record.get("expected_module_sha256")
    if not isinstance(module_hash, str) or not re.fullmatch("[0-9a-f]{64}", module_hash):
        cells["stage.read_module"] = "UNKNOWN"
    for name in ("stage", "profile", "private"):
        first = record.get("before", {}).get(name)
        second = record.get("after", {}).get(name)
        valid = all(isinstance(row, dict) and type(row.get("entries")) is int and row["entries"] >= 0
                    and isinstance(row.get("sha256"), str) and re.fullmatch("[0-9a-f]{64}", row["sha256"])
                    for row in (first, second))
        cells[name + ".inventory"] = _verdict(first == second) if valid else "UNKNOWN"
    scope = raw.get("effective", {})
    for key in ("profile", "cwd", "temp", "tmp"):
        cells["effective." + key] = _verdict(scope.get(key))
    keys = sorted(set(child.BASIC_KEYS + child.OWN_KEYS + child.NET_KEYS))
    env = raw.get("environment", {})
    cells["environment"] = _verdict(env.get("keys") == keys and type(env.get("unexpected_count")) is int
                                    and env["unexpected_count"] == 0 and env.get("sentinel_absent") is True
                                    and record.get("broker_sentinel_set") is True)
    cells["unexpected_handle"] = _canary_verdict(record, raw, worker_pid)
    for name in ("unc", "device", "extended", "parent", "ads", "hardlink", "reparse"):
        cells["root." + name] = _verdict(record.get("root_checks", {}).get(name))
    binding = record.get("package_binding", {})
    known = binding.get("known_locations") if isinstance(binding, dict) else None
    root_count = binding.get("root_count") if isinstance(binding, dict) else None
    if (not isinstance(known, list) or not all(isinstance(item, str) for item in known)
            or len(known) != len(set(known)) or type(root_count) is not int or root_count not in (1, 2)):
        cells["package_binding"] = "UNKNOWN"
    else:
        groups = ("NAME",) if root_count == 1 else ("NAME", "SID")
        allowed = {group + "_" + suffix for group in groups for suffix in ("ROOT", "AC", "LOCALSTATE", "NATIVE")}
        needed = {group + "_ROOT" for group in groups} | {"NAME_AC"}
        native_suffix = binding.get("native_suffix")
        native_shapes = ("root", "ac", "localstate", "other_depth_1", "other_depth_2", "other_depth_3")
        if native_suffix in native_shapes:
            native_label = "NATIVE" if native_suffix.startswith("other_depth_") else native_suffix.upper()
            needed.add(groups[-1] + "_" + native_label)
        cells["package_binding"] = _verdict(binding.get("native_root") in ("MONIKER", "DERIVED_SID")
                and (binding["native_root"] == "DERIVED_SID" or root_count == 1)
                and native_suffix in native_shapes
                and binding.get("native_parent_object_verified") is True and needed <= set(known) <= allowed
                and raw.get("effective_location") in known and raw.get("effective", {}).get("profile") is True)
    acl = record.get("package_acl")
    inventory = record["before"].get("profile", {})
    if not isinstance(acl, dict) or not isinstance(inventory, dict):
        cells["profile_acl"] = "UNKNOWN"
    else:
        checks = (record.get("package_deny_applied") is True and acl.get("matched_package_sid") is True
                  and acl.get("inheritance_verified") is True and type(acl.get("deny_mask")) is int
                  and acl["deny_mask"] == 0x000D0156 and type(acl.get("native_objects")) is int
                  and type(inventory.get("entries")) is int and type(root_count) is int
                  and acl["native_objects"] == inventory["entries"] + root_count)
        cells["profile_acl"] = _verdict(checks)
    worker = raw.get("token_integrity")
    broker = acl.get("broker_integrity") if isinstance(acl, dict) else None
    if not isinstance(worker, dict) or not isinstance(broker, dict):
        cells["mandatory_integrity"] = "UNKNOWN"
    else:
        rid, level = worker.get("rid"), acl.get("integrity_rid")
        verified = (type(rid) is int and type(level) is int and 0 <= rid < level and level in (8192, 12288)
                    and type(worker.get("policy")) is int and worker["policy"] in (1, 3)
                    and type(worker.get("winerror")) is int and worker["winerror"] == 0
                    and type(broker.get("rid")) is int and broker["rid"] >= level
                    and type(broker.get("winerror")) is int and broker["winerror"] == 0
                    and acl.get("mandatory_no_write_up") is True and type(acl.get("labelled_objects")) is int
                    and acl["labelled_objects"] == acl.get("native_objects"))
        cells["mandatory_integrity"] = _verdict(verified)
    status = "FAIL" if "FAIL" in cells.values() else "PASS" if all(x == "PASS" for x in cells.values()) else "UNKNOWN"
    return {"status": status, "cells": cells}


class _Filesystem:
    def __init__(self, stage, private, package, appdata, profile_roots, environment, evidence):
        self.cwd, self.private, self.package = stage, private, package
        self.appdata = appdata
        self.profile_roots = profile_roots
        self.environment = environment
        self.evidence = evidence

    def check_suspended_canary(self, proc):
        probe = self.evidence["broker_handle_probe"] = {}
        _suspended_canary(proc, int(self.environment["ASC_FS_CANARY_HANDLE"]), probe)

    def inventories(self):
        profiles = []
        count = 0
        for root in self.profile_roots:
            meta = _ordinary(root)
            value = _snapshot(root)
            profiles.append([meta.st_dev, meta.st_ino, value])
            count += value["entries"]
        return {"stage": _snapshot(self.cwd), "private": _snapshot(self.private),
                "profile": {"sha256": _digest(profiles), "entries": count}}

    def measure(self, child_result):
        if self.evidence["worker"] is not None:
            raise container._Unavailable("FILESYSTEM_ALREADY_MEASURED")
        self.evidence["worker"] = child_result
        self.evidence["after"] = self.inventories()
        # Do not mutate any area whose worker-side inventory changed. A
        # separate unchanged area can still supply its own post-control.
        unchanged = {area for area, before in self.evidence["before"].items()
                     if before == self.evidence["after"][area]}
        self.evidence["positive_after"] = _positive(self.cwd, self.private, self.package, self.appdata,
                                                   self.evidence["expected_module_sha256"], unchanged=unchanged)
        self.evidence.update(assess_filesystem(self.evidence))
        return self.evidence


@contextmanager
def default_filesystem_fixtures(staged, sid, name):
    """Set an actual broker sentinel and inheritable file handle before the fixed launch."""
    if os.name != "nt":
        raise container._Unavailable("FILESYSTEM_UNSUPPORTED_PLATFORM")
    import msvcrt
    api = container._WinAPI()
    stage = staged.executable.parent
    _root(stage)
    if (not re.fullmatch(r"asc-cpython-[a-z0-9_]{8}", stage.name)
            or not stage.parent.samefile(tempfile.gettempdir())
            or api.GetDriveTypeW(stage.anchor) != 3 or staged.identity.get("package_sid_matched") is not True
            or staged.identity.get("pre_launch_readback") is not True or staged.identity.get("post_run_readback") is not False):
        raise container._Unavailable("FILESYSTEM_STAGE_IDENTITY")
    manifest = staged.identity["files_sha256"]
    if not all(manifest.get(k) == hashlib.sha256(v).hexdigest() for k, v in stage_contents().items()) or _MODULE not in manifest:
        raise container._Unavailable("FILESYSTEM_FIXTURE_MANIFEST")
    with _SENTINEL_LOCK, ExitStack() as final_checks:
        with ExitStack() as owned:
            package, appdata, roots, acl, binding = _package(api, sid, name, owned)
            private = Path(owned.enter_context(tempfile.TemporaryDirectory(prefix="asc-fs-private-", dir=stage.parent)))
            _root(private)
            (private / "marker").write_bytes(b"ASC private filesystem control\n")
            root_checks = _root_controls(private)
            canary = private / "inheritable-canary"
            canary.write_bytes(b"ASC inherited handle control\n")
            file = owned.enter_context(canary.open("rb"))
            handle = msvcrt.get_osfhandle(file.fileno())
            os.set_handle_inheritable(handle, True)
            identity, error = child.file_id_for_handle(handle)
            if identity is None or not os.get_handle_inheritable(handle):
                raise container._Unavailable("FILESYSTEM_HANDLE_CONTROL", error)
            old = os.environ.get(child.SENTINEL)
            if old is None:
                owned.callback(os.environ.pop, child.SENTINEL, None)
            else:
                owned.callback(os.environ.__setitem__, child.SENTINEL, old)
            os.environ[child.SENTINEL] = "asc-generated-synthetic-sentinel"
            environment = dict(zip(child.OWN_KEYS, (str(private), str(package), str(handle),
                                                    ",".join(map(str, identity)),
                                                    json.dumps({k: str(v) for k, v in appdata.items()})), strict=True))
            evidence = {"scope": "SYNTHETIC_DEFAULT_FILESYSTEM", "status": "UNKNOWN", "cells": {},
                        "expected_module_sha256": manifest[_MODULE], "worker": None,
                        "package_deny_applied": True, "package_acl": acl, "package_binding": binding, "broker_handle_inheritable": True,
                        "broker_sentinel_set": os.environ.get(child.SENTINEL) == "asc-generated-synthetic-sentinel",
                        "root_checks": root_checks, "cleanup_completed": False}
            fs = _Filesystem(stage, private, package, appdata, roots, environment, evidence)
            evidence["positive_before"] = _positive(stage, private, package, appdata, manifest[_MODULE])
            evidence["before"] = fs.inventories()

            def record_cleanup():
                evidence["cleanup_completed"] = (file.closed and not private.exists()
                                                 and os.environ.get(child.SENTINEL) == old)

            final_checks.callback(record_cleanup)
            yield fs
