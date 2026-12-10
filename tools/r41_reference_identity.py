"""Attest the numerical process and fixed Linux x86-64 reference runtime for R40 replay."""
import argparse
import ctypes
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
import sysconfig
import tempfile


FINGERPRINT = Path(__file__).resolve().parents[1] / "state/r41_reference_fingerprint.json"
FINGERPRINT_SHA256 = "0006611b2ff7facb16b72ecff09ec5afc24f5fe6b8e5145f0281360a86676267"
EXPECTED_PYTHON = "python/bin/python3.14"
LIBDIR = "sysroot/usr/lib/x86_64-linux-gnu"
# Include the libm entry points relevant to the two fixed verifiers and scalar normal inverse.
MATH_SYMBOLS = ("atan", "cos", "erf", "erfc", "exp", "expm1", "floor", "hypot", "ldexp",
                "log", "log1p", "pow", "sin", "sqrt")
FEATURES = {"fpu", "sse", "sse2", "ssse3", "sse4_1", "sse4_2", "avx", "avx2", "fma", "avx512f"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build_id(path):
    """Read the GNU build ID from ELF64 little-endian PT_NOTE records, if present."""
    with path.open("rb") as stream:
        header = stream.read(64)
        require(header[:6] == b"\x7fELF\x02\x01", "Expected a little-endian ELF64 object: " + path.name)
        start = struct.unpack_from("<Q", header, 32)[0]
        size, count = struct.unpack_from("<HH", header, 54)
        offsets = []
        for index in range(count):
            stream.seek(start + index * size)
            segment = stream.read(size)
            if struct.unpack_from("<I", segment)[0] == 4:
                offsets.append((struct.unpack_from("<Q", segment, 8)[0],
                                struct.unpack_from("<Q", segment, 32)[0]))
        for offset, length in offsets:
            stream.seek(offset)
            payload = stream.read(length)
            pos = 0
            while pos + 12 <= len(payload):
                namesize, descsize, kind = struct.unpack_from("<III", payload, pos)
                pos += 12
                name = payload[pos:pos + namesize]
                pos += (namesize + 3) & ~3
                desc = payload[pos:pos + descsize]
                pos += (descsize + 3) & ~3
                if kind == 3 and name == b"GNU\x00":
                    return desc.hex()
    return None


def stdlib_digest(directory):
    """Include every installed regular file and path. The image omits cached bytecode."""
    digest = hashlib.sha256()
    sizes = 0
    count = 0
    for path in sorted(directory.rglob("*")):
        require(not path.is_symlink(), "Unexpected stdlib symlink: " + str(path))
        if path.is_dir():
            continue
        require(path.is_file() and path.suffix != ".pyc", "Unexpected stdlib file: " + str(path))
        name = path.relative_to(directory).as_posix()
        digest.update(name.encode("utf-8") + b"\0" + bytes.fromhex(file_hash(path)))
        sizes += path.stat().st_size
        count += 1
    return {"sha256": digest.hexdigest(), "files": count, "bytes": sizes}


class DlInfo(ctypes.Structure):
    _fields_ = [("object_path", ctypes.c_char_p), ("base", ctypes.c_void_p),
                ("symbol_name", ctypes.c_char_p), ("symbol_address", ctypes.c_void_p)]


def symbol_location(function, root, dladdr):
    info = DlInfo()
    pointer = ctypes.cast(function, ctypes.c_void_p)
    require(dladdr(pointer, ctypes.byref(info)) and info.object_path and info.base, "Unresolved dynamic symbol")
    path = Path(os.fsdecode(info.object_path)).resolve()
    require(path.is_relative_to(root), "Unqualified dynamic symbol provider: " + str(path))
    return {"object": path.relative_to(root).as_posix(), "offset": pointer.value - info.base}


def floating_point_environment(libm):
    # glibc's x86_64 fenv_t has the x87 control word at offset 0 and MXCSR at 28.
    # Arithmetic status flags describe preceding calculations; retain just the control fields.
    env = ctypes.create_string_buffer(128)
    libm.fegetenv.argtypes = [ctypes.c_void_p]
    libm.fegetenv.restype = ctypes.c_int
    require(libm.fegetenv(ctypes.byref(env)) == 0, "Cannot read floating-point control state")
    return {"fegetround": libm.fegetround(), "x87_control": struct.unpack_from("<H", env.raw)[0],
            "mxcsr_control": struct.unpack_from("<I", env.raw, 28)[0] & 0xffc0,
            "binary64": [sys.float_info.radix, sys.float_info.mant_dig, sys.float_info.max_exp,
                         sys.float_info.min_exp, float.__getformat__("double")]}


def mapped_objects(root):
    paths = {}
    anonymous = []
    for line in Path("/proc/self/maps").read_text().splitlines():
        fields = line.split(maxsplit=5)
        if "x" not in fields[1]:
            continue
        name = fields[5] if len(fields) == 6 else ""
        if name in ("[vdso]", "[vsyscall]"):
            continue
        if not name and fields[3:5] == ["00:00", "0"]:
            # The pinned _ctypes module creates one anonymous libffi support page upon import.
            # Count, size and mode are part of the measured contract; ASLR addresses vary.
            low, high = fields[0].split("-")
            anonymous.append({"bytes": int(high, 16)-int(low, 16), "mode": fields[1]})
            continue
        require(name.startswith("/") and not name.endswith(" (deleted)"), "Unidentified executable mapping: " + name)
        path = Path(name).resolve()
        require(path.is_relative_to(root), "Unqualified executable mapping: " + str(path))
        relative = path.relative_to(root).as_posix()
        st = path.stat()
        device = tuple(int(part, 16) for part in fields[3].split(":"))
        require(st.st_ino == int(fields[4]) and device == (os.major(st.st_dev), os.minor(st.st_dev)),
                "Mapped file identity changed: " + relative)
        if relative not in paths:
            paths[relative] = {"bytes": st.st_size, "sha256": file_hash(path), "gnu_build_id": build_id(path)}
    return paths, anonymous


def observe(root):
    root = Path(root).resolve(strict=True)
    require(sys.platform == "linux" and platform.machine() == "x86_64", "Unsupported reference architecture")
    require(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode, "Expected isolated -I -B -S")
    require(Path(sys.executable).resolve() == root / EXPECTED_PYTHON, "Unqualified Python executable")
    # Check the selected loader and its real arguments in addition to the symbols it resolved.
    loader_prefix = [str(root / LIBDIR / "ld-linux-x86-64.so.2"), "--inhibit-cache",
                     "--glibc-hwcaps-mask", "", "--library-path",
                     str(root / "python/lib") + ":" + str(root / LIBDIR), str(root / EXPECTED_PYTHON)]
    actual_argv = [os.fsdecode(v) for v in Path("/proc/self/cmdline").read_bytes().split(b"\x00")]
    require(actual_argv[:len(loader_prefix)] == loader_prefix, "Unqualified runtime loader invocation")
    require(not any(k.startswith("LD_") or k == "GLIBC_TUNABLES" for k in os.environ),
            "Unqualified dynamic-loader environment")
    stdlib = (root / "python/lib/python3.14").resolve()
    require(Path(sys._stdlib_dir).resolve() == stdlib, "Unqualified Python standard library")
    require(not (stdlib.parent / "python314.zip").exists(), "Unexpected standard-library ZIP")
    libm = ctypes.CDLL("libm.so.6")
    libc = ctypes.CDLL(None)
    dladdr = libc.dladdr
    dladdr.argtypes = [ctypes.c_void_p, ctypes.POINTER(DlInfo)]
    dladdr.restype = ctypes.c_int
    libc.gnu_get_libc_version.restype = ctypes.c_char_p
    libc.gnu_get_libc_version.argtypes = []
    symbols = {name: symbol_location(getattr(libm, name), root, dladdr) for name in MATH_SYMBOLS}
    symbols["gnu_get_libc_version"] = symbol_location(libc.gnu_get_libc_version, root, dladdr)
    libs, anonymous = mapped_objects(root)
    provider_names = {LIBDIR + "/libm.so.6", LIBDIR + "/libc.so.6", LIBDIR + "/ld-linux-x86-64.so.2",
                      "python/lib/libpython3.14.so.1.0", EXPECTED_PYTHON}
    require(provider_names <= libs.keys(), "Missing reference ELF provider")
    required = {"architecture": platform.machine(), "python": sys.version, "abi": sysconfig.get_config_var("SOABI"),
                "gil_disabled": bool(sysconfig.get_config_var("Py_GIL_DISABLED")),
                "implementation": sys.implementation.name, "byteorder": sys.byteorder,
                "glibc": libc.gnu_get_libc_version().decode("ascii"), "fenv": floating_point_environment(libm),
                "symbols": symbols, "elf_providers": {n: libs[n] for n in sorted(provider_names)},
                "stdlib": stdlib_digest(stdlib), "anonymous_executable_regions": anonymous}
    # sysconfig and digest initialisation can import further binary modules.
    libs, anonymous = mapped_objects(root)
    required["anonymous_executable_regions"] = anonymous
    cpu = {}
    block = Path("/proc/cpuinfo").read_text().split("\n\n", 1)[0]
    for line in block.splitlines():
        key, sep, value = line.partition(":")
        if sep:
            cpu[key.strip()] = value.strip()
    flags = sorted(set(cpu.get("flags", "").split()) & FEATURES)
    require({"fpu", "sse2"}.issubset(flags), "Missing required x86-64 floating-point capabilities")
    process = {"pid": os.getpid(), "instance": str(root), "cwd": os.getcwd(), "argv": sys.orig_argv,
               "interpreter_path": sys.executable, "proc_exe": str(Path("/proc/self/exe").resolve()),
               "libm_path": str(root / symbols["erfc"]["object"]), "host_kernel": platform.release(),
               "host_distribution": platform.freedesktop_os_release(),
               "cpu": {k: cpu.get(k) for k in ("vendor_id", "model name", "cpu family", "model", "stepping", "microcode")},
               "arithmetic_flags_present": flags, "glibc_tunables": os.environ.get("GLIBC_TUNABLES"),
               "compiler": platform.python_compiler(), "implementation_build": platform.python_build(),
               "compiler_flags": sysconfig.get_config_var("CFLAGS"),
               "loader_prefix": loader_prefix}
    return {"required": required, "loaded_objects": libs}, process


def verify_runtime(runtime_root, *, manifest_path=FINGERPRINT):
    """Validate the fixed fingerprint in the running worker. Raise on the first mismatch."""
    path = Path(manifest_path)
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    require(digest == FINGERPRINT_SHA256, "Reference fingerprint manifest SHA-256 mismatch")
    contract = json.loads(data)
    observed, process = observe(runtime_root)
    for key, value in contract["required"].items():
        if key == "elf_providers":
            for name, identity in value.items():
                require(observed["required"][key].get(name) == identity, "ELF provider fingerprint mismatch: " + name)
        else:
            require(observed["required"].get(key) == value, "Reference runtime fingerprint mismatch: " + key)
    for name, record in observed["loaded_objects"].items():
        if name.startswith("python/lib/python3.14/"):
            # Full stdlib tree above covers the bytes of each extension, including optional late imports.
            continue
        require(contract["native_inventory"].get(name) == record["sha256"], "Unpinned loaded ELF: " + name)
    return {"status": "PASS", "fingerprint_sha256": digest, "observed": observed, "process": process}


def negative_controls(instance):
    """Exercise the process guard with bad inputs without changing the original runtime."""
    # Import the outer launcher only on the controlling host.
    import importlib.util
    path = Path(__file__).with_name("r41_reference_runtime.py")
    spec = importlib.util.spec_from_file_location("r41_reference_runtime", path)
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    original = Path(instance).resolve()
    script = str(Path(__file__).resolve())
    def args(root, manifest=None):
        result = ["-I", "-B", "-S", script, "--instance", str(root)]
        if manifest is not None:
            result.extend(["--manifest", str(manifest)])
        return result

    def rejected(command, reason):
        p = subprocess.run(command, capture_output=True, text=True, timeout=60)
        require(p.returncode == 1, "Control did not reach an explicit reference refusal: " + reason)
        record = json.loads(p.stdout)
        require(record["status"] == "REFUSED" and reason in record["reason"], "Wrong reference refusal: " + str(record))
        return {"exit_code": p.returncode, "expected_reason": reason, "observed_reason": record["reason"],
                "argv": command, "stderr": p.stderr}

    with tempfile.TemporaryDirectory(prefix="asc-b04-control-", dir=original.parent) as workspace:
        work = Path(workspace)
        baseline = FINGERPRINT.read_bytes()
        wrong = work / "changed-fingerprint.json"
        changed = json.loads(baseline)
        changed["required"]["glibc"] = "unsupported"
        wrong.write_text(json.dumps(changed, sort_keys=True) + "\n", encoding="ascii")
        manifest = rejected(runtime.reference_worker_command(original, args(original, wrong)),
                            "Reference fingerprint manifest SHA-256 mismatch")
        manifest["submitted_sha256"] = file_hash(wrong)
        manifest["approved_sha256"] = hashlib.sha256(baseline).hexdigest()
        substitution = rejected([sys.executable, *args(original)], "Unqualified Python executable")
        # Copy-on-write the mapped ELF in a separate instance. Its non-loaded suffix changes the
        # actual file identity while retaining a callable libm and exercising the inner guard.
        clone = work / "clone"
        shutil.copytree(original, clone, symlinks=True, copy_function=os.link)
        command = runtime.reference_worker_command(clone, args(clone))
        libm = clone / LIBDIR / "libm.so.6"
        clean = file_hash(libm)
        tmp = work / "control-libm"
        with libm.open("rb") as src, tmp.open("xb") as dst:
            shutil.copyfileobj(src, dst)
            dst.write(b"ASC-B04-NEGATIVE-CONTROL\n")
        os.chmod(tmp, 0o755)
        os.replace(tmp, libm)
        swapped = rejected(command, "ELF provider fingerprint mismatch: " + LIBDIR + "/libm.so.6")
        swapped.update(original_sha256=clean, changed_sha256=file_hash(libm))
        require(file_hash(original / LIBDIR / "libm.so.6") == clean, "Original runtime changed during control")
    return {"status": "PASS", "controls": {"altered_fingerprint": manifest, "changed_loaded_libm": swapped,
                                          "unqualified_runtime": substitution}}


def main():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("--instance", type=Path, required=True)
    cli.add_argument("--manifest", type=Path, default=FINGERPRINT)
    args = cli.parse_args()
    try:
        result = verify_runtime(args.instance, manifest_path=args.manifest)
    except (ValueError, OSError) as exc:
        print(json.dumps({"status": "REFUSED", "reason": str(exc)}))
        return 1
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
