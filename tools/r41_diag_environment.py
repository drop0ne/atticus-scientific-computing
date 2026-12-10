"""Diagnostic-only runtime provenance for the Linux R41 historical replay."""
import ctypes
import hashlib
import importlib.metadata
import math
import os
from pathlib import Path
import platform
import struct
import sys
import sysconfig


def binary_identity(path):
    if not path:
        return None
    real = Path(path).resolve()
    with real.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"path": str(real), "bytes": real.stat().st_size, "sha256": digest}


class DlInfo(ctypes.Structure):
    _fields_ = [("filename", ctypes.c_char_p), ("base", ctypes.c_void_p),
                ("symbol", ctypes.c_char_p), ("address", ctypes.c_void_p)]


def symbol_object(symbol):
    """Resolve the ELF object actually providing the requested dynamic symbol."""
    dladdr = ctypes.CDLL(None).dladdr
    dladdr.argtypes = (ctypes.c_void_p, ctypes.POINTER(DlInfo))
    dladdr.restype = ctypes.c_int
    info = DlInfo()
    if not dladdr(ctypes.cast(symbol, ctypes.c_void_p), ctypes.byref(info)) or not info.filename:
        return None
    return binary_identity(os.fsdecode(info.filename))


def libm_erfc(argument):
    """Observe direct C erfc for exactly the caller's binary64 argument."""
    try:
        function = ctypes.CDLL("libm.so.6").erfc
        function.argtypes = (ctypes.c_double,)
        function.restype = ctypes.c_double
        value = function(argument)
        return {"status": "OBSERVED", "argument_hex": argument.hex(),
                "value": {"decimal": repr(value), "hex": value.hex(),
                          "bits": struct.pack(">d", value).hex()},
                "provider": symbol_object(function)}
    except (AttributeError, OSError) as exc:
        return {"status": "UNAVAILABLE", "reason": str(exc)}


def linux_libraries():
    libc = ctypes.CDLL(None)
    version = libc.gnu_get_libc_version
    version.argtypes = ()
    version.restype = ctypes.c_char_p
    libm = ctypes.CDLL("libm.so.6")
    mode = libm.fegetround
    mode.restype = ctypes.c_int
    mode.argtypes = ()
    raw = mode()
    x86_modes = {0: "FE_TONEAREST", 0x400: "FE_DOWNWARD",
                 0x800: "FE_UPWARD", 0xC00: "FE_TOWARDZERO"}
    return {"libc": symbol_object(version), "libc_runtime_version": version().decode(),
            "libm_erfc_provider": symbol_object(libm.erfc), "rounding_code": raw,
            "rounding_name": x86_modes.get(raw) if platform.machine() == "x86_64" else None,
            "rounding_method": "fegetround; names from glibc x86 fenv constants"}


def package_record(name):
    try:
        dist = importlib.metadata.distribution(name)
    except importlib.metadata.PackageNotFoundError:
        return {"available_to_diagnostic_interpreter": False}
    controls = {}
    for entry in ["METADATA", "WHEEL", "RECORD"]:
        matches = [p for p in dist.files or [] if p.name == entry and
                   p.parent.name.endswith(".dist-info") and len(p.parts) == 2]
        if len(matches) == 1:
            path = Path(dist.locate_file(matches[0]))
            controls[entry] = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"available_to_diagnostic_interpreter": True, "version": dist.version,
            "installed_metadata_sha256": controls}


def capture_environment():
    """Measure this process; primary verifier subprocesses additionally disable site imports."""
    result = {
        "system": platform.system(), "machine": platform.machine(), "kernel": platform.release(),
        "os_release": platform.freedesktop_os_release(),
        "runner": {key: os.getenv(key) for key in ("RUNNER_OS", "RUNNER_ARCH", "ImageOS", "ImageVersion")},
        "python": {"implementation": sys.implementation.name, "version": sys.version,
                   "compiler": platform.python_compiler(), "build": platform.python_build(),
                   "configured_executable": binary_identity(sys.executable),
                   "running_executable": binary_identity("/proc/self/exe"),
                   "math_extension": binary_identity(getattr(math, "__file__", None)),
                   "byteorder": sys.byteorder, "float_format": float.__getformat__("double"),
                   "binary64": {k: getattr(sys.float_info, k) for k in
                                ("radix", "mant_dig", "max_exp", "min_exp", "rounds", "epsilon")},
                   "abi": sysconfig.get_config_var("SOABI"),
                   "gil_disabled_build": bool(sysconfig.get_config_var("Py_GIL_DISABLED")),
                   "site_disabled": bool(sys.flags.no_site)},
        "packages": {n: package_record(n) for n in ("numpy", "scipy")},
    }
    # Retain build options relevant to numerical code generation without arbitrary build paths.
    flags = str(sysconfig.get_config_var("CFLAGS") or "").split()
    result["python"]["numeric_compiler_flags"] = [
        f for f in flags if f.startswith(("-O", "-m", "-ffp-", "-frounding", "-fno-rounding",
                                          "-ffast-math", "-fno-fast-math", "-fassociative-math",
                                          "-funsafe-math", "-fno-unsafe-math", "-fexcess-precision"))]
    try:
        result["libraries"] = linux_libraries()
    except (AttributeError, OSError) as exc:
        result["libraries"] = {"status": "UNAVAILABLE", "reason": str(exc)}
    try:
        first = Path("/proc/cpuinfo").read_text().split("\n\n", 1)[0]
        cpu = dict((k.strip(), v.strip()) for k, v in (l.split(":", 1) for l in first.splitlines() if ":" in l))
        result["cpu"] = {k: cpu.get(k) for k in ("vendor_id", "model name", "cpu family", "model", "stepping", "microcode")}
        result["cpu"]["arithmetic_flags_reported"] = sorted(set(cpu.get("flags", "").split()) &
            {"fpu", "sse", "sse2", "sse3", "ssse3", "sse4_1", "sse4_2", "avx", "avx2", "avx512f", "fma"})
    except OSError as exc:
        result["cpu"] = {"status": "UNAVAILABLE", "reason": str(exc)}
    return result
