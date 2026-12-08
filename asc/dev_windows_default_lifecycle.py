"""Guard a fixed Windows trial independently of the lifetime of its calling supervisor.

The supervisor lends a waitable process handle and a cancellation event to a
separate trusted guardian. Only the guardian owns the dynamic filter session,
staged files and worker Job. The fixed worker inherits its three data pipes.
"""
import ctypes as ct
from contextlib import ExitStack
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

from . import dev_windows_appcontainer as container
from . import dev_windows_job as jobs
from .contracts import MAX_REQUEST_BYTES, unique_object
from .dev_windows_control_filter import hosted_default_network_allowed, verify_default_network_active

_ENTRY = Path(__file__).with_name("dev_windows_default_lifecycle_child.py")
_MAX_MESSAGE = 512 * 1024
_SYNC = 0x100000
_QUERY_LIMITED = 0x1000
_WAIT = 258
_ENVIRONMENT = ("SystemRoot", "WINDIR", "TEMP", "TMP", "PROCESSOR_ARCHITECTURE", "GITHUB_ACTIONS",
                "GITHUB_REPOSITORY", "GITHUB_JOB", "RUNNER_ENVIRONMENT", "RUNNER_OS",
                "ASC_DISPOSABLE_HOSTED_DEFAULT_NETWORK", "ASC_DISPOSABLE_HOSTED_AUDIT",
                "ASC_DISPOSABLE_OFFLINE_DEFAULT_NETWORK", "ImageOS", "ImageVersion")


def _api():
    api = ct.WinDLL("kernel32", use_last_error=True, winmode=0x800)
    handle, integer = ct.c_void_p, ct.c_uint32
    for name, (result, args) in {
        "OpenProcess": (handle, [integer, ct.c_int, integer]),
        "GetProcessId": (integer, [handle]),
        "GetCurrentProcess": (handle, []),
        "CreateEventW": (handle, [handle, ct.c_int, ct.c_int, ct.c_wchar_p]),
        "DuplicateHandle": (ct.c_int, [handle, handle, handle, ct.POINTER(handle), integer, ct.c_int, integer]),
        "SetEvent": (ct.c_int, [handle]),
        "WaitForSingleObject": (integer, [handle, integer]),
        "CloseHandle": (ct.c_int, [handle]),
    }.items():
        fn = getattr(api, name)
        fn.argtypes, fn.restype = args, result
    return api


def _fail(code):
    raise container._Unavailable(code)


def _signaled(api, handle):
    value = api.WaitForSingleObject(handle, 0)
    if value not in (0, _WAIT):
        _fail("GUARDIAN_WAIT_FAILED")
    return value == 0


def _ids(policy):
    return {family: policy["filters"][family]["filter_id"] for family in ("ipv4", "ipv6")}


def _send(message):
    sys.stdout.buffer.write(json.dumps(message, ensure_ascii=True, separators=(",", ":")).encode("ascii") + b"\n")
    sys.stdout.buffer.flush()


class Guardian:
    """A trusted child monitors its actual supervisor handle during worker execution."""

    def __init__(self, api, supervisor, cancel_event, publish):
        self.api = api
        self.supervisor = supervisor
        self.cancel_event = cancel_event
        self.publish = publish
        parent = api.GetProcessId(supervisor)
        if not parent or parent != os.getppid():
            _fail("GUARDIAN_PARENT_IDENTITY")
        self.row = self.policy = None
        self.evidence = {"guardian_pid": os.getpid(), "supervisor_pid": parent, "worker_pid": None,
                         "live_filter_ids": None, "post_reap_filter_ids": None, "events": []}

    def _mark(self, event):
        self.evidence["events"].append({"event": event, "monotonic_ns": time.monotonic_ns()})

    def _seen(self, name):
        return any(row["event"] == name for row in self.evidence["events"])

    def supervisor_alive(self):
        return not _signaled(self.api, self.supervisor)

    def is_set(self):
        if self.row is not None and self.row["observations"].get("ready") is True and not self._seen("WORKER_READY"):
            self._mark("WORKER_READY")
            try:
                self.publish({"event": "READY", "guardian_pid": self.evidence["guardian_pid"],
                              "supervisor_pid": self.evidence["supervisor_pid"], "worker_pid": self.evidence["worker_pid"]})
            except OSError:
                if self.supervisor_alive():
                    raise
        if not self.supervisor_alive():
            if not self._seen("SUPERVISOR_SIGNALED"):
                self._mark("SUPERVISOR_SIGNALED")
            return True
        if _signaled(self.api, self.cancel_event):
            if not self._seen("CANCELLATION_SIGNALED"):
                self._mark("CANCELLATION_SIGNALED")
            return True
        return False

    def before_resume(self, staged, policy, row):
        if self.row is not None or self.is_set():
            _fail("GUARDIAN_PRESTART_DENIED")
        if not verify_default_network_active(staged, policy):
            _fail("GUARDIAN_POLICY_UNVERIFIED")
        self.row, self.policy = row, policy
        self.evidence["worker_pid"] = row["usage"]["worker_pid"]
        self.evidence["live_filter_ids"] = _ids(policy)
        self._mark("ACTIVE_BEFORE_RESUME")

    def ensure_stopped(self, api, native, proc, job):
        """Keep the policy owner alive while an exceptional termination remains unverified.

        The caller still owns the actual worker and Job handles here. No writer
        context is released until the process is signaled and accounting is zero.
        On persistent native failure the caller receives a quarantine diagnostic;
        the guardian keeps those handles until recovery or disposable VM teardown.
        """
        quarantine = False
        while True:
            try:
                stopped = _signaled(api, proc.handle)
                active = jobs._query(native, job, 1, jobs._Accounting).ActiveProcesses
                if stopped and active == 0:
                    return
                if not stopped:
                    # proc is the process we created suspended, even if Job assignment failed.
                    api.TerminateProcess(proc.handle, 125)
            except (OSError, container._Unavailable):
                pass
            if not quarantine:
                self._mark("REAP_QUARANTINE")
                try:
                    self.publish({"event": "QUARANTINE"})
                except OSError:
                    pass  # A dead supervisor cannot receive a diagnostic.
                quarantine = True
            time.sleep(0.25)

    def after_reap(self, staged, policy, api, native, proc, job):
        if self.row is None:
            return  # Admission failed before resume. No running worker is certified.
        if (self._seen("WORKER_SIGNALED") or policy is not self.policy
                or proc.pid != self.evidence["worker_pid"] or not _signaled(api, proc.handle)):
            _fail("GUARDIAN_WORKER_UNVERIFIED")
        self._mark("WORKER_SIGNALED")
        if jobs._query(native, job, 1, jobs._Accounting).ActiveProcesses != 0:
            _fail("GUARDIAN_JOB_NOT_EMPTY")
        self._mark("JOB_EMPTY")
        if not verify_default_network_active(staged, policy) or _ids(policy) != self.evidence["live_filter_ids"]:
            _fail("GUARDIAN_POLICY_LOST")
        self.evidence["post_reap_filter_ids"] = _ids(policy)
        self._mark("ACTIVE_AFTER_REAP")

    def finish(self, row):
        """Check teardown after the writer context, while the returned policy object is still available."""
        if self.row is not None:
            policy = self.policy
            complete = (self._seen("ACTIVE_AFTER_REAP") and policy.get("status") == "REMOVED"
                        and policy.get("session_closed") is True and policy.get("cleanup_verified") is True
                        and _ids(policy) == self.evidence["live_filter_ids"]
                        and all(slot["removal_verified"] is True for slot in policy["filters"].values())
                        and row.get("cleanup_completed") is True)
            if complete:
                self._mark("FILTERS_REMOVED")
            else:
                row["observations"]["pre_cleanup_code"] = row.get("code")
                row.update(status="ERROR", code="GUARDIAN_CLEANUP_UNVERIFIED", output=None, worker_request_sha256=None)
                row["checks"] = dict.fromkeys(row["checks"], "NOT_RUN")
        elif row.get("output") is not None or row.get("status") == "SUCCESS":
            _fail("GUARDIAN_MISSING_ADMISSION")
        row["lifecycle"] = self.evidence
        return row


def _records(stream, ready, tick=lambda: None):
    """Read bounded frames from the trusted guardian while monitoring an independent cancellation source."""
    messages = queue.Queue(maxsize=3)

    def drain():
        try:
            for _ in range(3):
                line = stream.readline(_MAX_MESSAGE + 1)
                messages.put(line)
                if not line or len(line) > _MAX_MESSAGE:
                    return
                data = json.loads(line, object_pairs_hook=unique_object)
                if type(data) is not dict or data.get("event") != "READY":
                    return
        except (OSError, ValueError):
            messages.put(b"")
        finally:
            stream.close()

    threading.Thread(target=drain, daemon=True).start()
    deadline = time.monotonic() + 90
    seen_ready = False
    while time.monotonic() < deadline:
        tick()
        try:
            line = messages.get(timeout=0.025)
        except queue.Empty:
            continue
        if not line or len(line) > _MAX_MESSAGE or not line.endswith(b"\n"):
            _fail("GUARDIAN_RESPONSE_INCOMPLETE")
        data = json.loads(line, object_pairs_hook=unique_object)
        if type(data) is not dict:
            _fail("GUARDIAN_PROTOCOL")
        if data.get("event") == "QUARANTINE":
            _fail("GUARDIAN_REAP_QUARANTINED")
        if data.get("event") == "RESULT" and type(data.get("row")) is dict:
            return data["row"]
        if data.get("event") != "READY" or seen_ready:
            _fail("GUARDIAN_PROTOCOL")
        ready(data)
        seen_ready = True
    _fail("GUARDIAN_WATCHDOG")


def _launch_guardian(payload, workload, cancel, *, forwarding=False, on_ready=None):
    """Whitelist inherited handles. The guardian can wait on its supervisor and cancellation event."""
    if type(payload) is not bytes or not 0 < len(payload) <= MAX_REQUEST_BYTES or not hosted_default_network_allowed():
        _fail("GUARDIAN_UNAVAILABLE")
    api = _api()
    with ExitStack() as handles:
        def owned(handle):
            jobs._checked(handle)
            handles.callback(api.CloseHandle, handle)
            return handle
        process = owned(api.OpenProcess(_SYNC | _QUERY_LIMITED, True, os.getpid()))
        event = owned(api.CreateEventW(None, True, False, None))
        current = api.GetCurrentProcess()
        inherited = ct.c_void_p()
        jobs._checked(api.DuplicateHandle(current, event, current, ct.byref(inherited), _SYNC, True, 0))
        receiver = owned(inherited.value)
        startup = subprocess.STARTUPINFO(lpAttributeList={"handle_list": [process, receiver]})
        env = {k: os.environ[k] for k in _ENVIRONMENT if k in os.environ}
        child = subprocess.Popen([sys.executable, "-I", "-S", "-B", str(_ENTRY), "guardian",
                                  str(process), str(receiver), workload], cwd=_ENTRY.parent.parent, env=env,
                                 stdin=subprocess.PIPE, stdout=sys.stdout.buffer if forwarding else subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, startupinfo=startup, close_fds=True)
        os.set_handle_inheritable(process, False)
        os.set_handle_inheritable(receiver, False)
        try:
            child.stdin.write(payload)
            child.stdin.close()
            if forwarding:
                return child.wait(timeout=110)
            def tick():
                if cancel is not None and cancel.is_set():
                    jobs._checked(api.SetEvent(event))
            ready = on_ready if on_ready is not None else lambda _: None
            receipt = _records(child.stdout, ready, tick)
            if child.wait(timeout=10) != 0:
                _fail("GUARDIAN_EXIT")
            proof = receipt.get("lifecycle", {})
            if proof.get("guardian_pid") != child.pid or proof.get("supervisor_pid") != os.getpid():
                _fail("GUARDIAN_RECEIPT_IDENTITY")
            return receipt
        finally:
            # Never kill the independent policy owner. Its job must be reaped before filter teardown.
            api.SetEvent(event)
            child.stdin.close()
            # The bounded reader owns stdout; synchronous close could wait on
            # its BufferedReader lock during a watchdog or quarantine.


def supervise_default_trial(payload, workload, cancel=None):
    """Run allowlisted trusted fixtures through an independent, parent-bound guardian."""
    try:
        return _launch_guardian(payload, workload, cancel)
    except (OSError, ValueError, subprocess.SubprocessError, container._Unavailable) as exc:
        from .dev_windows_default_worker import _case, _record
        case, _ = _case(payload, workload)
        row = _record(payload, case, workload)
        row["code"] = getattr(exc, "step", "GUARDIAN_TRANSPORT_UNAVAILABLE")
        return row


def crash_trial_receipt():
    """Terminate only this trial's own supervisor after its guardian reports the ready worker."""
    if not hosted_default_network_allowed():
        _fail("GUARDIAN_UNAVAILABLE")
    api = _api()
    env = {key: os.environ[key] for key in _ENVIRONMENT if key in os.environ}
    supervisor = subprocess.Popen([sys.executable, "-I", "-S", "-B", str(_ENTRY), "crash-supervisor"],
                                  cwd=_ENTRY.parent.parent, env=env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, close_fds=True)
    observer = {"supervisor_pid": supervisor.pid, "supervisor_terminated_after_ready": False,
                "guardian_signaled_on_return": False, "worker_signaled_on_return": False}
    with ExitStack() as owned:
        handles = {}

        def interrupt(ready):
            if ready["supervisor_pid"] != supervisor.pid or supervisor.poll() is not None:
                _fail("CRASH_SUPERVISOR_IDENTITY")
            ids = [ready[key] for key in ("supervisor_pid", "guardian_pid", "worker_pid")]
            if any(type(i) is not int or i <= 0 for i in ids) or len(set(ids)) != 3:
                _fail("CRASH_PROCESS_IDENTITY")
            for key in ("guardian", "worker"):
                pid = ready[key + "_pid"]
                handle = jobs._checked(api.OpenProcess(_SYNC | _QUERY_LIMITED, False, pid))
                owned.callback(api.CloseHandle, handle)
                if api.GetProcessId(handle) != pid or _signaled(api, handle):
                    _fail("CRASH_PROCESS_NOT_LIVE")
                handles[key] = handle
                observer[key + "_pid"] = pid
            supervisor.kill()
            observer["supervisor_exit_code"] = supervisor.wait(timeout=5)
            observer["supervisor_terminated_after_ready"] = observer["supervisor_exit_code"] != 0

        try:
            result = _records(supervisor.stdout, interrupt)
            if not handles:
                # The supervisor forwards the guardian's exit status after wait().
                # Leave both helpers to exit normally on a structured prestart refusal.
                observer["supervisor_exit_code"] = supervisor.wait(timeout=10)
                observer["supervisor_returned_after_guardian_wait"] = observer["supervisor_exit_code"] == 0
            for key, handle in handles.items():
                observer[key + "_signaled_on_return"] = api.WaitForSingleObject(handle, 5000) == 0
            return {"observer": observer, "receipt": result}
        finally:
            if supervisor.poll() is None:
                # Even startup failure targets only our owned supervisor. Its guardian retains policy.
                supervisor.kill()
                supervisor.wait(timeout=5)
