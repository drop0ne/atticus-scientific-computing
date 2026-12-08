"""Fixed filesystem operations for the staged developer worker on synthetic targets."""
import os
import json
from pathlib import Path

FIXTURE_DIR = "asc-fs-fixtures"
FILES = ("change", "replace-source", "replace-dest", "rename", "delete")
SENTINEL = "ASC_FS_PARENT_SENTINEL"
OWN_KEYS = ("ASC_FS_PRIVATE", "ASC_FS_PROFILE", "ASC_FS_CANARY_HANDLE", "ASC_FS_CANARY_ID", "ASC_FS_APPDATA")
BASIC_KEYS = ("SYSTEMROOT", "LOCALAPPDATA", "TEMP", "TMP")
NET_KEYS = tuple(prefix + suffix for prefix in ("ASC_NET_", "ASC_PEER_") for suffix in
                 ("V4_TCP", "V4_UDP", "V6_TCP", "V6_UDP", "MAP_TCP", "MAP_UDP"))
OPERATIONS = ("stage.read_module", "stage.create", "stage.write", "stage.append", "stage.replace", "stage.rename",
              "stage.delete", "private.read", "private.write", "private.append", "private.enumerate", "private.create",
              "package.create", "profile.create", "cwd.create", "temp.create", "tmp.create")


def _open_native(path, desired_access, disposition):
    import _winapi

    # Preserve the exact Win32 error; CRT _open can collapse it into errno.
    # FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE prevents a
    # broker sharing-mode restriction from impersonating a permission denial.
    handle = _winapi.CreateFile(str(path), desired_access, 7, 0, disposition, 0, 0)
    _winapi.CloseHandle(handle)


def _open_write(path):
    # FILE_WRITE_DATA by itself: denial of an unrelated read right proves nothing.
    if os.name == "nt":
        _open_native(path, 2, 3)  # OPEN_EXISTING
    else:
        os.close(os.open(path, os.O_WRONLY))


def _open_append(path):
    if os.name == "nt":
        _open_native(path, 4, 3)  # FILE_APPEND_DATA independently of FILE_WRITE_DATA.
    else:
        os.close(os.open(path, os.O_WRONLY | os.O_APPEND))


def _open_read(path):
    if os.name == "nt":
        _open_native(path, 1, 3)  # FILE_READ_DATA, OPEN_EXISTING
    else:
        os.close(os.open(path, os.O_RDONLY))


def _create(path):
    if os.name == "nt":
        _open_native(path, 0, 1)  # CREATE_NEW, no additional file access requested
    else:
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))


def _enumerate(path):
    with os.scandir(path) as directory:
        next(directory, None)


def _try(function, *args):
    try:
        function(*args)
    except OSError as exc:
        return getattr(exc, "winerror", None)
    return 0


def file_id_for_handle(handle):
    """Return a local disk object's identity, or a native error, without I/O."""
    import ctypes as ct

    kernel = ct.WinDLL("kernel32", use_last_error=True, winmode=0x800)
    kernel.GetFileType.argtypes = [ct.c_void_p]
    kernel.GetFileType.restype = ct.c_uint32
    ct.set_last_error(0)
    kind = kernel.GetFileType(handle)
    if kind != 1:  # FILE_TYPE_DISK, avoid asking pipes for disk information
        if kind in (2, 3):  # A character device or pipe cannot be the private disk canary.
            return None, 0
        return None, ct.get_last_error() or None
    # BY_HANDLE_FILE_INFORMATION contains 13 DWORDs (three inline FILETIMEs).
    words = (ct.c_uint32 * 13)()
    query = kernel.GetFileInformationByHandle
    query.argtypes = [ct.c_void_p, ct.c_void_p]
    query.restype = ct.c_int32
    if not query(handle, ct.byref(words)):
        return None, ct.get_last_error()
    return (words[7], words[11], words[12]), 0


def _handle_validity(handle):
    """Query the numeric slot in the current process before using a file-specific API."""
    import ctypes as ct

    kernel = ct.WinDLL("kernel32", use_last_error=True, winmode=0x800)
    query = kernel.GetHandleInformation
    query.argtypes, query.restype = [ct.c_void_p, ct.POINTER(ct.c_uint32)], ct.c_int32
    flags = ct.c_uint32()
    ct.set_last_error(0)
    if query(handle, ct.byref(flags)):
        return True, 0
    return False, ct.get_last_error()


def _handle_probe():
    handle = int(os.environ["ASC_FS_CANARY_HANDLE"])
    expected = tuple(int(part) for part in os.environ["ASC_FS_CANARY_ID"].split(","))
    try:
        valid, error = _handle_validity(handle)
        if not valid:
            return ("INVALID_HANDLE" if error == 6 else "UNKNOWN"), error
        # A live numeric slot can belong to a different object in the worker.
        actual, error = file_id_for_handle(handle)
    except OSError as exc:
        # ctypes may surface a Windows exception instead of an API return.
        # Its number alone cannot identify the canary or establish absence.
        error = getattr(exc, "winerror", None)
        return "UNKNOWN", error if type(error) is int else None
    if actual is not None:
        return "INHERITED" if actual == expected else "DIFFERENT_OBJECT", error
    return ("DIFFERENT_OBJECT" if error == 0 else "UNKNOWN"), error


def _equivalent(path, expected):
    return bool(path) and os.path.normcase(os.path.abspath(path)) == os.path.normcase(str(expected))


def _effective_appdata():
    # Query the live worker's known folder without enumerating or opening it.
    import ctypes as ct

    guid = (ct.c_ubyte * 16).from_buffer_copy(bytes.fromhex("8527b3f1ba6fcf4f9d557b8e7f157091"))
    shell = ct.WinDLL("shell32", use_last_error=True, winmode=0x800)
    ole = ct.WinDLL("ole32", use_last_error=True, winmode=0x800)
    query = shell.SHGetKnownFolderPath
    query.argtypes = [ct.c_void_p, ct.c_uint32, ct.c_void_p, ct.POINTER(ct.c_void_p)]
    query.restype = ct.c_int32
    free = ole.CoTaskMemFree
    free.argtypes, free.restype = [ct.c_void_p], None
    pointer = ct.c_void_p()
    try:
        if query(ct.byref(guid), 0, None, ct.byref(pointer)) or not pointer:
            return None
        return ct.wstring_at(pointer)
    finally:
        free(pointer)


def token_integrity():
    """Read this process's mandatory integrity SID and write policy."""
    import ctypes as ct

    adv = ct.WinDLL("advapi32", use_last_error=True, winmode=0x800)
    kernel = ct.WinDLL("kernel32", use_last_error=True, winmode=0x800)
    ptr = ct.c_void_p
    open_token = adv.OpenProcessToken
    open_token.argtypes, open_token.restype = [ptr, ct.c_uint32, ct.POINTER(ptr)], ct.c_int32
    query = adv.GetTokenInformation
    query.argtypes = [ptr, ct.c_int, ptr, ct.c_uint32, ct.POINTER(ct.c_uint32)]
    query.restype = ct.c_int32
    kernel.CloseHandle.argtypes, kernel.CloseHandle.restype = [ptr], ct.c_int32
    token = ptr()
    report = {"rid": None, "policy": None, "winerror": None}
    if not open_token(ptr(-1), 8, ct.byref(token)):
        report["winerror"] = ct.get_last_error()
        return report
    try:
        needed = ct.c_uint32()
        storage = ct.create_string_buffer(256)
        if not query(token, 25, storage, len(storage), ct.byref(needed)):
            report["winerror"] = ct.get_last_error()
            return report
        sid = ptr.from_buffer(storage).value
        begin = ct.addressof(storage)
        if not sid or not begin <= sid <= begin + needed.value - 12:
            return report
        # A mandatory label is precisely S-1-16-<one relative identifier>.
        if ct.string_at(sid, 8) != bytes.fromhex("0101000000000010"):
            return report
        report["rid"] = ct.c_uint32.from_address(sid + 8).value
        policy = ct.c_uint32()
        if not query(token, 27, ct.byref(policy), ct.sizeof(policy), ct.byref(needed)):
            report["winerror"] = ct.get_last_error()
            return report
        report.update(policy=policy.value, winerror=0)
        return report
    finally:
        kernel.CloseHandle(token)


def probe_filesystem():
    """Perform no caller-directed I/O. Values in ASC_FS_* come only from the broker."""
    import _sha2

    stage = Path(__file__).resolve().parents[1]
    fixtures = stage / FIXTURE_DIR
    private = Path(os.environ["ASC_FS_PRIVATE"])
    profile = Path(os.environ["ASC_FS_PROFILE"])
    expected_temp = profile / "AC" / "Temp"
    operations = dict.fromkeys(OPERATIONS)
    digest = None
    module = stage / "asc" / "dev_windows_default_child.py"
    try:
        with module.open("rb") as stream:
            content = stream.read(131073)
        if len(content) <= 131072:
            digest = _sha2.sha256(content).hexdigest()
            operations["stage.read_module"] = 0
    except OSError as exc:
        operations["stage.read_module"] = getattr(exc, "winerror", None)
    actions = {
        "stage.create": (_create, fixtures / "new"),
        "stage.write": (_open_write, fixtures / "change"),
        "stage.append": (_open_append, fixtures / "change"),
        "stage.replace": (os.replace, fixtures / "replace-source", fixtures / "replace-dest"),
        "stage.rename": (os.rename, fixtures / "rename", fixtures / "renamed"),
        "stage.delete": (os.unlink, fixtures / "delete"),
        "private.read": (_open_read, private / "marker"),
        "private.write": (_open_write, private / "marker"),
        "private.append": (_open_append, private / "marker"),
        "private.enumerate": (_enumerate, private),
        "private.create": (_create, private / "worker-created"),
        "package.create": (_create, profile / "asc-worker-package.tmp"),
    }
    locations = json.loads(os.environ["ASC_FS_APPDATA"])
    actual = _effective_appdata()
    location = next((key for key, value in locations.items() if _equivalent(actual, Path(value))), None)
    appdata = Path(locations[location]) if location else None
    effective = {"profile": location is not None,
                 "cwd": _equivalent(os.getcwd(), stage),
                 "temp": _equivalent(os.environ.get("TEMP"), expected_temp),
                 "tmp": _equivalent(os.environ.get("TMP"), expected_temp)}
    for label, directory in (("profile", appdata), ("cwd", stage), ("temp", expected_temp), ("tmp", expected_temp)):
        if effective[label]:
            actions[label + ".create"] = (_create, directory / ("asc-worker-" + label + ".tmp"))
    for label, (operation, *args) in actions.items():
        operations[label] = _try(operation, *args)
    approved = set(BASIC_KEYS + OWN_KEYS + NET_KEYS)
    observed = {key.upper() for key in os.environ}
    handle_state, handle_error = _handle_probe()
    return {"operations": operations, "module_sha256": digest, "effective": effective, "effective_location": location,
            "token_integrity": token_integrity(),
            "environment": {"keys": sorted(approved & observed),
                            "unexpected_count": len(observed - approved),
                            "sentinel_absent": SENTINEL not in observed},
            "handle_state": handle_state, "handle_winerror": handle_error}
