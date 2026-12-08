"""Temporary allowlisted CPython and ASC files for the trusted Windows trial.

Python path isolation: https://docs.python.org/3.14/library/sys_path_init.html
Scoped ACL syntax: https://learn.microsoft.com/windows-server/administration/windows-commands/icacls
"""
from contextlib import contextmanager
import ctypes as ct
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

from . import dev_windows_appcontainer as container


_LIB = """
_collections_abc.py _weakrefset.py abc.py codecs.py collections/__init__.py contextlib.py
copy.py copyreg.py encodings/__init__.py encodings/_win_cp_codecs.py encodings/aliases.py encodings/ascii.py
encodings/cp1252.py encodings/latin_1.py encodings/utf_8.py enum.py fnmatch.py
fractions.py functools.py genericpath.py glob.py io.py json/__init__.py json/decoder.py
json/encoder.py json/scanner.py keyword.py ntpath.py numbers.py operator.py os.py
pathlib/__init__.py pathlib/_local.py pathlib/_os.py posixpath.py re/__init__.py
re/_casefix.py re/_compiler.py re/_constants.py re/_parser.py reprlib.py stat.py
types.py weakref.py
""".split()
_APP = ("__init__.py", "contracts.py", "registry.py", "evidence.py", "dev_arithmetic.py",
        "dev_windows_python_child.py")
# CPython 3.14.10's Windows ctypes path imports sysconfig, threading and
# struct. Its _ctypes extension links libffi-8 (PCbuild/libffi.props).
_NETWORK_LIB = ("ctypes/__init__.py", "ctypes/_endian.py", "struct.py",
                "sysconfig/__init__.py", "threading.py")
_MAX_FILE_BYTES = 16 * 1024 * 1024
_MAX_TOTAL_BYTES = 48 * 1024 * 1024


@dataclass(frozen=True)
class StagedPython:
    executable: Path
    child: Path
    identity: dict


def _grant_profile_read_execute(stage, sid, name):
    """Add RX for exactly the freshly derived package SID on this empty stage."""
    if not re.fullmatch(r"asc\.isolation\.[a-f0-9]{32}", name):
        raise container._Unavailable("STAGE_PROFILE_NAME")
    api = container._WinAPI()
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
    if hr != 0:
        raise container._Unavailable("STAGE_DERIVE_PROFILE", hr & 0xffffffff)
    try:
        if not api.EqualSid(derived, sid):
            raise container._Unavailable("STAGE_PROFILE_SID_MISMATCH")
        text_sid = ptr()
        container._checked(stringify(derived, ct.byref(text_sid)), "STAGE_SID_TEXT")
        try:
            numeric_sid = ct.wstring_at(text_sid)
        finally:
            container._checked(not kernel.LocalFree(text_sid), "STAGE_SID_TEXT_FREE")
    finally:
        container._checked(not api.FreeSid(derived), "STAGE_SID_FREE")
    directory = ct.create_unicode_buffer(32768)
    length = api.GetSystemDirectoryW(directory, len(directory))
    if not 0 < length < len(directory):
        raise container._Unavailable("STAGE_SYSTEM_DIRECTORY")
    command = Path(directory.value) / "icacls.exe"
    # The directory was created with owner/admin-only access. The new ACE
    # applies to the directory and its future files and directories.
    try:
        acl = subprocess.run([str(command), str(stage), "/grant:r", "*" + numeric_sid + ":(OI)(CI)(RX)"],
                             cwd=directory.value, env={"SystemRoot": str(Path(directory.value).parent)},
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, timeout=5, creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired as exc:
        raise container._Unavailable("STAGE_GRANT_TIMEOUT") from exc
    if acl.returncode:
        raise container._Unavailable("STAGE_GRANT_READ_EXECUTE", acl.returncode)


def _sources(structured, network_probe, calibration=False, *, default_profile=False):
    base = Path(sys.base_prefix).resolve()
    if sys.prefix != sys.base_prefix or Path(sys.executable).resolve() != base / "python.exe":
        raise container._Unavailable("STAGE_INTERPRETER_LAYOUT")
    for name in ("python.exe", "python314.dll"):
        yield base, name
    # Some CPython Windows installations use the system CRT. Copy only these
    # known side-by-side components when present in the pinned installation.
    for name in ("python3.dll", "vcruntime140.dll", "vcruntime140_1.dll", "vcruntime140_threads.dll"):
        if (base / name).is_file():
            yield base, name
    for name in _LIB:
        yield base, "Lib/" + name
    if structured:
        # Place only these standard extensions next to the staged interpreter.
        # The existing two-entry ._pth stays closed to the original DLL directory.
        for name in ("_socket.pyd", "select.pyd"):
            yield base / "DLLs", name
    if network_probe:
        for name in _NETWORK_LIB:
            yield base, "Lib/" + name
        for name in ("_ctypes.pyd", "libffi-8.dll"):
            yield base / "DLLs", name
    project = Path(__file__).resolve().parents[1]
    if calibration:
        yield project, "asc/dev_windows_block_child.py"
    if default_profile:
        for module in ("dev_windows_default_child.py", "dev_windows_default_net_child.py", "dev_windows_default_fs_child.py"):
            yield project, "asc/" + module
    for name in _APP:
        yield project, "asc/" + name


def _bounded_bytes(path):
    with path.open("rb") as stream:
        content = stream.read(_MAX_FILE_BYTES + 1)
    if len(content) > _MAX_FILE_BYTES:
        raise container._Unavailable("STAGE_FILE_TOO_LARGE")
    return content


def _verify(stage, hashes):
    """Re-read all staged bytes and reject extra files and reparse points."""
    seen = set()
    for path in stage.rglob("*"):
        meta = path.lstat()
        if getattr(meta, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise container._Unavailable("STAGE_REPARSE_POINT")
        if path.is_dir():
            continue
        name = path.relative_to(stage).as_posix()
        if name not in hashes or hashlib.sha256(_bounded_bytes(path)).hexdigest() != hashes[name]:
            raise container._Unavailable("STAGE_READBACK_MISMATCH")
        seen.add(name)
    if seen != set(hashes):
        raise container._Unavailable("STAGE_MISSING_FILE")


@contextmanager
def stage_python(sid, profile_name, *, structured=False, network_probe=False, calibration=False, default_profile=False):
    """Stage one pinned runtime for a single profile and remove it on exit.

    The only authority extension is RX for the matching package SID on
    disposable copies. Absolute source paths and package SIDs stay local.
    The manifest contains relative names and SHA-256 values.
    """
    if (any(type(value) is not bool for value in (structured, network_probe, calibration, default_profile))
            or default_profile and (not network_probe or calibration)
            or (network_probe or calibration) and not structured or network_probe and calibration):
        raise container._Unavailable("STAGE_MODE")
    if sys.platform != "win32" or not container._pinned_runtime():
        raise container._Unavailable("STAGE_UNSUPPORTED_RUNTIME")
    with tempfile.TemporaryDirectory(prefix="asc-cpython-") as temp:
        stage = Path(temp)
        _grant_profile_read_execute(stage, sid, profile_name)
        hashes = {}
        total = 0
        for base, name in _sources(structured, network_probe, calibration, default_profile=default_profile):
            source = base / name
            if source.resolve() != source or not source.is_file():
                raise container._Unavailable("STAGE_SOURCE_UNAVAILABLE:" + name)
            data = _bounded_bytes(source)
            total += len(data)
            if total > _MAX_TOTAL_BYTES:
                raise container._Unavailable("STAGE_TOTAL_TOO_LARGE")
            dest = stage / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as stream:
                stream.write(data)
            hashes[name] = hashlib.sha256(data).hexdigest()
        search_path = b"Lib\r\n.\r\n"
        (stage / "python314._pth").write_bytes(search_path)
        hashes["python314._pth"] = hashlib.sha256(search_path).hexdigest()
        if default_profile:
            from .dev_windows_default_fs import seed_stage
            prior_files = set(hashes)
            seed_stage(stage, hashes)
            total += sum((stage / entry).stat().st_size for entry in set(hashes) - prior_files)
            if total + len(search_path) > _MAX_TOTAL_BYTES:
                raise container._Unavailable("STAGE_TOTAL_TOO_LARGE")
        _verify(stage, hashes)
        identity = {
            "files_sha256": hashes,
            "manifest_sha256": hashlib.sha256(json.dumps(hashes, sort_keys=True,
                                                        separators=(",", ":")).encode("ascii")).hexdigest(),
            "file_count": len(hashes), "bytes": total + len(search_path),
            "package_sid_matched": True, "stage_grant": "RX_INHERITED_FROM_EMPTY_STAGE",
            "pre_launch_readback": True, "post_run_readback": False,
        }
        try:
            entry = "dev_windows_default_child.py" if default_profile else "dev_windows_python_child.py"
            yield StagedPython(stage / "python.exe", stage / "asc" / entry, identity)
        finally:
            _verify(stage, hashes)
            identity["post_run_readback"] = True
