"""Validate ASC foundation metadata, not mathematical correctness."""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc.numerical_arrays import binding
from asc.contracts import unique_object
from asc.developer_acceptance import validate_developer_acceptance
from asc.registry import validate_catalog
from asc.resources import validate_policy
from asc.references import validate_reference_catalog
from asc.reference_artifacts import validate_observed_pins
from asc.reference_acceptance import validate_reference_acceptance
TASK_STATES = {"OPEN", "IN_REVIEW", "PENDING_EXTERNAL_VERIFICATION", "PARTIAL", "BLOCKED", "DONE"}

def load(name, root=ROOT):
    """Read a version-1 JSON state object from the supplied project root."""
    with (root / "state" / name).open(encoding="utf-8") as stream:
        record = json.load(stream)
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise ValueError(f"Unsupported schema: {name}")
    return record

def validate_license_observation(candidate):
    """Check evidence structure, not legal compatibility or authenticity."""
    observation = candidate.get("license_observation")
    if observation is None:
        return False
    if not isinstance(observation, dict):
        raise ValueError("Invalid license observation")
    for key in ("source_commit", "blob_sha"):
        if not isinstance(observation.get(key), str) or not re.fullmatch(r"[0-9a-f]{40}", observation[key]):
            raise ValueError("License evidence requires immutable Git hashes")
    path = observation.get("path")
    if not isinstance(path, str) or not path or path.startswith("/") or ".." in path.split("/"):
        raise ValueError("Invalid license evidence path")
    expected = f"https://github.com/{candidate['repository']}/blob/{observation['source_commit']}/{path}"
    if observation.get("url") != expected:
        raise ValueError("License evidence URL does not match pinned source")
    if observation.get("status") != "TOP_LEVEL_TEXT_REVIEWED":
        raise ValueError("Unrecognized license observation status")
    for key in ("observed_on", "observed_license_family", "limitations"):
        if not isinstance(observation.get(key), str) or not observation[key].strip():
            raise ValueError("Incomplete license observation")
    return True

def validate_runtime(root, candidates):
    """Validate the candidate runtime coverage and provisional-target boundary."""
    runtime = load("runtime.json", root)
    target = runtime.get("development_target")
    if not isinstance(target, str) or not re.fullmatch(r"3\.\d+\.\d+", target):
        raise ValueError("An exact stable Python version is required")
    if (root / ".python-version").read_text(encoding="utf-8").strip() != target:
        raise ValueError("Runtime pin mismatch")
    if runtime.get("implementation") != "CPython" or runtime.get("architecture") != "x64" or runtime.get("free_threaded") is not False or runtime.get("release_level") != "final":
        raise ValueError("Unsupported provisional interpreter profile")
    if runtime.get("target_status") != "PROVISIONAL_MAXIMUM_COMPATIBILITY_TARGET" or runtime.get("full_dependency_compatibility") != "NOT_VERIFIED" or runtime.get("approved_dependencies") != 0:
        raise ValueError("Foundation must not certify an untested dependency stack")
    observations = runtime["candidate_observations"]
    seen = [r["repository"] for r in observations]
    if len(set(seen)) != len(seen) or set(seen) != {c["repository"] for c in candidates}:
        raise ValueError("Incomplete runtime candidate coverage")
    valid = {"DECLARED_OR_WHEEL_EVIDENCE", "METADATA_PERMITS_UNCONFIRMED", "SEPARATE_RUNTIME_REQUIRED", "PLATFORM_RESOLUTION_REQUIRED"}
    if not all(r["status"] in valid and r["execution"] == "NOT_RUN" and r["source"].startswith("https://") and r["limitations"].strip() for r in observations):
        raise ValueError("Invalid candidate runtime evidence")
    return len(observations)

def validate_backend_profiles(root, candidates):
    """Validate non-executable profile grouping and exact candidate coverage."""
    registry = load("backend_profiles.json", root)
    runtime = load("runtime.json", root)
    if registry.get("policy") != "LANGUAGE_NEUTRAL_BEST_FIT" or registry.get("status") != "PROPOSED_PROFILES_NOT_EXECUTABLE" or registry.get("orchestration_runtime") != "state/runtime.json":
        raise ValueError("Backend policy mismatch")
    profiles = registry["profiles"]
    ids = [p["id"] for p in profiles]
    if not profiles or len(set(ids)) != len(ids):
        raise ValueError("Invalid or duplicate backend profile")
    expected = {r["repository"]: r["runtime"] for r in runtime["candidate_observations"]}
    assigned = {}
    for p in profiles:
        if not p.get("languages") or not all(isinstance(x, str) and x.strip() for x in p["languages"]) or not p.get("purpose"):
            raise ValueError("Incomplete profile rationale")
        if p.get("selection_status") != "CANDIDATE_GROUPING" or p.get("approved") is not False or p.get("execution_enabled") is not False or p.get("runtime_pin") is not None or p.get("dependency_lock") is not None or p.get("compatibility") != "NOT_VERIFIED" or p.get("isolation") != "REQUIRED_BEFORE_EXECUTION":
            raise ValueError("Unapproved profile promotion")
        if not p.get("candidate_repositories"):
            raise ValueError("Empty candidate profile")
        for repo in p["candidate_repositories"]:
            if repo in assigned or repo not in expected or p["runtime_kind"] != expected[repo]:
                raise ValueError("Invalid candidate profile assignment")
            assigned[repo] = p["runtime_kind"]
    if set(assigned) != {c["repository"] for c in candidates}:
        raise ValueError("Incomplete backend candidate coverage")
    return len(profiles)

def validate_symbolic_trial(root):
    """Validate the pinned trial scope, identities and hash lock."""
    trial = load("symbolic_trial.json", root)
    if trial.get("status") != "TRIAL_ONLY_NOT_APPROVED" or trial.get("production_enabled") is not False or trial.get("profile") != "asc-python-symbolic":
        raise ValueError("Invalid trial promotion")
    if trial.get("runtime") != load("runtime.json", root)["development_target"] or trial.get("lock_path") != "requirements/symbolic-trial.txt":
        raise ValueError("Trial runtime or lock mismatch")
    packages = trial["packages"]
    if [(p["name"], p["version"]) for p in packages] != [("sympy", "1.14.0"), ("mpmath", "1.3.0")]:
        raise ValueError("Unreviewed trial package")
    for p in packages:
        if not re.fullmatch(r"[0-9a-f]{64}", p["sha256"]) or not re.fullmatch(r"[0-9a-f]{40}", p["source_commit"]) or not re.fullmatch(r"[0-9a-f]{40}", p["license_blob"]):
            raise ValueError("Invalid trial artifact provenance")
    expected = {f"{p['name']}=={p['version']} --hash=sha256:{p['sha256']}" for p in packages}
    actual = [line.strip() for line in (root / trial["lock_path"]).read_text(encoding="utf-8").splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if set(actual) != expected or len(actual) != len(expected):
        raise ValueError("Trial lock and registry disagree")
    return len(packages)

# These two recorded synthetic slices authorize only their named downstream development scopes.
FOUNDATION_SLICE = "ASC-011A-STAT-FOUNDATIONS-1"
MEASUREMENT_SLICE = "ASC-012A-SYNTHETIC-MEASUREMENT-1"
SLICE_SOURCES = {
    FOUNDATION_SLICE: ("ASC-WP-011A", "FIXED_DIMENSIONLESS_SYNTHETIC", "statistics.json"),
    MEASUREMENT_SLICE: ("ASC-WP-012A", "FIXED_SYNTHETIC_ONLY", "synthetic_measurement.json"),
}
SLICE_CONSUMERS = {
    "ASC-WP-012A": ("FIXED_SYNTHETIC_MEASUREMENT", {"ASC-WP-011A": FOUNDATION_SLICE}),
    "ASC-WP-013A": ("FIXED_SYNTHETIC_DIRECTED_ADAPTER",
                    {"ASC-WP-011A": FOUNDATION_SLICE, "ASC-WP-012A": MEASUREMENT_SLICE}),
}


def _slice_file(path, max_bytes):
    """Read bounded, duplicate-key-free archived evidence and compute its actual byte identity."""
    try:
        with path.open("rb") as stream:
            raw = stream.read(max_bytes + 1)
    except OSError as exc:
        raise ValueError(f"Missing slice evidence: {path.name}") from exc
    if not 0 < len(raw) <= max_bytes:
        raise ValueError("Invalid slice evidence size")
    record = json.loads(raw, object_pairs_hook=unique_object)
    if type(record) is not dict:
        raise ValueError("Invalid slice evidence object")
    return record, {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def _replay_accepted_statistics(root, result, scored):
    """Replay the registered raw draws, observed scale scores, fitted spectrum and directed events."""
    from tools.synthetic_measurement_trial import score, verify_adapter, verify_measurement
    from tools.verify_statistical_foundations import verify as verify_statistics

    _, stats_identity = _slice_file(root/"trials/statistical_foundations_v1.json", 65536)
    spec, score_identity = _slice_file(root/"trials/synthetic_measurement_v1.json", 65536)
    if (stats_identity["sha256"] != result["fixture_sha256"]
            or score_identity["sha256"] != scored["fixture_sha256"]):
        raise ValueError("Statistical slice replay fixture does not match its registered identity")
    try:
        verify_statistics(result)
        measured = scored["measurement"]
        for split in ("train", "holdout"):
            recomputed = [score(row, spec["scales"]) for row in spec[split]]
            if binding(measured[split]) != binding(recomputed):
                raise ValueError("Measured scores differ from registered item responses")
        verify_measurement(measured, spec)
        # The verifier above regenerated every Philox sample. Feed its actual first
        # X values to the independent event and checkpoint replay.
        uniforms = result["sampling"]["chunks"][0]["samples"]["values"][:16:2]
        verify_adapter(scored["adapter"], uniforms, spec)
    except (KeyError, TypeError, IndexError, ArithmeticError) as exc:
        raise ValueError("Malformed evidence for statistical slice replay") from exc


def validate_accepted_slices(root, record, tasks):
    """Bind bounded statistical transitions to the original two receipts and their shared producer."""
    construction = load("workspace_construction.json", root)
    accepted = record.get("accepted_slices")
    if accepted is None and "interface_statistics" not in construction:
        return set()
    if type(accepted) is not dict or set(accepted) != set(SLICE_SOURCES):
        raise ValueError("Incomplete or unknown accepted statistical slice")

    archive = Path("evidence/interface_statistics_001")
    manifest, identity = _slice_file(root/archive/"manifest.json", 2*1024*1024)
    revision, tree = manifest.get("revision"), manifest.get("tree")
    if (not all(isinstance(x, str) and re.fullmatch(r"[0-9a-f]{40}", x) for x in (revision, tree))
            or manifest.get("schema") != "ASC-NUMERICAL-CYCLE-4" or manifest.get("ordinary_dispatch") is not False
            or manifest.get("execution_authenticity_on_replay") != "UNKNOWN"
            or construction.get("interface_statistics", {}).get("evidence") != {
                "path": (archive/"manifest.json").as_posix(), "producer_revision": revision, "tree": tree, **identity}):
        raise ValueError("Statistical slice archive or producer mismatch")

    receipts = {}
    for name, (packet, scope, filename) in SLICE_SOURCES.items():
        receipt, captured = _slice_file(root/archive/filename, 192*1024)
        if (manifest.get("captures", {}).get(filename) != captured
                or accepted[name] != {"packet": packet, "scope": scope, "producer_revision": revision,
                                      "manifest_sha256": identity["sha256"], "receipt_sha256": captured["sha256"]}):
            raise ValueError("Accepted slice has mismatched packet, scope, source or receipt")
        receipts[name] = receipt

    stats, score = receipts[FOUNDATION_SLICE], receipts[MEASUREMENT_SLICE]
    source, result = stats.get("source", {}), stats.get("result", {})
    fixture = "dc46ad60d686ff65140ca27ee14d8a3d57329c370928464bd8c23e519e529b8f"
    if (stats.get("schema") != "ASC-NATIVE-TRIAL-3" or stats.get("operation") != "statistics"
            or stats.get("status") != "PASS" or stats.get("admission") != "HOLD"
            or stats.get("execution_authenticity") != "UNKNOWN" or source.get("revision") != revision
            or source.get("tree") != tree or source.get("clean") is not True
            or source.get("sha256", {}).get("trials/statistical_foundations_v1.json") != fixture
            or result.get("fixture_sha256") != fixture or result.get("schema") != "ASC-STAT-FOUNDATIONS-RESULT-1"
            or result.get("status") != "PASS" or result.get("scope") != SLICE_SOURCES[FOUNDATION_SLICE][1]
            or result.get("empirical_validation") != "NOT_APPLICABLE" or stats.get("result_sha256") != binding(result)):
        raise ValueError("Invalid synthetic foundations evidence or admission")
    process = stats.get("process", {})
    request_hash = binding({"schema": "ASC-NATIVE-FIXTURE-1", "operation": "statistics"})
    if (process.get("operation") != "statistics" or process.get("code") != "OK"
            or process.get("request_sha256") != request_hash or process.get("bound_sha256") != request_hash
            or process.get("terminal", {}).get("result_sha256") != stats["result_sha256"]):
        raise ValueError("Statistics worker request or result binding mismatch")
    sampling = result.get("sampling", {})
    chunks = sampling.get("chunks")
    if type(chunks) is not list or not chunks or type(chunks[0]) is not dict:
        raise ValueError("Missing statistics sample chunk")
    first = chunks[0]
    if (type(first.get("samples")) is not dict or sampling.get("variables") != ["X", "Y"]
            or first.get("sha256") != binding(first.get("samples"))
            or score.get("chunk_sha256") != first.get("sha256")
            or score.get("uniforms") != first.get("samples", {}).get("values", [])[:16:2]):
        raise ValueError("Measurement uses a different statistics sample")
    if (type(score.get("measurement")) is not dict or set(score["measurement"]) != {
            "train", "holdout", "center", "covariance", "eigenvalue", "loading", "heldout_projection"}
            or score.get("schema") != "ASC-SYNTHETIC-SLICES-1" or score.get("scope") != SLICE_SOURCES[MEASUREMENT_SLICE][1]
            or score.get("source_revision") != revision or score.get("statistics_revision") != revision
            or score.get("source_tree") != tree or score.get("production_enabled") is not False
            or score.get("empirical_validation") != "NOT_RUN"
            or score.get("fixture_sha256") != "ce905dc3922d07e1e1d943122784cdd695f96b93b7bb4e7d2e6f7e43bc1c3cc0"
            or score.get("derivation_sha256") != "c1f3d08e2ed8368faa25c0eff2094bc4930f9b200caf231dc663c402a8d7dde6"
            or score.get("statistics_receipt_sha256") != accepted[FOUNDATION_SLICE]["receipt_sha256"]):
        raise ValueError("Invalid measurement slice source, scope or admission")
    _replay_accepted_statistics(root, result, score)
    if (revision != "c6696e9557c73f6ffd62be5555071aa9c8731cbb"
            or identity["sha256"] != "c0bc27d851a37dd74cb53fbf5cbd2acfe4b9c99b8df66ad77796fd09b710a036"):
        raise ValueError("Scoped downstream transitions require the original accepted R37 archive")

    roadmap = load("statistical_roadmap.json", root)
    gates = roadmap.get("gates", {})
    if (roadmap.get("production_enabled") is not False or roadmap.get("execution_enabled") is not False
            or gates.get("empirical_validation") != "NOT_RUN" or any(gates.get(k) != "HOLD" for k in
                ("empirical_data", "production", "dependency_release", "general_native_dispatch", "untrusted_execution"))):
        raise ValueError("Synthetic slice evidence cannot release admission or empirical holds")
    broad_tasks = {t["id"]:t["status"] for t in tasks if t["id"] in {"ASC-DEV-011", "ASC-DEV-012", "ASC-DEV-013"}}
    if broad_tasks != {name:"PARTIAL" for name in ("ASC-DEV-011", "ASC-DEV-012", "ASC-DEV-013")}:
        raise ValueError("Synthetic slices require unfinished broader statistical tasks")
    return set(accepted)


def validate_resumption(root, development, tasks):
    """Validate work-packet references and explicit historical-evidence scope."""
    record = load("resumption.json", root)
    if development.get("resumption_registry") != "state/resumption.json":
        raise ValueError("Missing resumption registry")
    if record.get("authority") != "NOT_INFERRED_FROM_RECORD":
        raise ValueError("Resumption record must not infer authority")
    packets = record["packets"]
    ids = [p["id"] for p in packets]
    if not packets or len(set(ids)) != len(ids):
        raise ValueError("Duplicate or empty work packets")
    by_id = {p["id"]: p for p in packets}
    unfinished = {t["id"] for t in tasks if t["status"] != "DONE"}
    if {p["task"] for p in packets} != unfinished:
        raise ValueError("Unfinished task coverage mismatch")
    accepted = validate_accepted_slices(root, record, tasks)
    release_dependencies = {"ASC-WP-008A": ["ASC-WP-003A", "ASC-WP-006A", "ASC-WP-005A"],
                            "ASC-WP-009A": ["ASC-WP-008A", "ASC-WP-005A"]}
    for p in packets:
        if p["status"] not in {"READY", "BLOCKED", "HOLD_PRIVATE_SCOPE", "DONE"} or not p["read"] or not p["deliverables"] or not p["acceptance"]:
            raise ValueError("Incomplete work packet")
        if p["id"] in p["depends_on"] or not set(p["depends_on"]) <= set(ids):
            raise ValueError("Unknown or self prerequisite")
        if accepted and p["id"] == "ASC-WP-011A" and p["status"] == "DONE":
            raise ValueError("Foundation slice does not complete its broad packet")
        approved = {}
        target = SLICE_CONSUMERS.get(p["id"])
        if accepted and p["id"] in release_dependencies and p["depends_on"] != release_dependencies[p["id"]]:
            raise ValueError("Statistical transition changed release prerequisites")
        if target and p["depends_on"] != list(target[1]):
            raise ValueError("Statistical packet dependency graph changed")
        if target and accepted:
            scope, approved = target
            if (p.get("ready_scope") != scope or p.get("prerequisite_slices") != approved
                    or not set(approved.values()) <= accepted or p["status"] == "DONE"):
                raise ValueError("Statistical readiness exceeds its accepted slice")
        elif "ready_scope" in p or "prerequisite_slices" in p:
            raise ValueError("Unregistered packet readiness scope")
        if p["status"] == "READY" and any(by_id[x]["status"] != "DONE" and x not in approved for x in p["depends_on"]):
            raise ValueError("Ready packet has unfinished prerequisite")
    def walk(packet_id, ancestors):
        if packet_id in ancestors:
            raise ValueError("Work packet dependency cycle")
        for dep in by_id[packet_id]["depends_on"]:
            walk(dep, ancestors | {packet_id})
    for pid in ids:
        walk(pid, set())
    next_id = record.get("next_packet")
    if next_id not in by_id or by_id[next_id]["status"] != "READY" or development.get("next_work_packet") != next_id or development["next_task"] != by_id[next_id]["task"]:
        raise ValueError("Next packet and task state disagree")
    baseline = record["baseline"]
    for key in ("verified_main", "tested_pr_head"):
        if not isinstance(baseline.get(key), str) or not re.fullmatch(r"[0-9a-f]{40}", baseline[key]):
            raise ValueError("Historical baseline must be immutable")
    if baseline["symbolic_trial"]["production_enabled"] is not False:
        raise ValueError("Historical trial is not production approval")
    return len(packets)

def validate_release_decision(root, development):
    """Check trial identity and preserve production-hold boundary."""
    record = load("release_acceptance.json", root)
    trial = load("symbolic_trial.json", root)
    if development.get("release_acceptance_registry") != "state/release_acceptance.json" or development.get("request_validation_status") != "PROTOTYPE_NO_EXECUTION":
        raise ValueError("Missing release or contract state")
    if record.get("trial_id") != trial["id"] or record.get("profile") != trial["profile"] or record.get("decision") != "HOLD_PRODUCTION" or record.get("production_approved") is not False:
        raise ValueError("Invalid release promotion")
    keys = ("name", "version", "source_commit", "sha256", "license_blob")
    if [{k:p[k] for k in keys} for p in record["packages"]] != [{k:p[k] for k in keys} for p in trial["packages"]]:
        raise ValueError("Release decision and trial identity disagree")
    holds = {g["id"] for g in record["gates"] if g["status"] == "HOLD" and g.get("next")}
    if holds != {"PUBLISH_PROVENANCE", "UPSTREAM_RUNTIME_SUPPORT", "EXECUTION_BOUNDARY"}:
        raise ValueError("Missing production hold or next verification")
    return len(record["gates"])

S2_HISTORY = (
    ("ASC-CP-20261208-R36", "spatial_heat"),
    ("ASC-CP-20261208-R37", "interface_statistics"),
    ("ASC-CP-20261208-R38", "nonseparable_copula"),
    ("ASC-CP-20261208-R39", "unequal_diffusivity_student_t"),
    ("ASC-CP-20261209-R40", "reusable_components"),
    ("ASC-CP-20261210-R41", "conditioning_replay"),
    ("ASC-CP-20261213-R42", "sequential_provenance"),
    ("ASC-CP-20261214-R43", "block_conditioning"),
    ("ASC-CP-20261214-R44", "large_conditioning"),
    ("ASC-CP-20261215-R45", "integrated_exact"),
)


def validate_s2_route(construction, stage):
    """Bind the current route to the last accepted run and each historical record to its own checkpoint."""
    history = [{"checkpoint": checkpoint, "link": "state/workspace_construction.json#" + key}
               for checkpoint, key in S2_HISTORY]
    if (stage.get("evidence_history") != history
            or any(construction.get(key, {}).get("checkpoint") != checkpoint for checkpoint, key in S2_HISTORY)):
        raise ValueError("S2 immutable evidence history mismatch")
    if (construction.get("checkpoint") != history[-1]["checkpoint"]
            or stage.get("status") != "VERIFIED_FIXED_REUSABLE_LAYERED_THERMAL"
            or stage.get("latest_evidence") != history[-1]["link"]
            or stage.get("previous_evidence") != history[-2]["link"]):
        raise ValueError("S2 current checkpoint or evidence pointer mismatch")


def validate_interface_checkpoint(root, development, construction, stage):
    """Check the R37 inventory, preregistrations, producer identity and limits of the recorded results."""
    from tools.numerical_cycle import R37_FILES as FILES, identity
    from trials.interface_operations import INTERFACE_OPERATIONS

    run = construction.get("interface_statistics", {})
    archive = root / "evidence/interface_statistics_001"
    checkpoint = "ASC-CP-20261208-R37"
    link = "state/workspace_construction.json#interface_statistics"
    if (run.get("checkpoint") != checkpoint
            or development.get("interface_statistics") != link
            or run.get("scientific_packet") != "ASC-WP-005A" or run.get("statistics_packet") != "ASC-WP-011A"
            or run.get("scope") != "FIXED_TRUSTED_SYNTHETIC_FIXTURES"
            or run.get("readiness_deadline_ms") != 3000 or run.get("readiness_root_cause") != "UNKNOWN"
            or run.get("execution_authenticity_on_replay") != "UNKNOWN"
            or any(run.get(k) != "NOT_RUN" for k in
                   ("empirical_validation", "separately_booted_debian", "fem_execution", "offline_windows_peer"))
            or any(run.get(k) is not False for k in
                   ("formal_alpha_release", "production_enabled", "ordinary_native_dispatch", "untrusted_execution"))):
        raise ValueError("Interface checkpoint or qualification boundary mismatch")

    wanted = {"thermal_interface": ("ecaa81135e90aa33d08031df1e42568b2e172673", "ASC-S2-THERMAL-INTERFACE-1"),
              "thermal_poisson": ("5fe07069d4710ee19d9467467d01867fd6f01b65", "ASC-S2-RESISTANCE-POISSON-1"),
              "statistical_foundations": ("249039f3e8c40395ae37df0ff17fc4b9f963cf67", "ASC-STAT-FOUNDATIONS-1"),
              "synthetic_measurement": ("8bf00838b822a778e41a2feffff5658f8807704f", "ASC-SYNTHETIC-MEASUREMENT-1")}
    registrations = run.get("registrations", {})
    if set(registrations) != set(wanted) or stage.get("additional_fixtures") != [
            wanted[name][1] for name in ("thermal_interface", "thermal_poisson")]:
        raise ValueError("R37 preregistered fixture inventory mismatch")
    for name, (revision, fixture_id) in wanted.items():
        path = f"trials/{name}_v1.json"
        spec, actual = _slice_file(root/path, 65536)
        if (spec.get("id") != fixture_id or registrations[name] != {
                "revision": revision, "fixture": path, "sha256": actual["sha256"]}):
            raise ValueError(f"Wrong fixture or preregistration: {name}")

    manifest, _ = _slice_file(archive/"manifest.json", 2*1024*1024)
    if (set(manifest.get("captures", {})) != set(FILES) or run.get("receipt_count_including_manifest") != 1+len(FILES)
            or (manifest.get("system"), manifest.get("architecture")) != ("Linux", "x86_64")):
        raise ValueError("R37 capture inventory or platform mismatch")
    for filename in FILES:
        try:
            observed = identity(archive / filename)
        except OSError as exc:
            raise ValueError(f"Missing R37 capture: {filename}") from exc
        if manifest["captures"][filename] != observed:
            raise ValueError(f"R37 captured bytes differ: {filename}")
    for op in (*INTERFACE_OPERATIONS, "thermal_poisson"):
        receipt, _ = _slice_file(archive/(op+".json"), 192*1024)
        fixture = registrations["thermal_poisson" if op == "thermal_poisson" else "thermal_interface"]
        source = receipt.get("source", {})
        if (receipt.get("operation") != op or receipt.get("status") != "PASS" or receipt.get("admission") != "HOLD"
                or source.get("revision") != manifest["revision"] or source.get("tree") != manifest["tree"]
                or source.get("clean") is not True or source.get("sha256", {}).get(fixture["fixture"]) != fixture["sha256"]
                or receipt.get("result", {}).get("fixture_sha256") != fixture["sha256"]):
            raise ValueError(f"R37 physics evidence disagrees with the registration or source: {op}")

    packages = "evidence/linux_exact_devkit_001/published_debian_userland.json"
    failed = "evidence/exact_readiness_001_attempts/manifest.json"
    gates = [f"evidence/{name}/manifest.json" for name in
             ("interface_gate_001", "statistics_gate_001", "thermal_poisson_001_gate")]
    if (run.get("linux_installation") != packages or run.get("failed_readiness_measurement") != failed
            or run.get("entry_gate_manifests") != gates or not all((root/path).is_file() for path in gates)
            or development.get("linux_developer_package") != "QUALIFIED_FIXED_EXACT_SDK_UNRELEASED"):
        raise ValueError("R37 independent evidence records missing or mislabelled")
    package, _ = _slice_file(root/packages, 2*1024*1024)
    failure, _ = _slice_file(root/failed, 65536)
    if (package.get("status") != "PASS" or package.get("release") != "UNRELEASED"
            or package.get("uninstall_checked") is not True or package.get("identical_builds") != 2
            or package.get("platform", {}).get("separate_debian_boot") != "NOT_QUALIFIED"
            or failure.get("disposition") != "FAIL" or failure.get("historical_timeout_cause") != "UNKNOWN"):
        raise ValueError("R37 package or historical readiness outcome mismatch")


def validate_nonseparable_checkpoint(root, development, construction, stage):
    """Bind the R38 physical and statistical claims to the retained Linux measurements."""
    from tools.numerical_cycle import R37_FILES, identity
    from tools.verify_gaussian_copula import verify_study as verify_copulas
    from tools.verify_nonseparable_heat import verify_study as verify_heat
    from trials.r38_operations import COPULA_OPERATIONS, NONSEPARABLE_OPERATIONS

    run = construction.get("nonseparable_copula", {})
    checkpoint = "ASC-CP-20261208-R38"
    link = "state/workspace_construction.json#nonseparable_copula"
    archive = Path("evidence/nonseparable_copula_001")
    operations = (*NONSEPARABLE_OPERATIONS, *COPULA_OPERATIONS)
    expected_files = set(R37_FILES) | {op+".json" for op in operations}
    if (run.get("checkpoint") != checkpoint or development.get("nonseparable_copula") != link
            or run.get("scientific_packet") != "ASC-WP-005A" or run.get("statistics_packet") != "ASC-WP-011A"
            or run.get("scope") != "FIXED_TRUSTED_SYNTHETIC_FIXTURES" or run.get("new_operations") != list(operations)
            or run.get("original_downstream_transitions") != "evidence/interface_statistics_001/manifest.json"
            or run.get("readiness_deadline_ms") != 3000 or run.get("readiness_root_cause") != "UNKNOWN"
            or run.get("execution_authenticity_on_replay") != "UNKNOWN"
            or any(run.get(k) != "NOT_RUN" for k in
                   ("empirical_validation", "separately_booted_debian", "fem_execution", "offline_windows_peer"))
            or any(run.get(k) is not False for k in
                   ("formal_alpha_release", "production_enabled", "ordinary_native_dispatch", "untrusted_execution"))):
        raise ValueError("R38 checkpoint, inventory or qualification boundary mismatch")

    producer = "7012cc263ebfdecca0b1b8062a742dfff79f2d69"
    manifest_path = archive/"manifest.json"
    manifest, original = _slice_file(root/manifest_path, 65536)
    if (manifest.get("schema") != "ASC-NUMERICAL-CYCLE-5" or manifest.get("revision") != producer
            or original["sha256"] != "8d3e05fd935b9e2948b144902e77bac0b9ee11c3cb936bb7f83204948b05914d"
            or run.get("evidence") != {"path":manifest_path.as_posix(), "producer_revision":producer,
                                        "tree":manifest.get("tree"), **original}
            or (manifest.get("system"), manifest.get("architecture")) != ("Linux", "x86_64")
            or manifest.get("execution_authenticity_on_replay") != "UNKNOWN" or manifest.get("ordinary_dispatch") is not False
            or set(manifest.get("captures", {})) != expected_files or run.get("receipt_count_including_manifest") != len(expected_files)+1):
        raise ValueError("R38 source or original archive identity mismatch")
    for filename, expected in manifest["captures"].items():
        path = root/archive/filename
        if not path.is_file() or identity(path) != expected:
            raise ValueError(f"Missing or changed R38 capture: {filename}")

    groups = (("nonseparable_heat", "7ed3429e8247523517106e513c3661362e90bb30",
               "ASC-S2-NONSEPARABLE-HEAT-1", NONSEPARABLE_OPERATIONS, verify_heat),
              ("gaussian_copula", "de632dbe76084727f8ce64d6f41364cc8faa26b7",
               "ASC-STAT-GAUSSIAN-COPULA-1", COPULA_OPERATIONS, verify_copulas))
    registrations = run.get("registrations", {})
    if set(registrations) != {name for name, *_ in groups} or stage.get("nonseparable_fixture") != groups[0][2]:
        raise ValueError("R38 preregistration inventory mismatch")
    for name, revision, fixture_id, selectors, verify in groups:
        fixture = f"trials/{name}_v1.json"
        spec, content = _slice_file(root/fixture, 65536)
        if (spec.get("id") != fixture_id or set(spec.get("operations", {})) != set(selectors)
                or registrations[name] != {"id":fixture_id, "revision":revision, "fixture":fixture,
                                           "sha256":content["sha256"]}):
            raise ValueError(f"R38 preregistration mismatch: {name}")
        gate_path = f"evidence/{name}_001_gate/manifest.json"
        gate, gate_identity = _slice_file(root/gate_path, 65536)
        if (run.get("entry_gate_manifests", {}).get(name) != {"path":gate_path, **gate_identity}
                or gate.get("preregistration") != revision or gate.get("fixture_sha256") != content["sha256"]):
            raise ValueError(f"R38 original scientific gate mismatch: {name}")
        results = {}
        for op in selectors:
            receipt, _ = _slice_file(root/archive/(op+".json"), 192*1024)
            result, source = receipt.get("result", {}), receipt.get("source", {})
            digest = binding(result)
            if (receipt.get("schema") != "ASC-NATIVE-TRIAL-4" or receipt.get("status") != "PASS"
                    or receipt.get("admission") != "HOLD" or receipt.get("operation") != op
                    or source.get("revision") != producer or source.get("tree") != manifest["tree"]
                    or source.get("clean") is not True or source.get("sha256", {}).get(fixture) != content["sha256"]
                    or result.get("fixture_sha256") != content["sha256"] or receipt.get("result_sha256") != digest
                    or receipt.get("process", {}).get("terminal", {}).get("result_sha256") != digest):
                raise ValueError(f"R38 result or producer binding mismatch: {op}")
            results[op] = result
        verify(results)

    roadmap = load("statistical_roadmap.json", root)
    trial = roadmap.get("gaussian_copula_trial", {})
    if (trial.get("registration") != groups[1][1] or trial.get("status") != "VERIFIED_FIXED_SYNTHETIC_SLICE"
            or trial.get("evidence") != link or trial.get("operations") != list(COPULA_OPERATIONS)
            or trial.get("sample_pairs_per_operation") != 512 or trial.get("production_enabled") is not False
            or trial.get("empirical_validation") != "NOT_APPLICABLE"):
        raise ValueError("R38 statistical roadmap exceeds the verified copula scope")

    package_path = "evidence/r38_linux_devkit_001/qualification.json"
    package, content = _slice_file(root/package_path, 2*1024*1024)
    attempts_path = "evidence/r38_linux_devkit_001/attempts.json"
    attempts, _ = _slice_file(root/attempts_path, 65536)
    failures = attempts.get("first_attempt", {})
    log_path = Path(package_path).parent/"first_attempt.log"
    if (attempts.get("revision") != producer or failures.get("disposition") != "VIRTUAL_ENVIRONMENT_SETUP_FAILED"
            or not (root/log_path).is_file() or failures.get("log") != {"path":log_path.name, **identity(root/log_path)}
            or attempts.get("second_attempt", {}).get("receipt") != {"path":"qualification.json", **content}):
        raise ValueError("R38 package attempts differ from the original observations")
    platform_path = "evidence/r38_platform_availability/local.json"
    inventory, _ = _slice_file(root/platform_path, 65536)
    if (content["sha256"] != "fb445221714d8a8984ed246d45ad80cc27ea7f887d01c87599117b8b355b243e"
            or package.get("revision") != producer or package.get("status") != "PASS" or package.get("release") != "UNRELEASED"
            or package.get("uninstall_checked") is not True or package.get("identical_builds") != 2
            or package.get("platform", {}).get("separate_debian_boot") != "NOT_QUALIFIED"
            or run.get("linux_installation") != {"path":package_path, "revision":producer, "attempts":attempts_path,
                                                  "wheel_sha256":package.get("wheel", {}).get("sha256"), **content}
            or run.get("platform_availability") != platform_path or inventory.get("separate_debian_boot") != "NOT_RUN"
            or inventory.get("dolfinx_benchmark") != "NOT_RUN" or inventory.get("windows_offline_routed_laboratory") != "NOT_RUN"):
        raise ValueError("R38 installation or platform qualification mismatch")


def validate_unequal_checkpoint(root, development, construction, stage):
    """Bind the fixed thermal and statistical claims to independently replayed, immutable captures."""
    from tools.numerical_cycle import R39_FILES as FILES, R39_OPERATIONS as OPERATIONS, R38_OPERATIONS, identity
    from tools.verify_student_t_copula import verify_study as verify_student
    from tools.verify_unequal_diffusivity import verify_study as verify_heat
    from trials.unequal_copula_operations import STUDENT_T_FAMILY_OPERATIONS, UNEQUAL_OPERATIONS

    producer, tree = "05f172201fbc6dc42d31d56e275f6f1ec2a4d3b3", "226a0a55259e26a58c2f137e8d09be305213736a"
    preregistration = "6ce8d915147114e2ae5ccf16cea72f370aa80932"
    base = Path("evidence/unequal_diffusivity_student_t_001")
    run = construction.get("unequal_diffusivity_student_t", {})
    link = "state/workspace_construction.json#unequal_diffusivity_student_t"
    if (run.get("checkpoint") != "ASC-CP-20261208-R39" or development.get("unequal_diffusivity_student_t") != link
            or stage.get("unequal_diffusivity_fixture") != "ASC-S2-UNEQUAL-DIFFUSIVITY-1"
            or run.get("scientific_packet") != "ASC-WP-005A" or run.get("statistics_packet") != "ASC-WP-011A"
            or run.get("scope") != "FIXED_TRUSTED_SYNTHETIC_FIXTURES"
            or run.get("scope_of_verification") != "ORIGINAL_LOCAL_PRODUCER"
            or run.get("new_operations") != [op for op in OPERATIONS if op not in R38_OPERATIONS]
            or run.get("original_downstream_transitions") != "evidence/interface_statistics_001/manifest.json"
            or run.get("readiness_deadline_ms") != 3000 or run.get("readiness_root_cause") != "UNKNOWN"
            or run.get("execution_authenticity_on_replay") != "UNKNOWN"
            or any(run.get(key) != "NOT_RUN" for key in
                   ("empirical_validation", "separately_booted_debian", "fem_execution", "offline_windows_peer"))
            or any(run.get(key) is not False for key in
                   ("formal_alpha_release", "production_enabled", "dependency_admission", "ordinary_native_dispatch",
                    "untrusted_execution"))):
        raise ValueError("R39 checkpoint, registration or qualification scope mismatch")

    def fixed(key, path, anchor, **extra):
        record, measured = _slice_file(root / path, 2*1024*1024)
        if (measured["sha256"] != anchor
                or run.get(key) != {"path": Path(path).as_posix(), **measured, **extra}):
            raise ValueError(f"R39 {key} differs from immutable evidence")
        return record

    registration = fixed("registration", "state/unequal_student_preregistration.json",
                         "ca57a927d0dfcb80063f73dc6d1150a6d10ce1b0dac0d045429a4a3d86928346", revision=preregistration)
    manifest = fixed("evidence", base / "manifest.json", "67718d817278cfa162fd4538dbcbf8373a159cdb5ff0d82fade98f9eef4a70ab", producer_revision=producer, tree=tree)
    sources = fixed("source_binding", "evidence/r39_verification/producer_sources.json", "b19621848fd8adeac85c6ec08353a1d163111c9dbdb6af21b132aa6e8fffdf57")
    local = fixed("verification", "evidence/r39_verification/local.json", "ba0262573d90f24cd2559c578f266786b7a120a0d6b94207152b1ff36e387ab2")
    if (manifest.get("schema") != "ASC-NUMERICAL-CYCLE-6" or manifest.get("revision") != producer
            or manifest.get("tree") != tree or manifest.get("execution_authenticity_on_replay") != "UNKNOWN"
            or manifest.get("ordinary_dispatch") is not False or run.get("receipt_count_including_manifest") != 63
            or (manifest.get("system"), manifest.get("architecture")) != ("Linux", "x86_64")
            or set(manifest.get("captures", {})) != set(FILES)
            or (sources.get("schema"), sources.get("status")) != (
                "ASC-P05-PRODUCER-SOURCE-AUDIT-1", "VERIFIED_BEFORE_CANDIDATE_EXECUTION")
            or sources.get("revision") != producer or sources.get("tree") != tree
            or sources.get("registration") != preregistration
            or sources.get("registration_sha256") != run["registration"]["sha256"]
            or set(sources.get("paths_by_operation", {})) != set(OPERATIONS)
            or (local.get("schema"), local.get("status")) != ("ASC-R39-LOCAL-VERIFICATION-1", "PASS_LOCAL")
            or local.get("revision") != producer or local.get("tree") != tree or local.get("registration") != preregistration):
        raise ValueError("R39 source audit, fixed manifest or local verification identity mismatch")
    for extra in local["independent_checks"].values():
        if identity(root / extra["path"]) != {"bytes": extra["bytes"], "sha256": extra["sha256"]}:
            raise ValueError("R39 independent diagnostic file differs from its measured identity")
    for fixture in registration["files"]:
        name = fixture["destination"]
        if identity(root / name) != {"bytes": fixture["bytes"], "sha256": fixture["sha256"]}:
            raise ValueError(f"R39 immutable fixture mismatch: {name}")
    results = {}
    for filename, expected in manifest["captures"].items():
        if identity(root / base / filename) != expected:
            raise ValueError(f"Missing or changed R39 capture: {filename}")
    for op in OPERATIONS:
        receipt, _ = _slice_file(root / base / (op + ".json"), 192 * 1024)
        hashes = {name: sources["sha256"][name] for name in sources["paths_by_operation"][op]}
        if (receipt.get("schema") != "ASC-NATIVE-TRIAL-5" or receipt.get("operation") != op
                or receipt.get("admission") != "HOLD" or receipt.get("status") != "PASS"
                or receipt.get("source") != {"revision": producer, "tree": tree, "sha256": hashes, "clean": True}
                or receipt.get("result_sha256") != binding(receipt.get("result"))):
            raise ValueError(f"R39 native receipt or producer dependency mismatch: {op}")
        results[op] = receipt["result"]

    heat = verify_heat({op: results[op] for op in UNEQUAL_OPERATIONS})
    student = verify_student({op: results[op] for op in STUDENT_T_FAMILY_OPERATIONS})
    if (heat["status"] != "PASS" or student["status"] != "PASS"
            or (student["sample_pairs"], student["comparisons"]) != (6912, 25)
            or student["empirical_validation"] != "NOT_APPLICABLE" or heat["empirical_validation"] != "NOT_RUN"):
        raise ValueError("R39 independent study acceptance failed")
    registered = load("statistical_roadmap.json", root)["student_t_copula_trial"]
    if (registered.get("status") != "VERIFIED_FIXED_SYNTHETIC_SLICE" or registered.get("registration") != preregistration
            or registered.get("evidence") != link or registered.get("operations") != list(STUDENT_T_FAMILY_OPERATIONS)
            or registered.get("sample_pairs") != 6912 or registered.get("comparisons") != 25
            or registered.get("restored_shards") != 18 or registered.get("production_enabled") is not False
            or registered.get("empirical_validation") != "NOT_APPLICABLE"):
        raise ValueError("R39 statistical roadmap exceeds the fixed synthetic trial")
    package = fixed("linux_installation", "evidence/r39_linux_devkit_001/qualification.json", "801826d45b8f23bf40a9bcae69f348069b2e3bd768387f7ccba9d3aa130a9909",
                    revision=producer, wheel_sha256="ed8d20a7df4b7f22b2d18c80f31e45bff93367654a76aad9aa07d43dbca4770f")
    if (package.get("schema") != "ASC-DEVKIT-QUALIFICATION-1" or package.get("revision") != producer
            or package.get("status") != "PASS" or package.get("release") != "UNRELEASED"
            or package.get("identical_builds") != 2 or package.get("uninstall_checked") is not True
            or package["platform"].get("separate_debian_boot") != "NOT_QUALIFIED"):
        raise ValueError("R39 offline SDK verification scope mismatch")


def validate_component_checkpoint(root, development, construction, stage):
    """Check the R40 stage ordering, native source closure, complete original cycle and independent studies."""
    from tools.numerical_cycle import FILES, OPERATIONS, R39_OPERATIONS, identity
    from trials.layered_elliptical_operations import ELLIPTICAL_OPERATIONS, LAYERED_OPERATIONS
    from tools.verify_elliptical_conditioning import verify_study as verify_elliptical
    from tools.verify_layered_thermal import verify_study as verify_layered

    run = construction.get("reusable_components", {})
    link = "state/workspace_construction.json#reusable_components"
    initial = "bf62c22d21fdd36148cea88b2dc63bbafb5ddf6b"
    steady = "b2546b6f7d6c4040391f3d700d2bc8ee93217c3b"
    transient = "f1f1b8c87b9c220bf1b857e17f644946c4c8a1e8"
    producer = "19aee8d3bac46e9794591beb63f9e2b8880243f3"
    tree = "10b380be8f2662e215b40ee43b2af61ed0c002dd"
    if (run.get("checkpoint") != "ASC-CP-20261209-R40" or development.get("reusable_components") != link
            or run.get("scope") != "FIXED_TRUSTED_SYNTHETIC_FIXTURES"
            or run.get("scope_of_verification") != "ORIGINAL_LOCAL_PRODUCER"
            or (run.get("scientific_packet"), run.get("statistics_packet")) != ("ASC-WP-005A", "ASC-WP-011A")
            or run.get("new_operations") != [op for op in OPERATIONS if op not in R39_OPERATIONS]
            or run.get("receipt_count_including_manifest") != 105
            or run.get("readiness_deadline_ms") != 3000 or run.get("readiness_root_cause") != "UNKNOWN"
            or run.get("execution_authenticity_on_replay") != "UNKNOWN"
            or run.get("original_downstream_transitions") != "evidence/interface_statistics_001/manifest.json"
            or any(run.get(k) != "NOT_RUN" for k in
                   ("empirical_validation", "separately_booted_debian", "fem_execution", "offline_windows_peer"))
            or any(run.get(k) is not False for k in
                   ("dependency_admission", "formal_alpha_release", "production_enabled", "ordinary_native_dispatch",
                    "untrusted_execution"))):
        raise ValueError("R40 checkpoint, qualified scope or hold mismatch")

    def bound(key, path, anchor, **extra):
        data, measured = _slice_file(root / path, 2*1024*1024)
        if measured["sha256"] != anchor or run.get(key) != {"path": path, **measured, **extra}:
            raise ValueError(f"R40 {key} differs from immutable evidence")
        return data

    registry = bound("registration", "state/component_registration_r40.json",
                     "585c50e7686509ad5d6c525d203a79478b4bfc2a1eff66976082718a67b9f1b2", revision=initial)
    additional = bound("transient_registration", "state/layered_transient_registration.json",
                       "892a641aa940b0e59c82c54b0c268a16f345432e7a008317c25b360299927cf3", revision=transient)
    for entry in (*registry["files"], *additional["files"]):
        if identity(root / entry["path"]) != {"bytes": entry["bytes"], "sha256": entry["sha256"]}:
            raise ValueError(f"R40 registered bytes changed: {entry['path']}")
    previous = additional["steady_acceptance"]
    gate = bound("steady_gate", previous["evidence"], previous["sha256"], producer_revision=steady)
    if (previous["producer"] != steady or previous["registration"] != initial
            or gate.get("source", {}).get("revision") != steady or gate.get("operation") != "layered_steady"
            or gate.get("status") != "PASS"):
        raise ValueError("R40 steady producer or preregistration mismatch")
    archive = "evidence/reusable_components_001/"
    manifest = bound("evidence", archive + "manifest.json", "81395a5f1ec7c8d2eef38e1e7f0d4591d355c324635a1521db6fb271870eb1a9", producer_revision=producer, tree=tree)
    audit = bound("source_binding", "evidence/r40_verification/producer_sources.json", "807d65a67fb8c82f3270bf02a1831028cd73b7914f987d29319d78dc3319adb6")
    local = bound("verification", "evidence/r40_verification/local.json", "2fc698d3341ede55e79c0d04e1d20bac73fa05a2d8b6a29d9731eb49a2873a95")
    if (manifest.get("schema") != "ASC-NUMERICAL-CYCLE-7"
            or set(manifest.get("captures", {})) != set(FILES)
            or any(record.get("revision") != producer or record.get("tree") != tree for record in (manifest, audit, local))
            or manifest.get("ordinary_dispatch") is not False or manifest.get("execution_authenticity_on_replay") != "UNKNOWN"
            or (manifest.get("system"), manifest.get("architecture")) != ("Linux", "x86_64")
            or audit.get("schema") != "ASC-R40-PRODUCER-SOURCE-AUDIT-1"
            or (audit.get("registration"), audit.get("transient_registration")) != (initial, transient)
            or audit.get("registration_sha256") != run["registration"]["sha256"]
            or audit.get("transient_registration_sha256") != run["transient_registration"]["sha256"]
            or audit.get("status") != "VERIFIED_BEFORE_CANDIDATE_EXECUTION"
            or set(audit.get("paths_by_operation", {})) != set(OPERATIONS)
            or local.get("schema") != "ASC-R40-LOCAL-VERIFICATION-1" or local.get("status") != "PASS_LOCAL"
            or (local.get("registration"), local.get("transient_registration")) != (initial, transient)
            or local.get("files_including_manifest") != 105 or local.get("scope") != "ORIGINAL_LOCAL_PRODUCER"
            or local.get("production_enabled") is not False or local.get("independent_debian") != "NOT_RUN"):
        raise ValueError("R40 source, manifest or local verification identity mismatch")
    checks = local.get("independent_checks", {})
    if (run.get("development_measurements") != checks.get("development_measurements")
            or not {"development_measurements", "conditional_density", "layered_mutations", "elliptical_mutations",
                    "elliptical_independent", "elliptical_bridge", "historical_recovery", "r39_revalidation"} <= checks.keys()):
        raise ValueError("R40 independent development or scientific measurements missing")
    for row in checks.values():
        if identity(root / row["path"]) != {"bytes": row["bytes"], "sha256": row["sha256"]}:
            raise ValueError("Changed R40 independent measurement: " + row["path"])
    for filename, measured in manifest["captures"].items():
        if identity(root / archive / filename) != measured:
            raise ValueError("Changed R40 native capture: " + filename)
    results = {}
    for op in OPERATIONS:
        raw, _ = _slice_file(root / archive / (op + ".json"), 192 * 1024)
        expected = {path: audit["sha256"][path] for path in audit["paths_by_operation"][op]}
        if (raw.get("schema") != "ASC-NATIVE-TRIAL-6" or raw.get("operation") != op
                or raw.get("source") != {"revision": producer, "tree": tree, "clean": True, "sha256": expected}
                or raw.get("status") != "PASS" or raw.get("admission") != "HOLD"
                or raw.get("result_sha256") != binding(raw.get("result"))):
            raise ValueError("R40 producer, result or admission mismatch: " + op)
        if op in (*LAYERED_OPERATIONS, *ELLIPTICAL_OPERATIONS):
            results[op] = raw["result"]
    heat = verify_layered({op: results[op] for op in LAYERED_OPERATIONS})
    # The immutable local receipt is the original R40 study. This fresh call
    # checks the current verifier on those same capture bytes.
    original = local["elliptical"]
    if binding(original) != "f13f4bd2b9b832d4e316bf693c47bf93b5a3b6e2c4ff07259e6c8b3e7f91cacb":
        raise ValueError("Historical R40 elliptical study identity mismatch")
    statistics = verify_elliptical({op: results[op] for op in ELLIPTICAL_OPERATIONS})
    if (heat.get("status") != "PASS" or statistics.get("status") != "PASS"
            or statistics.get("verifier") != "ASC-ELLIPTICAL-REPLAY-R41A03-1"):
        raise ValueError("Current fixed study compatibility check failed")
    for field in ("comparisons", "sample_rows", "shards", "downstream",
                  "empirical_validation", "production_enabled"):
        if statistics[field] != original[field]:
            raise ValueError("Current elliptical replay differs from R40: " + field)
    result = load("statistical_roadmap.json", root).get("elliptical_conditioning_trial", {})
    if (result.get("status") != "VERIFIED_FIXED_SYNTHETIC_SLICE" or result.get("registration") != initial
            or result.get("evidence") != link or result.get("operations") != list(ELLIPTICAL_OPERATIONS)
            or result.get("restored_shards") != 32 or result.get("comparisons") != 64 or result.get("sample_rows") != 6144
            or result.get("production_enabled") is not False or result.get("empirical_validation") != "NOT_APPLICABLE"):
        raise ValueError("R40 statistical roadmap exceeds the registered study")
    package = bound("linux_installation", "evidence/r40_linux_devkit_001/qualification.json", "73a3ef62601d57d2584bd72416cb16fab785c4a341f7c442a668e853b824b4a5",
                    revision=producer, wheel_sha256="0b9b16871302e3103118820d47c86ac57d23b0cad9e9126aff986712038540bc")
    if (package.get("schema") != "ASC-DEVKIT-QUALIFICATION-1" or package.get("revision") != producer
            or package.get("status") != "PASS" or package.get("release") != "UNRELEASED"
            or package.get("identical_builds") != 2 or package.get("uninstall_checked") is not True
            or package.get("platform", {}).get("separate_debian_boot") != "NOT_QUALIFIED"):
        raise ValueError("R40 offline SDK or independent Debian scope mismatch")


def validate(root=ROOT):
    """Raise ValueError for inconsistent foundation records; return counts."""
    from tools.validate_r46 import read_records, validate_records
    validate_records(read_records(root))
    d = load("development.json", root)
    tasks = load("tasks.json", root)["tasks"]
    caps = load("capabilities.json", root)["capabilities"]
    candidates = load("upstream.json", root)["candidates"]
    ids = [t["id"] for t in tasks]
    if len(set(ids)) != len(ids) or not all(t["status"] in TASK_STATES for t in tasks):
        raise ValueError("Invalid or duplicate task")
    if d["next_task"] not in ids:
        raise ValueError("Unknown next task")
    if d["scientific_runtime"] is not False or caps:
        raise ValueError("Foundation must not assert callable scientific capability")
    repos = [c["repository"] for c in candidates]
    if len(set(repos)) != len(repos) or not all(c["status"] == "CANDIDATE" and c["version"] is None and c["license"] is None and c["review"] == "NOT_RUN" for c in candidates):
        raise ValueError("Invalid candidate status")
    observations = sum(validate_license_observation(c) for c in candidates)
    if not isinstance(d.get("upstream_top_level_inventory_complete"), bool):
        raise ValueError("Missing or invalid inventory completion flag")
    if d["upstream_top_level_inventory_complete"] and (not candidates or observations != len(candidates)):
        raise ValueError("Incomplete declared license inventory")
    if d.get("documentation_access_policy") != "PUBLIC_LINK_COMMENTER" or d.get("private_source_boundary") != "SEPARATE_RESTRICTED_SOURCE_RECORDS" or d.get("contribution_policy") != "PUBLIC_PROPOSALS_MAINTAINER_AUTHORIZED_WRITES":
        raise ValueError("Project disclosure or contribution policy mismatch")
    if d.get("runtime_registry") != "state/runtime.json" or d.get("runtime_compatibility_status") != "PROVISIONAL":
        raise ValueError("Runtime registry mismatch")
    runtime_count = validate_runtime(root, candidates)
    if d.get("backend_profile_registry") != "state/backend_profiles.json" or d.get("execution_contract_status") != "PROPOSED":
        raise ValueError("Backend contract state mismatch")
    profile_count = validate_backend_profiles(root, candidates)
    if d.get("symbolic_trial_registry") != "state/symbolic_trial.json":
        raise ValueError("Missing symbolic trial registry")
    trial_count = validate_symbolic_trial(root)
    packet_count = validate_resumption(root, d, tasks)
    release_gates = validate_release_decision(root, d)
    if d.get('capability_proposal_registry') != 'state/capability_proposals.json' or d.get('capability_discovery_status') != 'PROPOSALS_ONLY_NO_EXECUTION' or d.get('scientific_evidence_contract_status') != 'SCALAR_REFINEMENT_DIMENSION_BOOLEAN_COVARIANCE_PROTOTYPES':
        raise ValueError('Proposal or evidence state mismatch')
    profile_ids = {p['id'] for p in load('backend_profiles.json', root)['profiles']}
    proposal_count = validate_catalog(load('capability_proposals.json', root), profile_ids)
    if d.get('resource_policy_registry') != 'state/resource_policy.json' or d.get('resource_enforcement_status') != 'LINUX_X86_64_DEVELOPER_ONLY' or d.get('result_contract_status') != 'PUBLIC_SYNTHETIC_ONLY_AND_SEPARATE_DEV_WORKER_V1':
        raise ValueError('Invalid result or resource enforcement state')
    if d.get("developer_acceptance_registry") != "state/developer_acceptance.json":
        raise ValueError("Missing developer acceptance decision")
    dev_count = validate_developer_acceptance(load("developer_acceptance.json", root),
                                             load("capability_proposals.json", root))
    resource_policy = validate_policy(load('resource_policy.json', root))
    if d.get('reference_source_registry') != 'state/reference_sources.json' or d.get('reference_data_status') != 'REVIEWED_TRANSCRIPTIONS_ONLY':
        raise ValueError('Reference source state mismatch')
    reference_catalog = load('reference_sources.json', root)
    reference_count = validate_reference_catalog(reference_catalog)
    if d.get("reference_acceptance_registry") != "state/reference_acceptance.json":
        raise ValueError("Missing reference acceptance registry")
    reference_gates = validate_reference_acceptance(load("reference_acceptance.json", root), reference_catalog)
    if d.get("reference_artifact_trial_registry") != "state/reference_artifact_trial.json" or d.get("reference_artifact_trial_status") != "ACQUISITION_TRIAL_ONLY":
        raise ValueError("Reference artifact trial state mismatch")
    artifact_trial = load("reference_artifact_trial.json", root)
    if artifact_trial.get("status") != "ACQUISITION_TRIAL_ONLY" or artifact_trial.get("production_enabled") is not False or artifact_trial.get("raw_artifacts_published") is not False or artifact_trial.get("max_artifact_bytes") != 1048576:
        raise ValueError("Reference artifact trial boundary mismatch")
    if artifact_trial.get("sources") != [{"source_id":"NIST-CODATA-2022","scope":"THREE_REVIEWED_ROWS_ONLY"},{"source_id":"PDG-RPP-2026","scope":"HEADER_AND_DATA_PRESENCE_ONLY"}]:
        raise ValueError("Unreviewed artifact trial sources")
    if d.get("reference_receipt_registry") != "state/reference_artifact_receipts.json":
        raise ValueError("Missing observed reference receipt registry")
    observed_pins = validate_observed_pins(load("reference_artifact_receipts.json", root))
    if d.get("workspace_construction_registry") != "state/workspace_construction.json":
        raise ValueError("Missing workspace construction registry")
    construction = load("workspace_construction.json", root)
    roadmap = load("scientific_roadmap.json", root)
    if (d.get("scientific_roadmap_registry") != "state/scientific_roadmap.json"
            or d.get("scientific_platform_priority") != "LINUX_FIRST"
            or roadmap.get("id") != "ASC-SCI-ROADMAP-001"
            or roadmap.get("status") != "FOUNDATION_DEVELOPMENT"
            or roadmap.get("authority") != "NOT_INFERRED_FROM_ROADMAP"
            or roadmap.get("production_enabled") is not False
            or roadmap.get("simulation_implemented") is not True
            or d.get("simulation_status") != "FIXED_THREE_LAYER_STEADY_AND_TRANSIENT_CONDUCTION"
            or roadmap["platforms"]["priority"] != d["scientific_platform_priority"]
            or roadmap["platforms"]["preferred_distribution"] != d["preferred_linux_distribution"]
            or roadmap["platforms"]["debian_acceptance"] != d["debian_compatibility"]
            or roadmap["platforms"]["windows_admission"] != "HOLD"
            or roadmap["scheduling"]["default_next"] != d["next_work_packet"]
            or roadmap["scheduling"]["foundation_before_simulation"] is not True):
        raise ValueError("Scientific roadmap boundary mismatch")
    stage_ids = [s["id"] for s in roadmap["stages"]]
    if (stage_ids != ["ASC-SCI-F0", "ASC-SCI-F1", "ASC-SCI-F2", "ASC-SCI-S1", "ASC-SCI-S2", "ASC-SCI-S3"]
            or roadmap["stages"][0]["status"] != "BENCHMARK_DRIVEN_EXACT_SLICE_IMPLEMENTED"
            or roadmap["stages"][1]["status"] != "SCALED_DENSE_AND_CSR_FIXED_TRIALS"
            or roadmap["stages"][1].get("production_enabled") is not False
            or roadmap["stages"][2]["status"] != "FIXED_SCALAR_VECTOR_DECAY_TRIAL"
            or roadmap["stages"][2].get("production_enabled") is not False
            or roadmap["stages"][2].get("ordinary_dispatch") is not False
            or roadmap["stages"][3]["status"] != "VERIFIED_FIXED_ROD_BENCHMARK"
            or roadmap["stages"][5]["status"] != "PLANNED"):
        raise ValueError("Unexpected roadmap implementation claim")
    foundations = construction.get("scientific_foundations", {})
    trial = foundations.get("numerical_dense_trial", {})
    if (foundations.get("packet") != "ASC-WP-005A" or foundations.get("production_enabled") is not False
            or foundations.get("untrusted_execution") is not False or trial.get("fixed_fixture_only") is not True
            or trial.get("production_enabled") is not False or trial.get("untrusted_execution") is not False
            or foundations.get("scalar_composition", {}).get("ordinary_sdk_dispatch") is not False
            or roadmap["stages"][1].get("trial", {}).get("standard_input_dispatch") is not False):
        raise ValueError("Invalid scientific trial admission scope")
    cycle = construction.get("numerical_cycle", {})
    if (cycle.get("checkpoint") != "ASC-CP-20261208-R34" or
            cycle.get("profile_admission") != "HOLD" or cycle.get("fixed_trusted_execution") is not True or
            any(cycle.get(k) is not False for k in ("production_enabled", "ordinary_dispatch", "untrusted_execution",
                                                     "physical_heat_simulation")) or
            cycle.get("debian_booted_kernel") != "NOT_RUN" or
            cycle.get("evidence", {}).get("path") != "evidence/numerical_cycle_001/manifest.json" or
            cycle.get("execution_authenticity_on_replay") != "UNKNOWN"):
        raise ValueError("Numerical cycle acceptance boundary mismatch")
    heat = construction.get("heat_benchmark", {})
    stage = roadmap["stages"][3]
    if (heat.get("checkpoint") != "ASC-CP-20261208-R35" or heat.get("fixture") != "ASC-S1-ROD-1"
            or heat.get("profile_scope") != "FIXED_TRUSTED_LINUX_FIXTURE"
            or heat.get("fixture_sha256") != "9366c6c37a31f9f9e4ac91c5f3ec726fc8983381271fefc546f78b2705870013"
            or heat.get("evidence", {}).get("path") != "evidence/heat_rod_001/manifest.json"
            or heat.get("empirical_validation") != "NOT_RUN" or heat.get("independent_debian_kernel") != "NOT_RUN"
            or any(heat.get(k) is not False for k in ("ordinary_dispatch", "production_enabled", "untrusted_execution"))
            or stage.get("scope") != heat["profile_scope"] or stage.get("fixture") != heat["fixture"]
            or stage.get("empirical_validation") != heat["empirical_validation"]
            or stage.get("production_enabled") is not False or stage.get("ordinary_dispatch") is not False):
        raise ValueError("Physical heat benchmark scope mismatch")
    spatial = construction.get("spatial_heat", {})
    stage = roadmap["stages"][4]
    fem = load("dolfinx_review.json", root)
    if (spatial.get("checkpoint") != "ASC-CP-20261208-R36"
            or spatial.get("stage") != stage["id"]
            or spatial.get("profile_scope") != "FIXED_TRUSTED_LINUX_FIXTURE"
            or stage.get("fixtures") != ["ASC-S2-ASYMMETRIC-ROD-1", "ASC-S2-PLATE-1"]
            or set(spatial.get("fixtures", {})) != set(stage["fixtures"])
            or spatial.get("plate", {}).get("axis_order") != ["time", "y", "x"]
            or spatial.get("plate", {}).get("partitions") != 6
            or spatial.get("evidence", {}).get("path") != "evidence/spatial_heat_001/manifest.json"
            or any(spatial.get(k) != "NOT_RUN" for k in ("independent_debian_kernel", "empirical_validation", "fem_execution"))
            or stage.get("fem_execution") != spatial["fem_execution"]
            or fem.get("applies_to") != "asc-native-dolfinx"
            or fem.get("benchmark_execution") != stage["fem_execution"]
            or fem.get("scientific_verification") != "NOT_RUN"
            or any(spatial.get(k) is not False for k in ("ordinary_dispatch", "production_enabled", "untrusted_execution"))
            or stage.get("production_enabled") is not False or stage.get("ordinary_dispatch") is not False):
        raise ValueError("Spatial heat benchmark scope mismatch")
    validate_s2_route(construction, stage)
    validate_interface_checkpoint(root, d, construction, stage)
    validate_nonseparable_checkpoint(root, d, construction, stage)
    validate_unequal_checkpoint(root, d, construction, stage)
    validate_component_checkpoint(root, d, construction, stage)
    prior_stages = set()
    for stage in roadmap["stages"]:
        if not set(stage["depends_on"]) <= prior_stages or not stage["deliverables"] or not stage["exit"]:
            raise ValueError("Invalid roadmap dependency or missing acceptance")
        prior_stages.add(stage["id"])
    candidate = construction.get("windows_default_deny_profile", {})
    if (candidate.get("profile") != "windows-default-deny" or candidate.get("packet") != "ASC-WP-006A"
            or candidate.get("admission") != "HOLD"
            or any(candidate.get(k) is not False for k in
                   ("ordinary_execution", "production_enabled", "untrusted_execution"))):
        raise ValueError("Windows default-deny candidate admission mismatch")
    if (construction.get("id") != "ASC-CONSTRUCT-001"
            or construction.get("status") != "DEVELOPER_MILESTONE_IMPLEMENTED"
            or construction.get("authority") != "NOT_INFERRED_FROM_PACKET"
            or construction.get("production_enabled") is not False
            or construction.get("primary_packet") != d["next_work_packet"]
            or construction.get("release_status") != "UNRELEASED"):
        raise ValueError("Workspace construction boundary mismatch")
    if [p["id"] for p in construction["phases"]] != ["C001-A", "C001-B", "C001-C", "C001-D"] or any(not p["deliverables"] or not p["exit"] for p in construction["phases"]):
        raise ValueError("Incomplete workspace construction phases")
    phase_states = [phase.get("status") for phase in construction["phases"]]
    if (phase_states != ["VERIFIED", "IMPLEMENTED_DEVELOPER_ONLY", "LINUX_X86_64_TRUSTED_ONLY", "EXPERIMENTAL_ONLY_HOLD_PRODUCTION"]
            or d.get("developer_arithmetic_status") != "IN_PROCESS_FIXED_OPERATIONS"
            or construction["phases"][1].get("evidence", {}).get("output_digits_after_reduction") != 128):
        raise ValueError("Unexpected development computation scope")
    trial = construction.get("windows_job_trial", {})
    if not (d.get("windows_control_trial") == "FIXED_JOB_OBJECT_PROBES_ONLY"
            and trial.get("id") == "ASC-WIN-JOB-001"
            and trial.get("scope") == "FIXED_CONTROL_TRIAL_ONLY"
            and trial.get("arithmetic_worker") == "UNAVAILABLE"
            and all(trial.get(key) is False for key in ("public_execution", "untrusted_execution", "production_enabled"))):
        raise ValueError("Invalid Windows control trial scope")
    access_trial = construction.get("windows_appcontainer_trial", {})
    if not (d.get("windows_appcontainer_scope") == "FIXED_DIAGNOSTIC_ONLY"
            and access_trial.get("scope") == "FIXED_DIAGNOSTIC_ONLY"
            and access_trial.get("windows_supervised_arithmetic") == "UNAVAILABLE"
            and all(access_trial.get(k) is False for k in ("untrusted_execution", "production_enabled"))):
        raise ValueError("Invalid AppContainer trial scope")
    combined = construction.get("windows_combined_trial", {})
    if not (combined.get("id") == "ASC-WINDOWS-COMBINED-GCD-001"
            and combined.get("scope") == "ONE_FIXED_DEVELOPER_EXAMPLE"
            and combined.get("inputs") == [84, 30] and combined.get("expected") == 6
            and combined.get("general_windows_dispatch") is False
            and combined.get("production_enabled") is False):
        raise ValueError("Invalid Windows combined GCD scope")
    python_trial = construction.get("windows_python_arithmetic_trial", {})
    if (d.get("windows_python_arithmetic_scope") != "FIXED_TRUSTED_TRIAL_ONLY"
            or python_trial.get("scope") != d["windows_python_arithmetic_scope"]
            or python_trial.get("entry_point") != "asc.dev_windows_python.run_python_trial"
            or python_trial.get("implementation") != "asc.dev_arithmetic.compute_trusted"
            or python_trial.get("network") != "UNVERIFIED"
            or any(python_trial.get(key) is not False for key in
                   ("general_windows_dispatch", "public_execution", "untrusted_execution", "production_enabled"))):
        raise ValueError("Invalid Windows CPython arithmetic trial scope")
    structured = construction.get("windows_structured_transport", {})
    if (structured.get("scope") != "REVIEWED_DEVELOPER_FIXTURES"
            or structured.get("scope") != d.get("windows_structured_transport")
            or any(structured.get(key) is not False for key in
                   ("general_dispatch", "production_enabled", "untrusted_execution"))):
        raise ValueError("Invalid Windows structured transport acceptance")
    network = construction.get("windows_network_verification", {})
    if (network.get("scope") != "FIXED_ARITHMETIC_WORKER_IPV4_LOOPBACK"
            or network["scope"] != d.get("windows_network_trial")
            or network.get("protocols") != ["TCP", "UDP"]
            or network.get("acceptance") != "READ_PER_FLOW_VERDICT"
            or any(network.get(k) is not False for k in ("general_windows_dispatch", "production_enabled"))):
        raise ValueError("Invalid Windows network verification scope")
    calibration = construction.get("windows_network_calibration", {})
    if (calibration.get("scope") != "ISOLATED_WINDOWS_IPV4_LOOPBACK_CALIBRATION"
            or calibration["scope"] != d.get("windows_network_calibration")
            or calibration.get("target_address") != "127.0.0.1" or calibration.get("controls") != ["TCP", "UDP"]
            or any(calibration.get(k) is not False for k in ("production_enabled", "general_windows_dispatch"))):
        raise ValueError("Invalid Windows calibration scope")
    expanded = construction.get("exact_kernel_expansion", {})
    if (expanded.get("scope") != "TRUSTED_LOCAL_DEVELOPMENT"
            or expanded.get("production_enabled") is not False
            or expanded.get("max_polynomial_degree") != 32 or expanded.get("max_matrix_dimension") != 4
            or expanded.get("max_component_digits") != 128
            or expanded.get("polynomial_operations") != ["add", "subtract", "multiply", "differentiate", "evaluate", "integrate", "integrate_definite"]
            or expanded.get("matrix_operations") != ["add", "subtract", "multiply", "transpose",
                                                     "determinant", "rank", "inverse", "solve", "solve_general"]
            or expanded.get("calculus") != "FOUR_FIXED_TRIAL_CASES_ONLY"):
        raise ValueError("Invalid bounded exact kernel acceptance")
    from asc.local_kernel import validate_local_acceptance
    local_registry = load("local_capabilities.json", root)
    validate_local_acceptance(local_registry)
    interface = construction.get("local_interface", {})
    if (d.get("local_sdk") != "ASC-LOCAL-1_TRUSTED_DEVELOPER"
            or interface.get("capabilities") != len(local_registry["capability_revisions"])
            or interface.get("schema") != local_registry["interface"]
            or interface.get("production_enabled") is not False or interface.get("untrusted_execution") is not False):
        raise ValueError("Invalid developer invocation scope")
    resumption = load("resumption.json", root)
    if (construction.get("checkpoint") != resumption.get("checkpoint_id")
            or resumption["workspace_construction"].get("status") != construction["status"]):
        raise ValueError("Construction and resumption checkpoints disagree")
    if set(construction["required_merge_gates"]) != set(d["required_merge_gates"]):
        raise ValueError("Workspace construction gate mismatch")
    if d.get("verification_prototype_registry") != "state/verification_prototypes.json":
        raise ValueError("Missing verification prototype registry")
    verification = load("verification_prototypes.json", root)
    if verification.get("status") != "SYNTHETIC_PROTOTYPES_ONLY" or verification.get("production_enabled") is not False or verification.get("verified_reference_datasets") != []:
        raise ValueError("Verification prototypes cannot certify production or data")
    checks = verification["checks"]
    expected_checks = {
        ("ASC-CHECK-REFINEMENT-001", "1", "numerical", "FINITE_REFERENCE_ERROR_CONTRACTION", "asc.verification.validate_refinement_fixture"),
        ("ASC-CHECK-DIMENSION-001", "1", "physical", "DECLARED_DIMENSION_HOMOGENEITY", "asc.verification.validate_dimension_fixture"),
        ("ASC-CHECK-BOOLEAN-001", "1", "mathematical", "FINITE_BOOLEAN_ENTAILMENT", "asc.formal.validate_boolean_fixture"),
        ("ASC-CHECK-COVARIANCE-001", "1", "numerical", "AFFINE_COVARIANCE_CONSISTENCY", "asc.uncertainty.validate_affine_uncertainty_fixture"),
    }
    actual_checks = {(c["id"], c["revision"], c["dimension"], c["criterion"], c["entry_point"]) for c in checks}
    if len(checks) != len(expected_checks) or actual_checks != expected_checks or any(c["status"] != "SYNTHETIC_ONLY" or not c["limitations"].strip() for c in checks):
        raise ValueError("Unexpected verification prototype")
    if set(d["required_merge_gates"]) != {"state-validation", "foundation-tests", "exact-head-ci-success", "scope-privacy-license-review"}:
        raise ValueError("Required gate mismatch")
    from tools.validate_index import validate_index
    validate_index(root, load("documentation.json", root))
    return {"local_developer_capabilities": len(local_registry["capability_revisions"]), "developer_operations": dev_count, "tasks": len(tasks), "capabilities": len(caps), "candidates": len(candidates), "license_observations": observations, "runtime_observations": runtime_count, "backend_profiles": profile_count, "trial_packages": trial_count, "work_packets": packet_count, "release_gates": release_gates, "proposed_capabilities": proposal_count, "required_execution_controls": len(resource_policy["required_controls"]), "verification_prototypes": len(checks), "reference_observations": reference_count, "reference_acceptance_gates": reference_gates, "observed_reference_pins": len(observed_pins), "construction_phases": len(construction["phases"])}

if __name__ == "__main__":
    print(json.dumps({"status": "PASS", **validate()}, sort_keys=True))
