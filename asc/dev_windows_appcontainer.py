"""Fixed Windows AppContainer experiment for synthetic data on IPv4 loopback.

Microsoft Learn: https://learn.microsoft.com/windows/win32/secauthz/implementing-an-appcontainer
https://learn.microsoft.com/windows/win32/api/securitybaseapi/nf-securitybaseapi-gettokeninformation
https://learn.microsoft.com/windows/win32/api/userenv/nf-userenv-deleteappcontainerprofile
https://learn.microsoft.com/windows/win32/api/shlobj_core/nf-shlobj_core-shgetknownfolderpath
https://learn.microsoft.com/windows/win32/api/netfw/nf-netfw-networkisolationgetappcontainerconfig
"""
import ctypes as C
from ctypes import wintypes as W
from contextlib import ExitStack, contextmanager, nullcontext
import json
from pathlib import Path
import platform
import select
import socket
import subprocess
import sys
import sysconfig
import tempfile
import uuid


# This fixed script reads one synthetic byte, connects to the trial's local
# listener, and exits. Only data (a generated path and port) enter through the
# environment. Unexpected errors, including connection refusal, stay distinct
# from explicit ACCESS_DENIED and WSAEACCES observations.
_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$f = 0; $n = 65533
try {
    $data = [IO.File]::ReadAllBytes($env:ASC_MARKER)
    if (($data.Length -eq 1) -and ($data[0] -eq 42)) { $f = 1 }
} catch {
    $cause = $_.Exception.GetBaseException()
    if (($cause -is [UnauthorizedAccessException]) -and
        (($cause.HResult -band 65535) -eq 5)) { $f = 2 }
}
$client = $null
try {
    $client = [Net.Sockets.TcpClient]::new([Net.Sockets.AddressFamily]::InterNetwork)
    $connect = $client.BeginConnect([Net.IPAddress]::Loopback, [int]$env:ASC_PORT, $null, $null)
    if ($connect.AsyncWaitHandle.WaitOne(5000)) {
        $client.EndConnect($connect)
        $n = 0
    } else {
        $n = 65534
    }
} catch {
    $cause = $_.Exception.GetBaseException()
    if (($cause -is [Net.Sockets.SocketException]) -and
        ($cause.NativeErrorCode -gt 0) -and ($cause.NativeErrorCode -lt 65533)) {
        $n = $cause.NativeErrorCode
    }
} finally {
    if ($null -ne $client) { $client.Close() }
}
exit (0x41000000 + 65536*$f + $n)
"""


class _Unavailable(Exception):
    """One named diagnostic prerequisite failed."""

    def __init__(self, step, error=None):
        super().__init__(step)
        self.step = step
        self.error = error


class _Startup(C.Structure):
    _fields_ = [
        ("cb", W.DWORD), ("reserved", W.LPWSTR), ("desktop", W.LPWSTR), ("title", W.LPWSTR),
        ("x", W.DWORD), ("y", W.DWORD), ("width", W.DWORD), ("height", W.DWORD),
        ("chars_x", W.DWORD), ("chars_y", W.DWORD), ("fill", W.DWORD), ("flags", W.DWORD),
        ("show", W.WORD), ("reserved_len", W.WORD), ("reserved_data", C.c_void_p),
        ("stdin", W.HANDLE), ("stdout", W.HANDLE), ("stderr", W.HANDLE),
    ]


class _StartupEx(C.Structure):
    _fields_ = [("basic", _Startup), ("attributes", C.c_void_p)]


class _Process(C.Structure):
    _fields_ = [("handle", W.HANDLE), ("thread", W.HANDLE), ("pid", W.DWORD), ("tid", W.DWORD)]


class _Capabilities(C.Structure):
    _fields_ = [("sid", C.c_void_p), ("capabilities", C.c_void_p),
                ("count", W.DWORD), ("reserved", W.DWORD)]


class _SidAndAttributes(C.Structure):
    _fields_ = [("sid", C.c_void_p), ("attributes", W.DWORD)]


class _WinAPI:
    """Declare the small subset of Win32 calls needed by the experiment."""

    def __init__(self):
        k32 = C.WinDLL("kernel32", use_last_error=True, winmode=0x800)
        adv = C.WinDLL("advapi32", use_last_error=True, winmode=0x800)
        userenv = C.WinDLL("userenv", use_last_error=True, winmode=0x800)
        shell = C.WinDLL("shell32", use_last_error=True, winmode=0x800)
        ole = C.WinDLL("ole32", use_last_error=True, winmode=0x800)
        ptr, dword, handle, boolean = C.c_void_p, W.DWORD, W.HANDLE, W.BOOL
        pdword, pptr = C.POINTER(dword), C.POINTER(ptr)
        declarations = [
            (shell, "SHGetKnownFolderPath", C.c_long, [ptr, dword, handle, pptr]),
            (ole, "CoTaskMemFree", None, [ptr]),
            (k32, "GetProcessHeap", handle, []),
            (k32, "HeapFree", boolean, [handle, dword, ptr]),
            (k32, "GetDriveTypeW", W.UINT, [W.LPCWSTR]),
            (k32, "GetSystemDirectoryW", W.UINT, [W.LPWSTR, W.UINT]),
            (k32, "InitializeProcThreadAttributeList", boolean, [ptr, dword, dword, C.POINTER(C.c_size_t)]),
            (k32, "UpdateProcThreadAttribute", boolean, [ptr, dword, C.c_size_t, ptr, C.c_size_t, ptr, ptr]),
            (k32, "DeleteProcThreadAttributeList", None, [ptr]),
            (k32, "CreateProcessW", boolean, [W.LPCWSTR, W.LPWSTR, ptr, ptr, boolean, dword, ptr,
                                                W.LPCWSTR, C.POINTER(_StartupEx), C.POINTER(_Process)]),
            (k32, "ResumeThread", dword, [handle]),
            (k32, "WaitForSingleObject", dword, [handle, dword]),
            (k32, "TerminateProcess", boolean, [handle, W.UINT]),
            (k32, "GetExitCodeProcess", boolean, [handle, pdword]),
            (k32, "CloseHandle", boolean, [handle]),
            (adv, "OpenProcessToken", boolean, [handle, dword, C.POINTER(handle)]),
            (adv, "GetTokenInformation", boolean, [handle, C.c_int, ptr, dword, pdword]),
            (adv, "EqualSid", boolean, [ptr, ptr]),
            (adv, "FreeSid", ptr, [ptr]),
            (userenv, "CreateAppContainerProfile", C.c_long,
             [W.LPCWSTR, W.LPCWSTR, W.LPCWSTR, ptr, dword, pptr]),
            (userenv, "DeleteAppContainerProfile", C.c_long, [W.LPCWSTR]),
        ]
        for dll, name, result, arguments in declarations:
            fn = getattr(dll, name)
            fn.restype, fn.argtypes = result, arguments
            setattr(self, name, fn)


def _checked(ok, step):
    if not ok:
        raise _Unavailable(step, C.get_last_error())


def _token_observations(api, process, expected_sid):
    token = W.HANDLE()
    _checked(api.OpenProcessToken(process, 0x0008, C.byref(token)), "TOKEN_QUERY")
    try:
        def info(kind):
            size = W.DWORD()
            api.GetTokenInformation(token, kind, None, 0, C.byref(size))
            if C.get_last_error() != 122 or not 0 < size.value <= 65536:
                raise _Unavailable("TOKEN_INFORMATION_LENGTH", C.get_last_error())
            buf = C.create_string_buffer(size.value)
            _checked(api.GetTokenInformation(token, kind, buf, len(buf), C.byref(size)), "TOKEN_INFORMATION")
            return buf

        # TOKEN_INFORMATION_CLASS values from winnt.h.
        appcontainer = W.DWORD.from_buffer(info(29)).value
        capabilities = W.DWORD.from_buffer(info(30)).value
        package_info = info(31)
        actual_sid = C.c_void_p.from_buffer(package_info).value
        matches = bool(actual_sid and api.EqualSid(actual_sid, expected_sid))
        return {"is_appcontainer": appcontainer == 1, "package_sid_matches": matches,
                "capability_count": capabilities}
    finally:
        _checked(api.CloseHandle(token), "TOKEN_CLOSE")


def _delete_profile(api, name):
    result = api.DeleteAppContainerProfile(name)
    if result:
        result = api.DeleteAppContainerProfile(name)
    if result:
        raise _Unavailable("PROFILE_CLEANUP", result & 0xffffffff)


def _close(api, handle):
    _checked(api.CloseHandle(handle), "PROCESS_HANDLE_CLOSE")


def _free_sid(api, sid):
    _checked(not api.FreeSid(sid), "PACKAGE_SID_FREE")


def _loopback_policy(api, sid):
    """Read this package's exemption membership without retaining other identities."""
    try:
        dll = C.WinDLL("FirewallAPI", use_last_error=True, winmode=0x800)
        get_config = dll.NetworkIsolationGetAppContainerConfig
    except (OSError, AttributeError) as exc:
        return {"status": "UNAVAILABLE", "error": getattr(exc, "winerror", None)}
    rows = C.POINTER(_SidAndAttributes)()
    count = W.DWORD()
    get_config.argtypes = [C.POINTER(W.DWORD), C.POINTER(C.POINTER(_SidAndAttributes))]
    get_config.restype = W.DWORD
    heap = api.GetProcessHeap()
    _checked(heap, "EXEMPTION_PROCESS_HEAP")
    try:
        rc = get_config(C.byref(count), C.byref(rows))
        if rc or (count.value and not rows):
            return {"status": "UNAVAILABLE", "error": rc}
        matches = any(api.EqualSid(sid, rows[i].sid) for i in range(count.value))
        return {"status": "EXEMPT" if matches else "NOT_EXEMPT", "error": None}
    finally:
        if rows:
            freed = True
            for i in range(count.value):
                if rows[i].sid and not api.HeapFree(heap, 0, rows[i].sid):
                    freed = False
            if not api.HeapFree(heap, 0, rows) or not freed:
                raise _Unavailable("EXEMPTION_BUFFER_CLEANUP")


def _stop_process(api, handle):
    if api.WaitForSingleObject(handle, 0) != 0:
        _checked(api.TerminateProcess(handle, 125), "PROBE_TERMINATION")
        if api.WaitForSingleObject(handle, 5000) != 0:
            raise _Unavailable("PROBE_REAP")


# An isolated numerical diagnostic returns the actual small integer in its
# process exit code. Inputs, operation, and output range are fixed locally.
_GCD_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
try {
    $g = [bigint]::GreatestCommonDivisor([bigint]84, [bigint]30)
    if ($g -lt 0 -or $g -gt 127) { exit 78 }
    exit (0x47430000 + [int]$g)
} catch { exit 79 }
"""


def _fixed_command(system_directory, *, workload="isolation", staged=None, case=None):
    if workload in ("python", "transport"):
        cases = (("add", "multiply", "divide", "gcd") if workload == "python" else
                 ("structured", "structured-wait", "structured-flood", "structured-network",
                  "structured-default", "structured-default-wait", "structured-default-flood", "structured-default-memory",
                  "structured-default-at-limit", "structured-default-over-limit"))
        if staged is None or case not in cases:
            raise ValueError("unknown staged Python fixture")
        if case.startswith("structured-default") and staged.child.name != "dev_windows_default_child.py":
            raise ValueError("default mode requires its verified staged entry")
        return [str(staged.executable), "-I", "-S", "-B", "-X", "utf8", str(staged.child), case]
    scripts = {"isolation": _SCRIPT, "gcd": _GCD_SCRIPT}
    if workload not in scripts:
        raise ValueError("unknown fixed Windows diagnostic")
    program = system_directory / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if not program.is_file():
        raise _Unavailable("SYSTEM_PROBE_UNAVAILABLE")
    return [str(program), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", scripts[workload]]


def _launch_environment(api, base, profile_name):
    """Supply Windows' LocalAppData bootstrap input and dedicated profile temp paths."""
    # FOLDERID_LocalAppData, current user. The OS remaps LocalAppData for the
    # confined process. Never copy the broker's environment or report paths.
    guid = (C.c_ubyte * 16).from_buffer_copy(uuid.UUID("f1b32785-6fba-4fcf-9d55-7b8e7f157091").bytes_le)
    pointer = C.c_void_p()
    try:
        hr = api.SHGetKnownFolderPath(C.byref(guid), 0, None, C.byref(pointer))
        if hr or not pointer:
            raise _Unavailable("LOCAL_APP_DATA_KNOWN_FOLDER", hr & 0xffffffff)
        local = Path(C.wstring_at(pointer))
    finally:
        api.CoTaskMemFree(pointer)
    if not local.is_absolute() or len(local.drive) != 2 or api.GetDriveTypeW(local.anchor) != 3:
        raise _Unavailable("LOCAL_APP_DATA_NOT_ON_FIXED_DRIVE")
    temp = str(local / "Packages" / profile_name / "AC" / "Temp")
    return {**base, "LOCALAPPDATA": str(local), "TEMP": temp, "TMP": temp}


@contextmanager
def _temporary_profile(api):
    """Create a unique no-capability identity and release it after all children."""
    name = "asc.isolation." + uuid.uuid4().hex
    sid = C.c_void_p()
    with ExitStack() as owned:
        hr = api.CreateAppContainerProfile(name, "ASC synthetic trial", "Temporary developer probe",
                                           None, 0, C.byref(sid))
        if hr:
            raise _Unavailable("PROFILE_CREATE", hr & 0xffffffff)
        owned.callback(_free_sid, api, sid)
        owned.callback(_delete_profile, api, name)
        yield sid, name


def _run_restricted(api, env, cwd, observations, *, workload="isolation",
                    before_resume=None, wait_for_exit=None):
    """Run one fixed system diagnostic in its own disposable profile."""
    with _temporary_profile(api) as (sid, name):
        return _launch_confined(api, env, cwd, observations, sid, name, workload=workload,
                                before_resume=before_resume, wait_for_exit=wait_for_exit)


def _launch_confined(api, env, cwd, observations, sid, name, *, workload,
                     before_resume=None, wait_for_exit=None, staged=None, case=None, pipes=None, after_stop=None):
    """Launch a fixed workload suspended. Only structured transport receives pipes."""
    if (workload == "transport") != (pipes is not None):
        raise ValueError("invalid diagnostic handle configuration")
    attribute_count = 2 if pipes is not None else 1
    if workload in ("gcd", "python", "transport") and (before_resume is None or wait_for_exit is None):
        raise ValueError("combined arithmetic requires a verified job and resource measurements")
    with ExitStack() as owned:
        length = C.c_size_t()
        api.InitializeProcThreadAttributeList(None, attribute_count, 0, C.byref(length))
        if C.get_last_error() != 122 or not 0 < length.value <= 65536:
            raise _Unavailable("ATTRIBUTE_LENGTH", C.get_last_error())
        attrs = C.create_string_buffer(length.value)
        _checked(api.InitializeProcThreadAttributeList(attrs, attribute_count, 0, C.byref(length)), "ATTRIBUTE_INIT")
        owned.callback(api.DeleteProcThreadAttributeList, attrs)
        caps = _Capabilities(sid, None, 0, 0)
        _checked(api.UpdateProcThreadAttribute(attrs, 0, 0x00020009, C.byref(caps), C.sizeof(caps),
                                              None, None), "SECURITY_CAPABILITIES")
        startup = _StartupEx()
        startup.basic.cb = C.sizeof(startup)
        startup.attributes = C.cast(attrs, C.c_void_p)
        # EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT |
        # CREATE_SUSPENDED | CREATE_NO_WINDOW.
        flags = 0x00080000 | 0x400 | 0x4 | 0x08000000
        env = _launch_environment(api, env, name)
        keys = sorted(env, key=str.casefold)
        observations["bootstrap_environment_keys"] = keys
        block = C.create_unicode_buffer("\0".join(k + "=" + env[k] for k in keys) + "\0\0")
        command = _fixed_command(cwd, workload=workload, staged=staged, case=case)
        line = C.create_unicode_buffer(subprocess.list2cmdline(command))
        proc = _Process()
        with (pipes.child_handles() if pipes is not None else nullcontext(None)) as handles:
            if handles is not None:
                allowed = (W.HANDLE * 3)(*handles)
                _checked(api.UpdateProcThreadAttribute(attrs, 0, 0x00020002, allowed, C.sizeof(allowed),
                                                      None, None), "PIPE_HANDLE_LIST")
                startup.basic.flags = 0x100  # STARTF_USESTDHANDLES
                startup.basic.stdin, startup.basic.stdout, startup.basic.stderr = handles
            _checked(api.CreateProcessW(command[0], line, None, None, handles is not None, flags,
                                        block, str(cwd), C.byref(startup), C.byref(proc)), "PROCESS_CREATE")
            owned.callback(_close, api, proc.handle)
            owned.callback(_close, api, proc.thread)
            if after_stop is not None:
                owned.callback(after_stop, api, proc)
            owned.callback(_stop_process, api, proc.handle)
        observed = _token_observations(api, proc.handle, sid)
        observations["token"] = observed
        if observed != {"is_appcontainer": True, "package_sid_matches": True, "capability_count": 0}:
            raise _Unavailable("TOKEN_IDENTITY_MISMATCH")
        if workload in ("isolation", "transport"):
            observations["loopback_policy"] = _loopback_policy(api, sid)
        if before_resume is not None:
            before_resume(api, proc)
        _checked(api.ResumeThread(proc.thread) == 1, "PROBE_RESUME")
        if wait_for_exit is not None:
            wait_for_exit(api, proc)
        elif api.WaitForSingleObject(proc.handle, 15000) != 0:
            raise _Unavailable("PROBE_WAIT")
        code = W.DWORD()
        _checked(api.GetExitCodeProcess(proc.handle, C.byref(code)), "PROBE_EXIT_CODE")
        return code.value


def _decode_probe(code):
    """Keep native socket errors separate from the application's bounded wait."""
    if code >> 16 not in (0x4100, 0x4101, 0x4102):
        return {"exit_code": code, "file": "UNKNOWN", "socket": "INVALID_PROTOCOL", "winsock_error": None}
    file_result = ("UNKNOWN", "READ_OK", "ACCESS_DENIED")[code // 65536 - 0x4100]
    native = code & 65535
    socket_result = {0: "CONNECTED", 65534: "WAIT_EXPIRED", 65533: "OTHER_EXCEPTION"}.get(native, "WINSOCK_ERROR")
    return {"exit_code": code, "file": file_result, "socket": socket_result,
            "winsock_error": native if socket_result == "WINSOCK_ERROR" else None}


def _assess(probe, accepted, policy):
    """Classify measured access, explicit errors and inconclusive observations."""
    if accepted or probe["file"] == "READ_OK" or probe["socket"] == "CONNECTED":
        return "FAIL", "RESOURCE_ACCESS_OBSERVED"
    if probe["file"] != "ACCESS_DENIED":
        return "UNAVAILABLE", "FILE_DENIAL_UNVERIFIED"
    if probe["socket"] == "WINSOCK_ERROR" and probe["winsock_error"] == 10013:
        if policy == "NOT_EXEMPT":
            return "PASS", "FILE_ACCESS_DENIED_AND_LOOPBACK_WSAEACCES"
        return "HOLD", "LOOPBACK_POLICY_UNCONFIRMED"
    return "HOLD", "LOOPBACK_DENIAL_UNCONFIRMED"


def _accept_pending(listener, timeout):
    if not select.select([listener], [], [], timeout)[0]:
        return False
    client, _ = listener.accept()
    client.close()
    return True


def _positive_control(command, env, cwd, listener):
    baseline = subprocess.run(command, env=env, cwd=cwd, shell=False, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15,
                              creationflags=subprocess.CREATE_NO_WINDOW)
    probe = _decode_probe(baseline.returncode)
    probe["listener_accepted"] = _accept_pending(listener, 1)
    probe["passed"] = probe["file"] == "READ_OK" and probe["socket"] == "CONNECTED" and probe["listener_accepted"]
    return probe


def _pinned_runtime():
    """Verify the checked-in final, standard-GIL CPython broker before native work."""
    try:
        pin = (Path(__file__).resolve().parents[1] / ".python-version").read_text(encoding="ascii").strip()
    except OSError:
        return False
    return (platform.python_implementation() == "CPython" and platform.python_version() == pin
            and sys.version_info.releaselevel == "final"
            and sysconfig.get_config_var("Py_GIL_DISABLED") in (None, 0, "0", "", False))


def run_appcontainer_trial():
    """Run one fixed desktop trial. Return measured status; never grant dispatch.

    PASS requires two successful positive controls bracketing the run, the expected
    no-capability token, denied file read, no loopback exemption, explicit socket
    access denial and cleanup. HOLD preserves scoped evidence when network denial
    is inconclusive. FAIL indicates observed access.
    """
    result = {"trial": "ASC-WINDOWS-APPCONTAINER-001", "status": "UNAVAILABLE",
              "code": "UNSUPPORTED_PLATFORM", "observations": {},
              "production_enabled": False, "untrusted_execution": False}
    if (sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64")
            or C.sizeof(C.c_void_p) != 8):
        return result
    if not _pinned_runtime():
        result["code"] = "UNSUPPORTED_RUNTIME"
        return result
    observations = result["observations"]
    try:
        api = _WinAPI()
        directory = C.create_unicode_buffer(32768)
        count = api.GetSystemDirectoryW(directory, len(directory))
        if not 0 < count < len(directory):
            raise _Unavailable("SYSTEM_DIRECTORY", C.get_last_error())
        cwd = Path(directory.value)
        command = _fixed_command(cwd)
        with tempfile.TemporaryDirectory(prefix="asc-ac-") as tmp, socket.socket() as listener:
            # On the pinned Windows CPython, mkdtemp creates the directory using
            # mode 0o700. The file and directory contain synthetic data only.
            marker = Path(tmp) / "marker.bin"
            marker.write_bytes(b"*")
            listener.bind(("127.0.0.1", 0))
            listener.listen(2)
            env = {"SystemRoot": str(cwd.parent), "windir": str(cwd.parent),
                   "PSModulePath": str(Path(command[0]).parent / "Modules"),
                   "ASC_MARKER": str(marker), "ASC_PORT": str(listener.getsockname()[1])}
            before = _positive_control(command, env, cwd, listener)
            observations["positive_before"] = before
            if not before["passed"]:
                raise _Unavailable("POSITIVE_CONTROL_BEFORE")
            code = _run_restricted(api, env, cwd, observations)
            probe = _decode_probe(code)
            probe["listener_accepted"] = _accept_pending(listener, 0)
            observations["restricted"] = probe
            observations["connect_wait_ms"] = 5000
            status, reason = _assess(probe, probe["listener_accepted"], observations["loopback_policy"]["status"])
            observations["positive_after"] = _positive_control(command, env, cwd, listener)
            if not observations["positive_after"]["passed"] and status != "FAIL":
                status, reason = "UNAVAILABLE", "POSITIVE_CONTROL_AFTER"
        result.update(status=status, code=reason)
        observations["cleanup_completed"] = True
    except _Unavailable as exc:
        result.update(code=exc.step, native_error=exc.error)
    except (OSError, AttributeError, subprocess.TimeoutExpired) as exc:
        result.update(code="TRIAL_PREREQUISITE", failure_type=type(exc).__name__,
                      native_error=getattr(exc, "winerror", None))
    return result


if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise SystemExit("The fixed trial takes no arguments")
    result = run_appcontainer_trial()
    print(json.dumps(result, sort_keys=True))
    raise SystemExit({"PASS": 0, "FAIL": 1, "UNAVAILABLE": 2, "HOLD": 2}[result["status"]])
