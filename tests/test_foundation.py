"""Metadata integrity tests; no scientific validation is implied."""
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from validate_state import validate
from resume import report

class FoundationTests(unittest.TestCase):
    def test_state(self):
        counts = validate()
        self.assertEqual(counts["capabilities"], 0)
        self.assertGreater(counts["tasks"], 0)
        self.assertGreater(counts["candidates"], 0)
        self.assertEqual(counts["license_observations"], counts["candidates"])
        self.assertGreaterEqual(counts["candidates"], 23)
        self.assertEqual(counts["runtime_observations"], counts["candidates"])
        self.assertGreater(counts["backend_profiles"], 0)
        self.assertEqual(counts["trial_packages"], 2)
        self.assertGreater(counts["work_packets"], 0)

    def mutate(self, name, function):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(ROOT / "state", root / "state")
            shutil.copy2(ROOT / ".python-version", root / ".python-version")
            shutil.copytree(ROOT / "requirements", root / "requirements")
            # Keep the normal validator's scientific inputs available so a mutation
            # cannot pass a rejection test through an unrelated missing file.
            for archive in ("interface_statistics_001", "nonseparable_copula_001", "unequal_diffusivity_student_t_001",
                            "r39_verification", "r39_linux_devkit_001", "r40_linux_devkit_001",
                            "r40_verification", "reusable_components_001", "r40_steady_gate"):
                evidence = Path("evidence") / archive
                shutil.copytree(ROOT / evidence, root / evidence)
            (root/"trials").mkdir()
            for fixture in ("thermal_interface", "thermal_poisson", "statistical_foundations", "synthetic_measurement",
                            "nonseparable_heat", "gaussian_copula"):
                filename = fixture + "_v1.json"
                shutil.copyfile(ROOT/"trials"/filename, root/"trials"/filename)
            registration = json.loads((root / "state/unequal_student_preregistration.json").read_bytes())
            for item in registration["files"]:
                fixture = item["destination"]
                shutil.copyfile(ROOT / fixture, root / fixture)
            for registry_name in ("component_registration_r40", "layered_transient_registration"):
                contract = json.loads((ROOT / "state" / (registry_name + ".json")).read_bytes())
                for entry in contract["files"]:
                    path = Path(entry["path"])
                    (root / path).parent.mkdir(parents=True, exist_ok=True)
                    if not (root / path).exists():
                        shutil.copyfile(ROOT / path, root / path)
            for original in ("interface_gate_001/manifest.json", "statistics_gate_001/manifest.json",
                             "thermal_poisson_001_gate/manifest.json", "exact_readiness_001_attempts/manifest.json",
                             "linux_exact_devkit_001/published_debian_userland.json",
                             "r38_linux_devkit_001/qualification.json", "r38_linux_devkit_001/attempts.json",
                             "r38_linux_devkit_001/first_attempt.log", "nonseparable_heat_001_gate/manifest.json",
                             "gaussian_copula_001_gate/manifest.json", "r38_platform_availability/local.json"):
                local = root/"evidence"/original
                local.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT/"evidence"/original, local)
            path = root / "state" / name
            record = json.loads(path.read_text(encoding="utf-8"))
            function(record)
            path.write_text(json.dumps(record), encoding="utf-8")
            with self.assertRaises(ValueError):
                validate(root)

    def test_r38_cannot_claim_independent_debian(self):
        self.mutate("workspace_construction.json", lambda d: d["nonseparable_copula"].update(separately_booted_debian="PASS"))

    def test_r38_copula_requires_all_registered_partitions(self):
        self.mutate("statistical_roadmap.json", lambda d: d["gaussian_copula_trial"]["operations"].pop())

    def test_unknown_task(self):
        self.mutate("development.json", lambda d: d.update(next_task="UNKNOWN"))

    def test_duplicate_task(self):
        self.mutate("tasks.json", lambda d: d["tasks"].append(d["tasks"][0]))

    def test_false_scientific_claim(self):
        self.mutate("development.json", lambda d: d.update(scientific_runtime=True))

    def test_unreviewed_promotion(self):
        self.mutate("upstream.json", lambda d: d["candidates"][0].update(status="APPROVED"))

    def test_mutable_license_evidence(self):
        self.mutate("upstream.json", lambda d: d["candidates"][0]["license_observation"].update(source_commit="main"))

    def test_license_evidence_url_mismatch(self):
        self.mutate("upstream.json", lambda d: d["candidates"][0]["license_observation"].update(url="https://github.com/example/repo/blob/main/LICENSE"))

    def test_license_evidence_missing_limitations(self):
        self.mutate("upstream.json", lambda d: d["candidates"][0]["license_observation"].pop("limitations"))

    def test_declared_inventory_missing_evidence(self):
        self.mutate("upstream.json", lambda d: d["candidates"][-1].pop("license_observation"))

    def test_private_source_policy_regression(self):
        self.mutate("development.json", lambda d: d.update(private_source_boundary="PUBLIC"))

    def test_contribution_authority_regression(self):
        self.mutate("development.json", lambda d: d.update(contribution_policy="PUBLIC_WRITES"))

    def test_false_runtime_certification(self):
        self.mutate("runtime.json", lambda d: d.update(full_dependency_compatibility="PASS"))

    def test_missing_runtime_observation(self):
        self.mutate("runtime.json", lambda d: d["candidate_observations"].pop())

    def test_runtime_pin_mismatch(self):
        self.mutate("runtime.json", lambda d: d.update(development_target="3.15.2"))

    def test_unapproved_backend_execution(self):
        self.mutate("backend_profiles.json", lambda d: d["profiles"][0].update(execution_enabled=True))

    def test_unapproved_backend_promotion(self):
        self.mutate("backend_profiles.json", lambda d: d["profiles"][0].update(approved=True))

    def test_backend_candidate_omission(self):
        self.mutate("backend_profiles.json", lambda d: d["profiles"].pop())

    def test_backend_candidate_duplication(self):
        self.mutate("backend_profiles.json", lambda d: d["profiles"][1]["candidate_repositories"].append(d["profiles"][0]["candidate_repositories"][0]))

    def test_backend_runtime_mismatch(self):
        self.mutate("backend_profiles.json", lambda d: d["profiles"][0].update(runtime_kind="JULIA"))

    def test_symbolic_trial_promotion(self):
        self.mutate("symbolic_trial.json", lambda d: d.update(production_enabled=True))

    def test_symbolic_trial_hash_mismatch(self):
        self.mutate("symbolic_trial.json", lambda d: d["packages"][0].update(sha256="0"*64))

    def test_symbolic_trial_unreviewed_version(self):
        self.mutate("symbolic_trial.json", lambda d: d["packages"][1].update(version="1.4.1"))

    def test_resumption_no_inferred_authority(self):
        self.mutate("resumption.json", lambda d: d.update(authority="GRANTED"))

    def test_missing_work_packet(self):
        self.mutate("resumption.json", lambda d: d["packets"].pop())

    def test_blocked_packet_cannot_be_ready(self):
        self.mutate("resumption.json", lambda d: next(p for p in d["packets"] if p["id"] == "ASC-WP-008A").update(status="READY"))

    def test_unknown_resumption_packet(self):
        self.mutate("resumption.json", lambda d: d.update(next_packet="UNKNOWN"))

    def test_release_production_hold(self):
        self.mutate("release_acceptance.json", lambda d: d.update(production_approved=True))

    def test_release_evidence_identity(self):
        self.mutate("release_acceptance.json", lambda d: d["packages"][0].update(sha256="0"*64))

    def test_release_hold_cannot_disappear(self):
        self.mutate("release_acceptance.json", lambda d: next(g for g in d["gates"] if g["id"] == "EXECUTION_BOUNDARY").update(status="PASS_BOUNDED"))

    def test_proposal_not_executable(self):
        self.mutate("capability_proposals.json", lambda d: d["proposals"][0].update(execution_enabled=True))

    def test_proposal_profile_not_known(self):
        self.mutate("capability_proposals.json", lambda d: d["proposals"][0].update(backend_profile="unknown"))

    def test_evidence_contract_not_certified(self):
        self.mutate("development.json", lambda d: d.update(scientific_evidence_contract_status="PHYSICS_CERTIFIED"))

    def test_resource_policy_cannot_enable_execution(self):
        self.mutate("resource_policy.json", lambda d: d.update(execution_enabled=True))

    def test_no_fabricated_enforcement(self):
        self.mutate("development.json", lambda d: d.update(resource_enforcement_status="VERIFIED"))

    def test_result_fixture_not_production(self):
        self.mutate("development.json", lambda d: d.update(result_contract_status="PRODUCTION"))

    def test_verification_not_production(self):
        self.mutate("verification_prototypes.json", lambda d: d.update(production_enabled=True))

    def test_reference_datasets_not_inferred(self):
        self.mutate("verification_prototypes.json", lambda d: d.update(verified_reference_datasets=["unverified"]))

    def test_verification_prototype_identity(self):
        self.mutate("verification_prototypes.json", lambda d: d["checks"][0].update(status="CERTIFIED"))

    def test_formal_prototype_cannot_be_promoted(self):
        self.mutate("verification_prototypes.json", lambda d: next(c for c in d["checks"] if c["id"] == "ASC-CHECK-BOOLEAN-001").update(status="CERTIFIED"))

    def test_reference_dataset_not_approved(self):
        self.mutate("reference_sources.json", lambda d: d.update(production_enabled=True))

    def test_reference_status_cannot_be_promoted(self):
        self.mutate("development.json", lambda d: d.update(reference_data_status="VERIFIED"))

    def test_reference_acceptance_cannot_promote(self):
        self.mutate("reference_acceptance.json", lambda d: d.update(production_enabled=True))

    def test_reference_acceptance_gate_cannot_disappear(self):
        self.mutate("reference_acceptance.json", lambda d: d["source_gates"][0]["gates"].pop())

    def test_reference_acceptance_identity(self):
        self.mutate("reference_acceptance.json", lambda d: d["source_gates"][0].update(edition="different"))

    def test_reference_acceptance_gate_cannot_pass_without_evidence(self):
        self.mutate("reference_acceptance.json", lambda d: d["source_gates"][0]["gates"][0].update(status="PASS"))

    def test_artifact_trial_cannot_approve_or_publish(self):
        self.mutate("reference_artifact_trial.json", lambda d: d.update(production_enabled=True))
        self.mutate("reference_artifact_trial.json", lambda d: d.update(raw_artifacts_published=True))

    def test_artifact_trial_source_scope(self):
        self.mutate("reference_artifact_trial.json", lambda d: d["sources"].append({"source_id":"other","scope":"unknown"}))

    def test_observed_receipts_not_authentication(self):
        self.mutate("reference_artifact_receipts.json", lambda d: d.update(source_authenticated=True))

    def test_observed_receipt_cannot_approve(self):
        self.mutate("reference_artifact_receipts.json", lambda d: d["observations"][0]["receipt"].update(production_approved=True))

    def test_observed_digest_identity(self):
        self.mutate("reference_artifact_receipts.json", lambda d: d["observations"][0]["receipt"].update(sha256="latest"))

    def test_workspace_packet_cannot_enable_production(self):
        self.mutate("workspace_construction.json", lambda d: d.update(production_enabled=True))

    def test_workspace_packet_cannot_infer_authority(self):
        self.mutate("workspace_construction.json", lambda d: d.update(authority="GRANTED"))

    def test_windows_candidate_cannot_self_admit(self):
        for change in ({"admission": "PASS"}, {"ordinary_execution": True},
                       {"production_enabled": True}, {"untrusted_execution": True}):
            self.mutate("workspace_construction.json", lambda d: d["windows_default_deny_profile"].update(change))

    def test_developer_computation_cannot_claim_production(self):
        self.mutate("workspace_construction.json",
                    lambda d: d["phases"][1].update(status="PRODUCTION"))
        self.mutate("development.json",
                    lambda d: d.update(developer_arithmetic_status="PUBLIC_DISPATCH"))

    def test_windows_job_trial_cannot_enable_arithmetic(self):
        for change in ({"arithmetic_worker": "AVAILABLE"}, {"untrusted_execution": True},
                       {"production_enabled": True}):
            self.mutate("workspace_construction.json",
                        lambda d: d["windows_job_trial"].update(change))

    def test_windows_access_trials_cannot_enable_worker(self):
        for change in ({"windows_supervised_arithmetic": "AVAILABLE"},
                       {"production_enabled": True}, {"untrusted_execution": True}):
            self.mutate("workspace_construction.json",
                        lambda d: d["windows_appcontainer_trial"].update(change))

    def test_fixed_windows_gcd_cannot_enable_dispatch(self):
        self.mutate("workspace_construction.json",
                    lambda d: d["windows_combined_trial"].update(general_windows_dispatch=True))

    def test_fixed_windows_python_trial_preserves_acceptance_holds(self):
        for change in ({"general_windows_dispatch": True}, {"production_enabled": True},
                       {"public_execution": True}, {"untrusted_execution": True}, {"network": "PASS"}):
            with self.subTest(change=change):
                self.mutate("workspace_construction.json",
                            lambda d: d["windows_python_arithmetic_trial"].update(change))

    def test_workspace_packet_requires_all_phases(self):
        self.mutate("workspace_construction.json", lambda d: d["phases"].pop())

    def test_roadmap_records_only_the_fixed_heat_benchmark(self):
        self.mutate("scientific_roadmap.json", lambda d: d.update(simulation_implemented=False))
        self.mutate("scientific_roadmap.json", lambda d: d["stages"][3].update(production_enabled=True))
        for change in ({"ordinary_dispatch": True}, {"empirical_validation": "PASS"}, {"untrusted_execution": True}):
            with self.subTest(change=change):
                self.mutate("workspace_construction.json", lambda d: d["heat_benchmark"].update(change))

    def test_spatial_evidence_scope(self):
        for change in ({"ordinary_dispatch": True}, {"production_enabled": True}, {"fem_execution": "PASS"},
                       {"independent_debian_kernel": "PASS"}, {"empirical_validation": "PASS"}):
            with self.subTest(change=change):
                self.mutate("workspace_construction.json", lambda d: d["spatial_heat"].update(change))
        self.mutate("dolfinx_review.json", lambda d: d.update(benchmark_execution="PASS"))
        self.mutate("scientific_roadmap.json", lambda d: d["stages"][4].update(ordinary_dispatch=True))

    def test_layered_checkpoint_cannot_relabel_scientific_or_platform_acceptance(self):
        for key, value in (("formal_alpha_release", True), ("separately_booted_debian", "PASS"),
                           ("empirical_validation", "PASS"), ("readiness_deadline_ms", 3500),
                           ("receipt_count_including_manifest", 27)):
            with self.subTest(key=key):
                self.mutate("workspace_construction.json", lambda d: d["interface_statistics"].update({key:value}))
        self.mutate("workspace_construction.json", lambda d:
                    d["interface_statistics"]["registrations"]["thermal_poisson"].update(sha256="0"*64))
        self.mutate("scientific_roadmap.json", lambda d: d["stages"][4]["additional_fixtures"].reverse())

    def test_spatial_checkpoint_capture_bytes(self):
        directory = ROOT / "evidence/spatial_heat_001"
        source = json.loads((ROOT / "state/workspace_construction.json").read_bytes())["spatial_heat"]["evidence"]
        manifest = json.loads((directory / "manifest.json").read_bytes())
        self.assertEqual((manifest["revision"], manifest["tree"]), (source["producer_revision"], source["tree"]))
        for name, item in {**manifest["captures"], "manifest.json": source}.items():
            data = (directory / name).read_bytes()
            self.assertEqual((len(data), hashlib.sha256(data).hexdigest()), (item["bytes"], item["sha256"]))

    def test_numerical_trial_requires_fixed_fixtures(self):
        self.mutate("workspace_construction.json",
                    lambda d: d["scientific_foundations"]["numerical_dense_trial"].update(fixed_fixture_only=False))

    def test_numerical_cycle_preserves_dispatch_and_physical_holds(self):
        for changed in ({"profile_admission": "ACCEPTED"}, {"ordinary_dispatch": True},
                        {"physical_heat_simulation": True}, {"debian_booted_kernel": "PASS"}):
            with self.subTest(changed=changed):
                self.mutate("workspace_construction.json", lambda d: d["numerical_cycle"].update(changed))

    def test_numerical_cycle_original_capture_bytes(self):
        root = ROOT / "evidence/numerical_cycle_001"
        construction = json.loads((ROOT / "state/workspace_construction.json").read_bytes())
        pin = construction["numerical_cycle"]["evidence"]
        manifest = json.loads((root / "manifest.json").read_bytes())
        self.assertEqual(manifest["revision"], pin["producer_revision"])
        for name, item in {**manifest["captures"], "manifest.json": pin}.items():
            data = (root / name).read_bytes()
            self.assertEqual(len(data), item["bytes"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), item["sha256"])

    def test_hand_derived_examples_cover_every_advertised_revision(self):
        from asc.local import discover
        from run_local_math_examples import examples
        catalog = discover()["capabilities"]
        expected = [(entry["id"], rev) for entry in catalog for rev in entry["supported_revisions"]]
        self.assertCountEqual([(name, rev) for name, rev, _, _ in examples()], expected)

    def test_r33_recorded_evidence(self):
        construction = json.loads((ROOT / "state/workspace_construction.json").read_bytes())
        for key in ("exact_benchmark", "scalar_composition", "numerical_dense_trial"):
            with self.subTest(trial=key):
                pin = construction["scientific_foundations"][key]["evidence"]
                data = (ROOT / pin["path"]).read_bytes()
                self.assertEqual(len(data), pin["bytes"])
                self.assertEqual(hashlib.sha256(data).hexdigest(), pin["sha256"])

    def test_scientific_roadmap_does_not_admit_windows(self):
        self.mutate("scientific_roadmap.json", lambda d: d["platforms"].update(windows_admission="PASS"))

    def test_scientific_roadmap_foundations_first(self):
        self.mutate("scientific_roadmap.json", lambda d: d["scheduling"].update(foundation_before_simulation=False))

    def test_resume(self):
        result = report()
        self.assertEqual(result["authority"], "NOT_INFERRED")
        self.assertEqual(result["ci_evidence"], "VERIFY_EXTERNALLY")
        self.assertTrue(result["outstanding_tasks"])
        self.assertEqual(result["windows_default_deny_profile"]["admission"], "HOLD")
        self.assertEqual(result["next_work_packet"]["id"], "ASC-WP-005A")
        self.assertEqual(result["scientific_direction"]["priority"], "LINUX_FIRST")
        self.assertEqual(result["baseline_evidence"]["state"], "MERGED_VERIFIED")
        self.assertEqual(result["counts"]["proposed_capabilities"], 4)
        self.assertEqual(result["counts"]["capabilities"], 0)
        self.assertEqual(result["counts"]["required_execution_controls"], 7)
        self.assertEqual(result["counts"]["verification_prototypes"], 4)
        self.assertEqual(result["counts"]["reference_acceptance_gates"], 18)
        self.assertEqual(result["counts"]["reference_observations"], 10)
        self.assertEqual(result["counts"]["observed_reference_pins"], 2)
        self.assertEqual(result["counts"]["construction_phases"], 4)
