"""Local ASC qualification for reviewed source. Only the opt-in control profile uses isolated loopback."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import secrets
import select
import shutil
import signal
import stat
import struct
import subprocess as sp
import sys
import sysconfig
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
PIN = "3.14.10"
BASE = "fbb6b7380c1b6c5cc2d4256471bec8ef210f9a80"
HISTORICAL = "0006611b2ff7facb16b72ecff09ec5afc24f5fe6b8e5145f0281360a86676267"
SCOPE = "REVIEWED_LOCAL_DEVELOPER_ONLY"
PROFILES = {
    "sdk": "Offline double build, install, 21 SDK contracts, removal, independent replay and worker lifecycle",
    "foundation": "Full discovery. Two socket controls expected to be blocked. Preserve nonzero exit and HOLD",
    "foundation_offline": "Offline subset. Four named socket controls require a separate plan and approval",
    "local_controls": "Disconnected lab only. Four named controls require an isolated loopback namespace",
    "symbolic": "Three fixed symbolic trials with the reviewed offline wheels",
    "r41": "Fingerprint, negative controls and two historical replay instances",
    "r42": "R42 conditional provenance regression subset",
    "r43": "R43 block and rounding regression subset",
    "r44": "R44 direct conditioning regression subset",
    "r45": "R45 factor fault and structural controls on a revision containing the exact candidate",
    "thermal": "Numerical F1 benchmark and thermal regression subset with locked wheels",
    "lifecycle": "Worker cancellation, recovery, resource enforcement and cleanup",
    "inventory": "Host and dependency inventory only",
}
MiB = 1 << 20
LIMITS = dict(process_cpu_s=120, address_bytes=1536*MiB, step_wall_s=240, plan_wall_s=600,
              each_stream_bytes=2*MiB, file_bytes=128*MiB, tmpfs_bytes=512*MiB, sdk_ready_ms=3000)
GIT = "/usr/bin/git"
BWRAP = "/usr/bin/bwrap"
PY = "/opt/asc/bin/python3.14"
VENV = "/art/env/bin/python"
ENV = dict(PATH="/usr/bin:/bin", HOME="/nonexistent", LANG="C", LC_ALL="C", TZ="UTC",
           GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null", GIT_NO_REPLACE_OBJECTS="1",
           GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", GIT_ALLOW_PROTOCOL="",
           OPENBLAS_NUM_THREADS="1", OPENBLAS_DEFAULT_NUM_THREADS="1", OMP_NUM_THREADS="1",
           GOTO_NUM_THREADS="1", PIP_CONFIG_FILE="/dev/null", PIP_NO_INDEX="1",
           PIP_DISABLE_PIP_VERSION_CHECK="1", PYTHONDONTWRITEBYTECODE="1")
LIBROOT = Path("/usr/lib/x86_64-linux-gnu")
LIBS = """ld-linux-x86-64.so.2 libc.so.6 libm.so.6 libpthread.so.0 libdl.so.2 librt.so.1
libutil.so.1 libgcc_s.so.1 libexpat.so.1 libffi.so.8 libbz2.so.1.0 liblzma.so.5
libpcre2-8.so.0 libz.so.1 libzstd.so.1 libssl.so.3 libcrypto.so.3 libuuid.so.1
libcrypt.so.1 libstdc++.so.6 libacl.so.1 libmd.so.0 libsmartcols.so.1
libselinux.so.1 libsqlite3.so.0 libatomic.so.1""".split()
BIN = [GIT, "/usr/bin/prlimit"]
NATIVE = {"thermal", "r41"}
PATTERN = dict(r42=["conditional_provenance"], r43=["block_provenance", "block_rounding"],
               r44=["large_conditioning"], r45=["exact_factor"], lifecycle=["dev_worker"],
               thermal=["heat_rod", "thermal_control_volume", "verify_layered_thermal", "time_evolution"])
# R41 uses a separate, explicitly registered native control in addition to its two
# historical instances. Reconstruct it in the sandbox from the existing pinned .deb.
CONTROL = {
    "ld-linux-x86-64.so.2": "8642358c60bdf4579911381070c69cc7b1a447809b73d483ce799c4421609d21",
    "libc.so.6": "cc7377e8816cefadbb4ee083f5387f67a4a883d90bc273160842a6ac075af662",
    "libdl.so.2": "295fa521a03cd2faa99974f378c9e23dd622021ec7d32bcad4f8ea61aec8a872",
    "libm.so.6": "6d567d53e895273ca14a1f9dc164fc6c8d39aed2f60aa46a733c2784228915f3",
    "libpthread.so.0": "85e21f7dba0394411d00959176fd18b470e575b0b05f1f4f41e5636802ce0500",
    "librt.so.1": "7b7b84d1aedda0e0b2bdfc68844362782132180b8f02be1300e21e77572e514b",
}
CONTROL_STAGE = "pins="+repr(CONTROL)+"""
import hashlib,subprocess,json,tarfile
from pathlib import Path
target=Path('/art/control')
target.mkdir()
found={}
with subprocess.Popen(['/usr/bin/dpkg-deb','--fsys-tarfile',
                       '/cache/libc6_2.41-12+deb13u5_amd64.deb'],stdout=subprocess.PIPE) as proc:
    with tarfile.open(fileobj=proc.stdout,mode='r|') as tape:
        for member in tape:
            name=member.name.rsplit('/',1)[-1]
            if name in pins and member.name=='./usr/lib/x86_64-linux-gnu/'+name:
                if not member.isfile() or name in found or member.size>4194304: raise ValueError(name)
                raw=tape.extractfile(member).read()
                found[name]=hashlib.sha256(raw).hexdigest()
                if found[name]!=pins[name]: raise ValueError(name)
                (target/name).write_bytes(raw)
                (target/name).chmod(0o500)
    proc.stdout.read()
    if proc.wait() or found!=pins: raise ValueError("incomplete R41 control staging")
print(json.dumps(found,sort_keys=True))
"""
SYMBOLIC = """import sys,json
from pathlib import Path
sys.path.insert(0, '/src/tools')
from run_symbolic_trial import verify_wheel
trial=json.loads(Path('state/symbolic_trial.json').read_bytes())
if trial['production_enabled'] or trial['status'] != 'TRIAL_ONLY_NOT_APPROVED': raise ValueError('scope')
for t in trial['packages']: print(verify_wheel(Path('/cache')/t['wheel'],t))
"""


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def encode(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=True, indent=2, allow_nan=False)+"\n").encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path, limit=MiB):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= limit, "file or size")
    with path.open("rb") as stream:
        raw = stream.read(limit+1)
    require(len(raw) <= limit, "size")
    return raw


def checked(raw):
    obj = json.loads(raw)
    require(type(obj) is dict and encode(obj) == raw, "noncanonical evidence")
    return obj


def create(path, raw):
    with path.open("xb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())


def git(*args, cwd=None, cap=2*MiB):
    # Only local, reviewed source is eligible. Never run hooks or fetch missing objects.
    result = sp.run([GIT, "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
                     "--no-replace-objects", *args], cwd=cwd or ROOT, env=ENV, stdin=sp.DEVNULL,
                    stdout=sp.PIPE, stderr=sp.DEVNULL, timeout=30)
    require(result.returncode == 0 and len(result.stdout) <= cap, "Git evidence unavailable")
    return result.stdout


def source():
    rev, tree = git("log", "-1", "--format=%H %T").decode().split()
    require(all(re.fullmatch("[a-f0-9]{40}", x) for x in (rev, tree)), "Git identity")
    return rev, tree


def number(path):
    try:
        v = Path(path).read_text().strip()
        return int(v) if v.isdecimal() else None
    except OSError:
        return None


def memory():
    values = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        name, _, data = line.partition(":")
        if name in {"MemTotal", "MemAvailable"}:
            values[name] = int(data.split()[0])*1024
    values["cgroup_limit"] = number("/sys/fs/cgroup/memory.max")
    return values


def boundary():
    if any(Path(p).exists() for p in ("/.dockerenv", "/run/.containerenv", "/run/systemd/container")):
        return "CONTAINER_INDICATED_SHARED_KERNEL"
    try:
        if Path("/proc/self/uid_map").read_text().split() != ["0", "0", "4294967295"]:
            return "USER_NAMESPACE_SHARED_KERNEL"
        if any("hypervisor" in line.split() for line in Path("/proc/cpuinfo").read_text().splitlines()
               if line.startswith("flags")):
            return "HYPERVISOR_INDICATED_BOOT_UNVERIFIED"
    except OSError:
        pass
    return "UNKNOWN"


def binaries(profile):
    paths = BIN + (["/usr/bin/env", "/usr/bin/dpkg-deb", "/usr/bin/tar", "/usr/bin/xz", "/usr/bin/gzip"]
                   if profile == "r41" else [])
    if profile in {"r41","foundation","foundation_offline","local_controls"}:
        paths+=["/usr/bin/git-upload-pack","/usr/bin/sh"]
    return [Path(p) for p in paths] + [LIBROOT/name for name in LIBS if (LIBROOT/name).exists()]


def observe(profile):
    revision, tree = source()
    dist = platform.freedesktop_os_release()
    cpu_quota = Path("/sys/fs/cgroup/cpu.max")
    files = {p.name: digest(read(p.resolve(), 128*MiB))
             for p in [Path(sys.executable), Path(BWRAP), *binaries(profile)] if p.is_file()}
    return dict(revision=revision, tree=tree, os=dist.get("ID"), release=dist.get("VERSION_ID"),
                kernel=platform.release(), architecture=platform.machine(), isolation=boundary(),
                boot="NOT_QUALIFIED", implementation=platform.python_implementation(),
                interpreter=platform.python_version(), build=list(platform.python_build()),
                free_threaded=bool(sysconfig.get_config_var("Py_GIL_DISABLED")),
                cpu_affinity_count=len(os.sched_getaffinity(0)),
                cpu_quota=cpu_quota.read_text().strip() if cpu_quota.exists() else None,
                ram={k:v for k,v in memory().items() if k!="MemAvailable"},
                runtime_sha256=files, libc=list(platform.libc_ver()), float_radix=sys.float_info.radix,
                math_module=digest(read(Path(math.__file__).resolve())) if hasattr(math,"__file__") else "BUILT_IN")


def dependencies(profile):
    def locked(path):
        return json.loads(git("show", "HEAD:"+path))
    rows = []
    if profile in NATIVE:
        rows.extend(locked("evidence/numerical_evolution_001/artifacts.json").values())
    if profile == "r41":
        lock = locked("state/r41_reference_inputs.json")
        rows.extend([lock["python"], *lock["packages"].values()])
    if profile == "symbolic":
        rows.extend(locked("state/symbolic_trial.json")["packages"])
    pins = {}
    for row in rows:
        key = row.get("filename") or row["wheel"]
        require(re.fullmatch("[a-zA-Z0-9_+.~-]{1,180}",key) and key not in {".",".."}
                and re.fullmatch("[a-f0-9]{64}",row["sha256"]), "dependency identity")
        pins[key] = row["sha256"]
    return pins


def commands(profile, revision):
    """Local command inventory. No command, executable or option is accepted from a plan file."""
    require(profile in PROFILES and re.fullmatch("[a-f0-9]{40}", revision), "profile or revision")
    steps = []
    def add(label, *args, executable=PY, isolated=True, files=()):
        cmd = [executable, "-B"] + (["-I"] if isolated else []) + list(args)
        steps.append(dict(name=label, command=cmd, evidence=list(files), expected_exit=0))
    def tests(pattern, executable=PY):
        add(pattern, "-m", "unittest", "discover", "-s", "tests", "-p", "test_"+pattern+".py",
            "-v", executable=executable, isolated=False)
    if profile == "sdk":
        add("installation", "tools/qualify_linux_devkit.py", "--revision", revision, "--directory",
            "/art/sdk", files=["sdk/qualification.json"])
        add("independent", "tools/verify_linux_devkit.py", "/art/sdk/qualification.json",
            "--revision", revision)
        tests("dev_worker")
    if profile in {"foundation",OFFLINE}:
        add("runtime", "tools/check_runtime.py", isolated=False)
        add("state", "tools/validate_state.py", isolated=False)
        if profile=="foundation":
            tests("*")
    if profile in (OFFLINE,NET):
        task="import sys; sys.path.insert(0,'/src'); from tools.asc_lab import split_test; split_test("+repr(profile)+")"
        add(profile,"-c",task,files=["schedule.json"])
    if profile == "symbolic":
        add("wheel_review", "-c", SYMBOLIC)
        add("temporary_environment", "-m","venv","--symlinks","/art/env")
        add("install", "-m","pip","--isolated","--disable-pip-version-check","install",
            "--no-index","--no-deps","--only-binary=:all:","--require-hashes",
            "--find-links","/cache","-r","requirements/symbolic-trial.txt",executable=VENV)
        add("consistency","-m","pip","check",executable=VENV)
        for name in ("symbolic_benchmarks", "symbolic_calculus", "matrix_general_reference"):
            add(name,"-c",ENTER,"trials/"+name+".py",executable=VENV)
    if profile == "r41":
        add("r41_debian_control","-c",CONTROL_STAGE)
    if profile in NATIVE:
        driver="tools/prepare_numerical_evolution.py"
        add("numeric_install",driver,"--venv","/art/env","--wheel-dir","/cache",
            "--output","/art/install.json",isolated=False,files=["install.json"])
        add("numeric_verify",driver,"--verify","/art/install.json","--check-environment",VENV,
            "--revision",revision,isolated=False)
    if profile == "r41":
        add("frozen_reference","tools/qualify_r41_reference.py","--revision",revision,
            "--directory","/art","--cache","/cache",executable=VENV,
            files=["reference-qualification.json","replay.json","reference-repeat.json"])
    if profile == "thermal":
        add("numerical_f1","tools/run_numerical_f1.py","--wheel-dir","/cache",
            "--output","/art/f1.json",isolated=False,files=["f1.json"])
    for pattern in PATTERN.get(profile, ()):
        tests(pattern, VENV if profile in NATIVE else PY)
    return steps


def inputs(profile, cache, pins, destination=None):
    if not pins:
        return True
    if cache is None or not cache.is_dir() or cache.is_symlink():
        return False
    for name, expected in pins.items():
        p = cache/name
        if not p.is_file() or p.is_symlink():
            return False
        raw = read(p,128*MiB)
        require(digest(raw)==expected,"dependency hash mismatch")
        if destination is not None:
            create(destination/name,raw)
    return True


def proposal(profile, revision, cache, nonce):
    require(re.fullmatch("[a-f0-9]{32}",nonce), "plan nonce")
    env = observe(profile)
    require(revision == env["revision"], "checkout differs from requested revision")
    git("merge-base", "--is-ancestor", BASE, revision)
    current = read(Path(__file__).resolve())
    require(current == git("show", revision+":tools/asc_lab.py"), "runner not at requested revision")
    deps=dependencies(profile)
    blocks=[]
    if profile != "inventory":
        if env["interpreter"]!=PIN or env["implementation"]!="CPython" or env["free_threaded"]:
            blocks.append("standard CPython "+PIN+" required")
        if env["architecture"]!="x86_64" or env["os"]!="debian" or env["release"]!="13":
            blocks.append("initial developer platform is Debian 13 x86-64")
        if not all(p.is_file() for p in (Path(BWRAP), *binaries(profile))):
            blocks.append("missing platform tools")
        if not inputs(profile,cache,deps):
            blocks.append("missing separately acquired pinned cache")
        if profile=="r45" and git("ls-tree","HEAD","asc/exact_factor.py","tests/test_exact_factor.py").count(b"\n")!=2:
            blocks.append("R45 developer branch not incorporated")
    if profile!="inventory" and not blocks:
        try:
            env["python_base"]=python_base()
        except (OSError,ValueError):
            blocks.append("dedicated relocatable CPython base unavailable")
    return dict(schema="ASC-LAB-PLAN-1",scope=SCOPE,profile=profile,description=PROFILES[profile],
                runner=digest(current),nonce=nonce,environment=env,artifacts=deps,limits=LIMITS,
                blockers=blocks,steps=commands(profile,revision))


def authorize(raw,approval,cache):
    require(digest(raw)==approval,"plan hash not approved")
    p=checked(raw)
    trusted=proposal(p["profile"],p["environment"]["revision"],cache,p["nonce"])
    require(encode(trusted)==raw,"recomputed local plan mismatch")
    return trusted


# Linux x86-64 classic BPF. Refuse foreign syscall tables, sockets and io_uring.
# A dedicated, nonprivileged VM and a reviewed installer are still required.
def network_filter():
    def ins(code, value, yes=0, no=0):
        return struct.pack("=HBBI",code,yes,no,value)
    deny=ins(6,0x50001)  # SECCOMP_RET_ERRNO | EPERM
    code=ins(32,4)+ins(21,0xc000003e,1)+deny+ins(32,0)+ins(53,0x40000000,0,1)+deny
    for nr in (*range(41,56),101,165,166,272,288,299,307,308,310,311,321,425,426,427,438):
        code+=ins(21,nr,0,1)+deny
    return code+ins(6,0x7fff0000)


def loopback_filter():
    """Fresh network namespace only. Deny raw, netlink and named UNIX sockets."""
    def op(code,value,yes=0,no=0):
        return struct.pack("=HBBI",code,yes,no,value)
    deny=op(6,0x50001)
    allow=op(6,0x7fff0000)
    code=op(32,4)+op(21,0xc000003e,1)+deny+op(32,0)+op(53,0x40000000,0,1)+deny
    # socket(AF_INET or AF_INET6, STREAM or DGRAM), socketpair(AF_UNIX, STREAM).
    for nr,domains,types in [(41,(2,10),(1,2)),(53,(1,),(1,))]:
        body=op(32,16)
        for i,family in enumerate(domains):
            body+=op(21,family,len(domains)-i)
        body+=deny+op(32,24)+op(84,15)
        for kind in types:
            body+=op(21,kind,0,1)+allow
        body+=deny
        code+=op(21,nr,0,len(body)//8)+body
    for nr in (46,47,101,165,166,272,299,307,308,310,311,321,425,426,427,438):
        code+=op(21,nr,0,1)+deny
    return code+allow


def restrict():
    import resource
    for key,value in ((resource.RLIMIT_CPU,LIMITS["process_cpu_s"]),
                      (resource.RLIMIT_AS,LIMITS["address_bytes"]),
                      (resource.RLIMIT_FSIZE,LIMITS["file_bytes"]),
                      (resource.RLIMIT_CORE,0),(resource.RLIMIT_NOFILE,256)):
        resource.setrlimit(key,(value,value))


def materialize(tmp,revision,profile,cache,pins):
    """Use exact Git objects, no local config, hooks, worktree debris or private caches."""
    repo=tmp/"src"
    repo.mkdir()
    git("init","--quiet","--template=",cwd=repo)
    pack=tmp/"source.pack"
    with pack.open("xb") as f:
        sp.run([GIT,"--no-replace-objects","pack-objects","--stdout","--revs","--threads=1"],
               cwd=ROOT,env=ENV,input=(revision+"\n").encode(),stdout=f,stderr=sp.DEVNULL,
               check=True,timeout=30,preexec_fn=restrict)
    with pack.open("rb") as f:
        sp.run([GIT,"index-pack","--stdin"],env=ENV,cwd=repo,stdin=f,stdout=sp.DEVNULL,
               stderr=sp.DEVNULL,check=True,timeout=30,preexec_fn=restrict)
    entries=git("ls-tree","-r","-l",revision,cwd=repo).splitlines()
    require(len(entries)<=4096 and all(x.startswith((b"100644 blob ",b"100755 blob ")) for x in entries)
            and sum(int(x.split()[3]) for x in entries)<128*MiB,"unsupported source tree")
    git("checkout","-q","--detach",revision,cwd=repo)
    require(git("rev-parse","HEAD",cwd=repo).decode().strip()==revision,"snapshot")
    (tmp/"cache").mkdir()
    require(inputs(profile,cache,pins,tmp/"cache"),"dependency copy")
    (tmp/"art").mkdir()
    return python_base(tmp/"python")


def python_base(pyroot=None):
    # Only a dedicated, clean, relocatable CPython base. Exclude third-party packages.
    prefix=Path(sys.base_prefix).resolve()
    require(prefix not in (Path("/"),Path("/usr"),Path("/usr/local"))
            and Path(sys.executable).resolve()==prefix/"bin/python3.14","dedicated Python prefix required")
    library=prefix/"lib/python3.14"
    hashes={}
    seen=0
    for item in [prefix/"bin/python3.14",prefix/"lib/libpython3.14.so.1.0",*library.rglob("*")]:
        key=item.relative_to(prefix)
        if set(key.parts)&{"site-packages","dist-packages","__pycache__","test","idlelib","tkinter"}:
            continue
        require(not item.is_symlink(),"unexpected symlink in Python base")
        if item.is_dir() or item.suffix in {".pyc",".pyo"}:
            continue
        require(item.is_file(),"Python file missing")
        seen+=item.stat().st_size
        require(seen<=512*MiB,"Python staging limit")
        if pyroot is not None:
            dest=pyroot/key
            dest.parent.mkdir(exist_ok=True,parents=True)
            shutil.copy(item,dest)
            item=dest
        hashes[str(key)]=digest(read(item,128*MiB))
    return digest(encode(hashes))



GUARD = """import os,socket,sys,json,resource,time
def need(cond):
    if not cond: raise SystemExit(125)
need(os.geteuid()!=0 and not os.path.exists('/home') and not os.path.exists('/root'))
need(not (set(os.environ)-set(sys.argv[1].split(','))-{'LC_CTYPE','PWD'}))
local=sys.argv[2]!="DENY"
if local:
    need(os.stat('/proc/self/ns/net').st_ino!=int(sys.argv[2]))
    with open('/proc/net/dev') as f:
        need([line.split(':')[0].strip() for line in f if ':' in line]==['lo'])
    blocked=(socket.AF_NETLINK,socket.AF_PACKET,socket.AF_UNIX)
else:
    blocked=(socket.AF_INET,socket.AF_INET6,socket.AF_UNIX)
for family in blocked:
    try:
        s=socket.socket(family)
    except OSError as exc:
        need(exc.errno==1)
    else:
        s.close()
        raise SystemExit(125)
with open('/proc/self/stat') as f:
    fields=f.read().rsplit(')',1)[1].split()
with open('/proc/self/status') as f:
    status=dict(l.split(':',1) for l in f if ':' in l)
need(int(status['CapEff'],16)==0 and int(status['NoNewPrivs'])==1)
data=dict(pid=os.getpid(),parent=os.getppid(),start=int(fields[19]),network_denials=3,
          cpu=resource.getrlimit(resource.RLIMIT_CPU)[0],memory=resource.getrlimit(resource.RLIMIT_AS)[0],
          unprivileged=True,guard_ns=time.monotonic_ns(),network="LOCAL_NAMESPACE" if local else "DENY")
print(json.dumps(data,sort_keys=True),file=sys.stderr,flush=True)
os.execv(sys.argv[3],sys.argv[3:])
"""


def wrap(tmp,profile,cmd,gate,info,filter_fd):
    params=[BWRAP,"--unshare-user","--unshare-pid","--unshare-ipc","--unshare-uts",
            "--die-with-parent","--cap-drop","ALL","--hostname","asc-lab",
            "--block-fd",str(gate),"--info-fd",str(info),"--seccomp",str(filter_fd),
            "--dev","/dev","--proc","/proc","--size",str(LIMITS["tmpfs_bytes"]),"--tmpfs","/tmp",
            "--ro-bind",str(tmp/"src"),"/src","--ro-bind",str(tmp/"cache"),"/cache",
            "--ro-bind",str(tmp/"python"),"/opt/asc","--bind",str(tmp/"art"),"/art",
            "--symlink","usr/lib","/lib","--symlink","usr/bin","/bin",
            "--symlink","/usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2","/lib64/ld-linux-x86-64.so.2",
            "--chdir","/src"]
    for path in [*binaries(profile),Path("/etc/os-release"),Path("/etc/debian_version")]:
        source=path.resolve()
        if profile=="r41" and CONTROL_STAGE not in cmd and path.name in CONTROL:
            source=tmp/"art"/"control"/path.name
            require(source.resolve()==source and digest(read(source,4*MiB))==CONTROL[path.name],
                    "R41 isolated control library")
        params.extend(["--ro-bind",str(source),str(path)])
    mode="DENY"
    if profile==NET:
        params.insert(1,"--unshare-net")
        mode=str(os.stat("/proc/self/ns/net").st_ino)
    return [*params,"--remount-ro","/","--",PY,"-I","-B","-S","-c",GUARD,",".join(ENV),mode,*cmd]


def process(pid):
    fields=Path(f"/proc/{pid}/stat").read_text().rsplit(")",1)[1].split()
    return dict(pid=pid,parent=int(fields[1]),start=int(fields[19]))


def context(randomness,namespace):
    # Per-report pseudonyms prevent exposing a stable host boot ID.
    boot=Path("/proc/sys/kernel/random/boot_id").read_bytes()
    return digest(randomness+boot+str(namespace).encode())


def check_identity(identity,launch,known):
    require(identity["launch"]==launch and launch not in known,"launch registration")
    wrapper,init,child=(identity[key] for key in ("wrapper","init","child"))
    for row in (wrapper,init,child):
        require(all(type(row[k]) is int and row[k]>0 for k in ("pid","parent","start")),"start identity")
    require(init["parent"]==wrapper["pid"] and wrapper["parent"]==identity["supervisor"]
            and child["parent"]==1 and child["pid"]>1,"parent association")
    require(re.fullmatch("[0-9a-f]{64}",identity["outer"])
            and re.fullmatch("[0-9a-f]{64}",identity["inner"])
            and identity["inner"]!=identity["outer"],"namespace")
    require(child["network_denials"]==3 and child["cpu"]==LIMITS["process_cpu_s"]
            and child["memory"]==LIMITS["address_bytes"] and child["unprivileged"] is True,"entry checks")
    token=(identity["outer"],wrapper["pid"],wrapper["start"],identity["inner"],
           init["pid"],init["start"],child["pid"],child["start"])
    require(token not in known,"replayed creation context")
    known.update([launch,token])


def collect(p,deadline,buffers,cap):
    streams=[p.stdout,p.stderr]
    while streams:
        left=deadline-time.monotonic()
        if left<=0:
            raise TimeoutError
        for stream in select.select(streams,[],[],left)[0]:
            raw=os.read(stream.fileno(),65536)
            if not raw:
                streams.remove(stream)
                continue
            dst=buffers[int(stream is p.stderr)]
            dst.extend(raw)
            if len(dst)>cap:
                del dst[cap:]
                raise OverflowError("stream limit")
    p.wait(timeout=max(0,deadline-time.monotonic()))


def group_gone(group):
    try:
        os.killpg(group,0)
    except ProcessLookupError:
        return True
    return False


def close_group(p):
    if p.poll() is None or not group_gone(p.pid):
        try:
            os.killpg(p.pid,signal.SIGKILL)
        except ProcessLookupError:
            pass
    p.wait(timeout=5)
    for stream in (p.stdout,p.stderr):
        if stream:
            stream.close()
    for _ in range(40):
        if group_gone(p.pid):
            return True
        time.sleep(.025)
    return False


def handshake(fd,deadline):
    """Bound a possibly fragmented JSON object without waiting for EOF on a blocked init."""
    raw=bytearray()
    cutoff=min(deadline,time.monotonic()+5)
    while len(raw)<4096:
        if not select.select([fd],[],[],max(0,cutoff-time.monotonic()))[0]:
            raise TimeoutError("namespace handshake")
        part=os.read(fd,4096-len(raw))
        if not part:
            require(not raw,"truncated handshake")
            return None
        raw.extend(part)
        try:
            obj=json.loads(raw)
        except json.JSONDecodeError:
            continue
        except RecursionError as exc:
            raise ValueError('malformed handshake') from exc
        require(type(obj) is dict and all(type(obj.get(k)) is int and obj[k]>0
                for k in ("child-pid","pid-namespace")),"isolation evidence")
        return obj
    raise ValueError("oversized handshake")


def stage(trace):
    """Last confirmed boundary. A missing observation does not identify a cause."""
    for key,label in [
            ("work","MATHEMATICAL_EXECUTION"),("script","PROGRAM_ENTRY"),
            ("interpreter","INTERPRETER_STARTED"),("guard","GUARD_PASSED_BEFORE_INTERPRETER_OBSERVATION"),
            ("released","BEFORE_VERIFIED_ENTRY"),("created","ISOLATION_SETUP")]:
        if key in trace:
            return label
    return "NO_PROCESS_CREATION_CONFIRMED"


def milestones(row,stderr):
    trace=dict(row["trace"])
    lines=stderr.splitlines()
    if lines:
        try:
            data=json.loads(lines[0])
        except ValueError:
            data=None
        if isinstance(data,dict) and type(data.get("guard_ns")) is int:
            trace["guard"]=data["guard_ns"]
    for name,ts in re.findall(rb"(?m)^ASC-LAB (interpreter|script|work) (\d+)$",stderr):
        key=name.decode()
        require(key not in trace,"duplicate milestone")
        trace[key]=int(ts)
    order=["created","isolation","released","guard","interpreter","script","work"]
    present=[k for k in order if k in trace]
    require(present==order[:len(present)] and list(trace)==present and
            all(type(t) is int for t in trace.values()),"startup order")
    points=[row["started_ns"],*trace.values(),row["started_ns"]+row["wall_ns"]]
    require(points==sorted(points),"startup times")
    return dict(last_confirmed=stage(trace),elapsed_ns={k:v-points[0] for k,v in trace.items()})


# Record interpreter and program entry without editing any mathematical source.
# The only paths supplied to this wrapper are the three registered symbolic scripts.
ENTER = """import sys,time
def stamp(key):
    # unittest writes a prefix before entering the first test. Frame every marker.
    print(file=sys.stderr)
    print('ASC-LAB',key,time.monotonic_ns(),file=sys.stderr,flush=True)
stamp('interpreter')
import runpy,os
target=sys.argv[1]
paths=(target,os.path.abspath(target))
sys.argv=sys.argv[1:]
def watch(frame,event,arg):
    if event=='call' and frame.f_code.co_filename in paths:
        name=frame.f_code.co_name
        if name=='<module>':
            stamp('script')
        if name=='main' or name.startswith('test_'):
            sys.setprofile(None)
            stamp('work')
sys.setprofile(watch)
runpy.run_path(target,run_name='__main__')
"""


def launch(tmp,profile,step,launch_id,deadline,nonce):
    """Hold bwrap's namespace init until its outer identity and parent have been sampled."""
    streams=[bytearray(),bytearray()]
    started=time.monotonic_ns()
    row=dict(name=step["name"],started_ns=started,reason="LAUNCH_FAILED",exit=None,cleanup=False)
    ident=dict(launch=launch_id,supervisor=os.getpid(),outer=context(nonce,os.stat("/proc/self/ns/pid").st_ino))
    child=None
    row["trace"]={}
    gate,release=os.pipe()
    info,announce=os.pipe()
    fds={gate,release,info,announce}
    try:
        env=ENV.copy()
        if profile in {"r41","foundation","foundation_offline","local_controls"}:
            env["GIT_ALLOW_PROTOCOL"]="file"
        with tempfile.TemporaryFile() as guard:
            guard.write(loopback_filter() if profile==NET else network_filter())
            guard.seek(0)
            child=sp.Popen(wrap(tmp,profile,step["command"],gate,announce,guard.fileno()),
                           cwd=tmp,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.PIPE,env=env,
                           pass_fds=(gate,announce,guard.fileno()),start_new_session=True,
                           preexec_fn=restrict)
        row["trace"]["created"]=time.monotonic_ns()
        for fd in (gate,announce):
            os.close(fd)
            fds.remove(fd)
        meta=handshake(info,deadline)
        if meta:
            row["trace"]["isolation"]=time.monotonic_ns()
            ident.update(wrapper=process(child.pid),init=process(meta["child-pid"]),
                         inner=context(nonce,meta["pid-namespace"]))
            require(ident["init"]["parent"]==child.pid,"child ancestry")
            row["trace"]["released"]=time.monotonic_ns()
            os.write(release,b"1")
        collect(child,deadline,streams,LIMITS["each_stream_bytes"])
        row["exit"]=child.returncode
        require(meta and streams[1],"isolation unavailable")
        ident["child"]=json.loads(bytes(streams[1]).splitlines()[0])
        row.update(identity=ident,reason="COMPLETED" if child.returncode==0 else "COMMAND_FAILED")
    except KeyboardInterrupt:
        row["reason"]="INTERRUPTED"
    except (TimeoutError,sp.TimeoutExpired):
        row["reason"]="TIME_LIMIT"
    except OverflowError:
        row["reason"]="OUTPUT_LIMIT"
    except (OSError,ValueError,KeyError,IndexError,sp.SubprocessError) as exc:
        row["error_type"]=type(exc).__name__
        if isinstance(exc,OSError):
            row["errno"]=exc.errno
        row["reason"]="ISOLATION_OR_START_FAILED"
    finally:
        if child is not None:
            row["cleanup"]=close_group(child)
            row["exit"]=child.returncode
        for fd in fds:
            os.close(fd)
    row["wall_ns"]=time.monotonic_ns()-started
    try:
        row["startup"]=milestones(row,bytes(streams[1]))
    except ValueError:
        row.update(reason="INVALID_MILESTONES",startup=dict(last_confirmed="UNKNOWN"))
    return row,[bytes(v) for v in streams]


def registration(plan_sha, plan, attempt):
    require(re.fullmatch("[0-9a-f]{32}",attempt),"attempt identity")
    return dict(plan_sha256=plan_sha,attempt=attempt,launches=[
        digest(encode([plan_sha,attempt,i,step])) for i,step in enumerate(plan["steps"])])


BLOCKED_SOCKETS = (
    "test_windows_control_filter.ControlFilterTests.test_rejects_missing_listen_and_non_loopback_targets",
    "test_windows_default_net.DefaultNetworkTests."
    "test_peer_session_returns_only_bounded_receivers_and_checks_commands_in_order",
)


LOCAL_TESTS = (*BLOCKED_SOCKETS,
    "test_windows_default_net.DefaultNetworkTests."
    "test_live_delivery_fails_candidate_and_missing_topology_never_opens_routed_sockets",
    "test_windows_default_net.DefaultNetworkTests."
    "test_native_or_mapped_filter_ids_require_controller_endpoint_and_same_window",
)
PREVIOUS = "bf5124520a8114b7dba425a702e4d961e4b8137b1a05ebaab8e479f7413e516f"
ADDED = {"test_asc_lab.LaboratoryControls.test_"+suffix for suffix in (
    "local_intent", "scope_separation", "coverage_rejects_overlap_or_loss",
    "coverage_requires_both", "no_host_network_fallback", "fragmented_handshake",
    "malformed_handshake", "startup_stages", "startup_misordering", "split_result_binding",
)}
NET = "local_controls"
OFFLINE = "foundation_offline"


def inventory_digest(names):
    return digest(("\n".join(sorted(names))+"\n").encode())


def partition(names):
    ids=set(names)
    require(len(names)==len(ids) and ADDED<=ids and set(LOCAL_TESTS)<=ids
            and inventory_digest(ids-ADDED)==PREVIOUS, "unregistered discovery")
    return sorted(ids-set(LOCAL_TESTS)), sorted(LOCAL_TESTS)


def split_test(profile):
    """Run inside the restricted child. Only the four registered controls use loopback."""
    import unittest
    loader=unittest.TestLoader()
    if profile==OFFLINE:
        suite=loader.discover("tests")
    else:
        require(profile==NET,"split profile")
        sys.path.insert(0,"/src/tests")
        suite=loader.loadTestsFromNames(LOCAL_TESTS)

    def leaves(node):
        if isinstance(node,unittest.TestSuite):
            for entry in node:
                yield from leaves(entry)
        else:
            yield node

    cases=list(leaves(suite))
    names=[t.id() for t in cases]
    require(not loader.errors and len(set(names))==len(names),"invalid suite")
    if profile==OFFLINE:
        chosen,other=partition(names)
    else:
        require(sorted(names)==sorted(LOCAL_TESTS),"unexpected loopback discovery")
        chosen,other=sorted(LOCAL_TESTS),[]
    ids=set(chosen)
    selected=unittest.TestSuite(t for t in cases if t.id() in ids)
    create(Path("/art/schedule.json"),encode(dict(profile=profile,selected=chosen,deferred=other)))
    # Git emits diagnostics to stderr within an individual test. Keep its exact bytes
    # separate from discovery results. Reject extra or malformed test outcomes.
    result=unittest.TextTestRunner(verbosity=2,stream=sys.stdout).run(selected)
    raise SystemExit(0 if result.wasSuccessful() and result.testsRun==len(ids) else 1)


def split_result(profile,log,raw):
    schedule=checked(raw)
    ids=schedule["selected"]
    other=schedule["deferred"]
    if profile==OFFLINE:
        require((ids,other)==partition(ids+other),"partition mismatch")
    else:
        require(profile==NET and ids==sorted(LOCAL_TESTS) and other==[],"network partition mismatch")
    require(schedule["profile"]==profile,"schedule scope")
    lines=re.findall(r"(?m)^test_\w+ \(([\w.]+)\) \.\.\. (.+)$",log.decode())
    count=re.search(rb"(?m)^Ran (\d+) tests? in ",log)
    final=re.search(rb"(?m)^OK(?: \(skipped=(\d+)\))?\s*\Z",log)
    skipped=sum(status.startswith("skipped ") for _,status in lines)
    require(sorted(t for t,_ in lines)==ids and count and int(count[1])==len(ids)
            and final and int(final[1] or 0)==skipped and skipped<len(ids)
            and all(s=="ok" or s.startswith("skipped ") for _,s in lines),"incomplete split")
    return dict(tests=len(ids),skip=skipped,passed=len(ids)-skipped,deferred=other,
                executed_sha256=inventory_digest(ids),schedule_sha256=digest(raw))


def reconcile(offline,local):
    p,a=offline
    q,b=local
    require(p["profile"]==OFFLINE and q["profile"]==NET and p["environment"]==q["environment"]
            and p["runner"]==q["runner"],"different profiles or execution environments")
    require(a["status"]=="PASS","offline run incomplete")
    first=a["steps"][-1]["results"]
    require(first["deferred"]==sorted(LOCAL_TESTS),"unexpected deferral")
    result=dict(coverage="HOLD",revision=p["environment"]["revision"],tree=p["environment"]["tree"],
                offline_tests=first["tests"],offline_skips=first["skip"],network_status=b["status"],
                pending=sorted(LOCAL_TESTS),discovered=first["tests"]+len(LOCAL_TESTS),
                scope="PROFILE_ACCOUNTING_ONLY")
    if b["status"]=="PASS":
        second=b["steps"][-1]["results"]
        require(second["tests"]==len(LOCAL_TESTS) and not second["skip"]
                and second["executed_sha256"]==inventory_digest(first["deferred"]),"control coverage")
        result.update(coverage="COMPLETE_WITH_REPORTED_SKIPS",pending=[])
    return result


def loopback_intent(profile,approval):
    require((profile==NET)==approval,"use --allow-isolated-loopback only for local_controls")


def socket_hold(stderr):
    """Classify only these two known denials. Preserve all evidence and the failed exit."""
    log=stderr.decode("utf-8",errors="replace")
    total=re.search(r"(?m)^Ran (\d+) tests in ",log)
    final=re.search(r"(?m)^FAILED \(errors=2, skipped=(\d+)\)\s*\Z",log)
    errors=re.findall(r"(?ms)^ERROR: \w+ \(([\w.]+)\)\n.*?^PermissionError: \[Errno 1\] Operation not permitted$",log)
    if total and final and tuple(errors)==BLOCKED_SOCKETS:
        return dict(tests=int(total[1]),skip=int(final[1]),blocked=errors)
    return None


def summary_for(step, stdout, stderr, records, revision):
    """Check fixed step-specific success conditions. Never infer admission from a zero exit."""
    name=step["name"]
    first,_,log=stderr.partition(b"\n")
    require(json.loads(first)["network_denials"]==3,"missing entry proof")
    result={}
    if name in {NET,OFFLINE}:
        return split_result(name,stdout,records["schedule.json"])
    if name in ("symbolic_benchmarks","symbolic_calculus","matrix_general_reference"):
        if name=="symbolic_benchmarks":
            require(re.search(rb"(?m)^Ran 11 tests in ",log) and re.search(rb"(?m)^OK\s*\Z",log),"benchmark")
            return dict(tests=11,skip=0)
        trial=json.loads(stdout)
        if name=="symbolic_calculus":
            cases=trial["cases"]
            require(trial["trial"]=="ASC-SYMBOLIC-CALCULUS-001" and len(cases)==4 and
                    all(t["status"]=="PASS" and t["observed"]==t["expected"] for t in cases),"calculus")
            return dict(cases=4)
        require(trial["trial"]=="ASC-MATRIX-GENERAL-REFERENCE-001" and trial["cases"]==128 and
                trial["normalized_witnesses_verified"]==43 and trial["status"]=="PASS" and
                trial["fixture_result_sha256"]=="1398d68bebceb8756c5c41b274a6269a0d72b9222fb9e80a2993e3df81cb96e3",
                "matrix")
        return dict(cases=128)
    if "unittest" in step["command"]:
        total=re.search(rb"(?m)^Ran (\d+) tests? in ",log)
        final=re.search(rb"(?m)^OK(?: \(skipped=(\d+)\))?\s*\Z",log)
        require(total and int(total[1])>0 and final,"unittest disposition")
        result.update(tests=int(total[1]),skip=int(final[1] or 0))
        require(result["skip"]<result["tests"],"no tests ran")
        if name=="dev_worker":
            require(result["skip"]==0 and result["tests"]>=21 and
                    re.search(rb"(?m)^test_cancel_during_execution_and_then_run_again .* \.\.\. ok$",log),
                    "lifecycle coverage")
    elif name=="installation":
        raw=records["sdk/qualification.json"]
        receipt=json.loads(raw)
        require(json.loads(stdout)["evidence_sha256"]==digest(raw) and receipt["revision"]==revision
                and receipt["status"]=="PASS" and receipt["uninstall_checked"] is True
                and receipt["identical_builds"]==2 and len(receipt["smoke"]["cases"])==21
                and all(t["passed"] is True and t["malformed"]=="REJECTED" for t in receipt["smoke"]["cases"]),
                "wheel receipt")
        result.update(contracts=21,uninstalled=True)
    elif name=="independent":
        data=json.loads(stdout)
        require(data["contracts"]==21 and data["status"]=="PASS","independent replay")
        result.update(contracts=21)
    elif name=="r41_debian_control":
        require(json.loads(stdout)==CONTROL,"pinned R41 Debian control staging")
        result.update(control_sha256=digest(encode(CONTROL)))
    elif name=="frozen_reference":
        receipt=json.loads(records["reference-qualification.json"])
        require(receipt["status"]=="PASS" and receipt["revision"]==revision
                and receipt["identical_reference_results"]["fingerprint_sha256"]==HISTORICAL,
                "reference identity")
        result.update(fingerprint=HISTORICAL)
    return result


def check_launch(row,stderr,profile):
    child=row["identity"]["child"]
    require(child==json.loads(stderr.splitlines()[0]) and
            child["network"]==("LOCAL_NAMESPACE" if profile==NET else "DENY"),"entry isolation")
    observed=milestones(row,stderr)
    require(observed==row["startup"] and "guard" in observed["elapsed_ns"],"entry milestones")
    if row["name"] in ("symbolic_benchmarks","symbolic_calculus","matrix_general_reference"):
        require(observed["last_confirmed"]=="MATHEMATICAL_EXECUTION","symbolic milestones")


def detail(path, raw):
    create(path,raw)
    return dict(bytes=len(raw),sha256=digest(raw))


def execute(out, plan, approval, cache):
    require(os.geteuid()!=0 and not os.getuid()==0 and sys.platform=="linux","unprivileged Linux only")
    out.mkdir(mode=0o700,exist_ok=False)
    reg=registration(approval,plan,secrets.token_hex(16))
    create(out/"plan.json",encode(plan))
    create(out/"start.json",encode(reg))
    report=dict(schema="ASC-LAB-REPORT-1",binding=reg,scope=SCOPE,boot="NOT_QUALIFIED",
                status="HOLD",reason="INCOMPLETE",steps=[],clean=False,observed_available=memory())
    profile=plan["profile"]
    revision=plan["environment"]["revision"]
    started=time.monotonic()
    deadline=started+LIMITS["plan_wall_s"]
    tmp=None
    try:
        if plan["blockers"]:
            report.update(status="NOT_RUN",reason="PREREQUISITES")
        elif not plan["steps"]:
            report.update(status="PASS",reason="INVENTORY_ONLY")
        else:
            known=set()
            salt=secrets.token_bytes(32)
            with tempfile.TemporaryDirectory(prefix="asc-lab-",dir="/tmp") as td:
                tmp=Path(td)
                report["base_stage"]=materialize(tmp,revision,profile,cache,plan["artifacts"])
                require(report["base_stage"]==plan["environment"]["python_base"],"staged interpreter changed")
                for i,step in enumerate(plan["steps"]):
                    require(time.monotonic()<deadline,"plan timeout")
                    row,streams=launch(tmp,profile,step,reg["launches"][i],
                                       min(deadline,time.monotonic()+LIMITS["step_wall_s"]),salt)
                    report["steps"].append(row)
                    row["files"]={}
                    for suffix,raw in zip(("out","err"),streams,strict=True):
                        key=f"{i:02d}."+suffix
                        row["files"][key]=detail(out/key,raw)
                    records={}
                    for path in step["evidence"]:
                        p=tmp/"art"/path
                        if p.exists():
                            require(p.resolve().is_relative_to(tmp/"art"),"output path")
                            records[path]=read(p,8*MiB)
                            row["files"][p.name]=detail(out/p.name,records[path])
                    if row["reason"]!="COMPLETED" or not row["cleanup"]:
                        report.update(reason=row["reason"] if row["cleanup"] else "CLEANUP",
                                      status="FAIL" if row["reason"]=="COMMAND_FAILED" else "HOLD")
                        if (profile=="foundation" and step["name"]=="*" and row["cleanup"]
                                and row["exit"]==1 and row["reason"]=="COMMAND_FAILED"):
                            blocked=socket_hold(streams[1])
                            if blocked:
                                check_identity(row["identity"],reg["launches"][i],known)
                                row["blocked_controls"]=blocked
                                report.update(status="HOLD",reason="TWO_SOCKET_CONTROLS_DENIED")
                        break
                    check_identity(row["identity"],reg["launches"][i],known)
                    check_launch(row,streams[1],profile)
                    row["results"]=summary_for(step,*streams,records,revision)
                    if profile==NET and row["results"]["skip"]:
                        report.update(status="HOLD",reason="LOOPBACK_PREREQUISITE")
                        break
                else:
                    require(time.monotonic()<=deadline,"plan timeout")
                    report.update(status="PASS",reason="QUALIFIED_PROFILE_ONLY")
    except (OSError,sp.SubprocessError,ValueError,KeyError,IndexError,TypeError,KeyboardInterrupt) as err:
        report.update(status="HOLD",reason="INTERRUPTED" if isinstance(err,KeyboardInterrupt)
                      else "STAGING_OR_EVIDENCE_"+type(err).__name__)
    report["clean"]=tmp is None or not tmp.exists()
    if not report["clean"]:
        report.update(status="HOLD",reason="CLEANUP")
    report["wall_ns"]=round((time.monotonic()-started)*1e9)
    raw=encode(report)
    create(out/"report.json",raw)
    return report,digest(raw)


def verify(out, anchor):
    """Verify local captured bytes under a separately retained report hash. No re-execution."""
    raw=read(out/"report.json")
    require(digest(raw)==anchor,"detached anchor mismatch")
    report=checked(raw)
    rawplan=read(out/"plan.json")
    plan=checked(rawplan)
    reg=checked(read(out/"start.json"))
    require(report["binding"]==reg==registration(digest(rawplan),plan,reg["attempt"]),"plan binding")
    require(report["schema"]=="ASC-LAB-REPORT-1" and plan["schema"]=="ASC-LAB-PLAN-1"
            and report["boot"]=="NOT_QUALIFIED" and report["scope"]==plan["scope"]==SCOPE,"scope")
    revision=plan["environment"]["revision"]
    require(plan["limits"]==LIMITS and plan["steps"]==commands(plan["profile"],revision)
            and digest(read(Path(__file__).resolve()))==plan["runner"],"offline policy")
    known=set()
    allowed={"report.json","plan.json","start.json"}
    held=report["reason"]=="TWO_SOCKET_CONTROLS_DENIED"
    if held:
        require(report["status"]=="HOLD" and plan["profile"]=="foundation","socket hold")
    ok=report["status"]=="PASS" or held
    require(len(report["steps"])<=len(plan["steps"]) and report["status"] in {"PASS","HOLD","FAIL","NOT_RUN"},
            "result shape")
    if ok:
        require(len(report["steps"])==len(plan["steps"]) and report["clean"] is True
                and not plan["blockers"] and report["wall_ns"]<=LIMITS["plan_wall_s"]*10**9,
                "completion")
    for i,row in enumerate(report["steps"]):
        step=plan["steps"][i]
        require(row["name"]==step["name"],"step identity")
        streams=[f"{i:02d}.out",f"{i:02d}.err"]
        keys={*streams,*(Path(rel).name for rel in step["evidence"])}
        require(set(row["files"])<=keys and not allowed.intersection(keys),"evidence names")
        contents={}
        for key,info in row["files"].items():
            contents[key]=read(out/key,LIMITS["each_stream_bytes"] if key in streams else 8*MiB)
            require(info==dict(bytes=len(contents[key]),sha256=digest(contents[key])),"evidence hash")
            allowed.add(key)
        if ok:
            require(row["cleanup"] is True and set(contents)==keys,"step cleanup or files")
            check_identity(row["identity"],reg["launches"][i],known)
            stdout,stderr=[contents[k] for k in streams]
            check_launch(row,stderr,plan["profile"])
            if held and step["name"]=="*":
                blocked=socket_hold(stderr)
                require(blocked and blocked==row["blocked_controls"] and row["exit"]==1
                        and row["reason"]=="COMMAND_FAILED","socket refusal evidence")
                continue
            require(row["exit"]==0 and row["reason"]=="COMPLETED","step failure")
            records={path:contents[Path(path).name] for path in step["evidence"]}
            require(row["results"]==summary_for(step,stdout,stderr,records,revision),"evidence meaning")
            if plan["profile"]==NET:
                require(row["results"]["skip"]==0,"incomplete local controls")
    require({p.name for p in out.iterdir()}==allowed,"unexpected evidence")
    return plan,report


def export(plan, report, anchor):
    """Export fixed fields only. Raw logs, namespace pseudonyms, PIDs and paths stay local."""
    env=plan["environment"]
    require(all(re.fullmatch("[0-9a-f]{40}",env[k]) for k in ("revision","tree")),"Git identity")
    return dict(schema="ASC-LAB-SHARE-1",scope=SCOPE,profile=plan["profile"],status=report["status"],
                revision=env["revision"],tree=env["tree"],plan=report["binding"]["plan_sha256"],
                report_sha256=anchor,steps_completed=sum("results" in r for r in report["steps"]),
                cleanup=report["clean"] is True and all(row.get("cleanup") is True for row in report["steps"]),
                separate_boot="NOT_QUALIFIED",execution_authenticity="UNKNOWN")


def interrupted(signum, frame):
    raise KeyboardInterrupt


def cli():
    p=argparse.ArgumentParser(allow_abbrev=False,description=__doc__)
    mode=p.add_subparsers(dest="op",required=True)
    mode.add_parser("inspect")
    display=mode.add_parser("plan",allow_abbrev=False)
    display.add_argument("profile",choices=PROFILES)
    display.add_argument("--revision",required=True)
    display.add_argument("--cache",type=Path)
    run=mode.add_parser("run",allow_abbrev=False)
    run.add_argument("--plan",type=Path,required=True)
    run.add_argument("--approve",required=True)
    run.add_argument("--out",type=Path,required=True)
    run.add_argument("--allow-isolated-loopback",action="store_true")
    coverage=mode.add_parser("coverage",allow_abbrev=False)
    for label in ("offline","local"):
        coverage.add_argument("--"+label,required=True,type=Path)
        coverage.add_argument("--"+label+"-anchor",required=True)
    run.add_argument("--cache",type=Path)
    for name in ("verify","report","export"):
        item=mode.add_parser(name,allow_abbrev=False)
        item.add_argument("directory",type=Path)
        item.add_argument("--anchor",required=True)
    args=p.parse_args()
    require(sys.platform=="linux" and sys.flags.isolated and sys.flags.no_site and
            sys.flags.dont_write_bytecode and not sys.flags.optimize,"Linux and -I -B -S required")
    if args.op=="inspect":
        obj=dict(profiles=PROFILES,host=observe("inventory"),memory=memory(),scope=SCOPE)
    elif args.op=="plan":
        obj=proposal(args.profile,args.revision,args.cache,secrets.token_hex(16))
    elif args.op=="run":
        plan=authorize(read(args.plan),args.approve,args.cache)
        loopback_intent(plan["profile"],args.allow_isolated_loopback)
        signal.signal(signal.SIGTERM,interrupted)
        report,anchor=execute(args.out,plan,args.approve,args.cache)
        print(json.dumps(dict(status=report["status"],reason=report["reason"],report_sha256=anchor)))
        return 0 if report["status"]=="PASS" else 1
    elif args.op=="coverage":
        obj=reconcile(verify(args.offline,args.offline_anchor),verify(args.local,args.local_anchor))
        sys.stdout.buffer.write(encode(obj))
        return int(obj["coverage"]=="HOLD")
    else:
        plan,report=verify(args.directory,args.anchor)
        if args.op=="report":
            print(plan["profile"],report["status"],report["reason"])
            print("Source",plan["environment"]["revision"]," | Boot NOT_QUALIFIED")
            for blocker in plan["blockers"]:
                print("Missing prerequisite",blocker)
            for row in report["steps"]:
                print(row["name"],row["reason"],row.get("results",row.get("blocked_controls",{})),"cleanup",row["cleanup"])
            return 0
        obj=export(plan,report,args.anchor) if args.op=="export" else dict(
            integrity="PASS",qualification=report["status"],authenticity="UNKNOWN",boot="NOT_QUALIFIED")
    sys.stdout.buffer.write(encode(obj))
    return 0


if __name__=="__main__":
    os.umask(0o077)
    try:
        raise SystemExit(cli())
    except (OSError,sp.SubprocessError,ValueError,TypeError,KeyError,IndexError,RecursionError) as exc:
        print("HOLD",type(exc).__name__,str(exc) if type(exc) is ValueError else "invalid or unavailable input",file=sys.stderr)
        raise SystemExit(2)
