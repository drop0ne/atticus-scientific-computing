"""Reconcile active review records without promoting historical scientific evidence."""
import hashlib
import json

from asc.contracts import unique_object

NAMES = ("tasks", "documentation", "r45_acceptance", "r45_findings", "r46_integration",
         "development", "resumption", "scientific_roadmap", "workspace_construction",
         "statistical_roadmap")
CP = "ASC-CP-20261215-R45"
EVENT = "ASC-WP-20261217-R46-A04"
STATUS = "WITHHELD_MAIN_OFFLINE_REGISTRATION_MISMATCH"
REVIEW = "state/r46_integration.json"
LINK = "state/workspace_construction.json#integrated_exact"


def read_records(root):
    records = {}
    for name in NAMES:
        raw = (root / "state" / (name + ".json")).read_bytes()
        if name == "r45_acceptance" and hashlib.sha256(raw).hexdigest() != (
                "58b7ec24c60455367b92bd20d7826756ff84cd7860eee666e1f97ab317e3a228"):
            raise ValueError("R45 acceptance record changed")
        records[name] = json.loads(raw, object_pairs_hook=unique_object)
    return records


def validate_records(records):
    try:
        _check(records)
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError("Incomplete R46 continuity record") from exc


def _check(records):
    tasks, doc, accepted, prior, active, dev, resume, roadmap, work, stat = (
        records[name] for name in NAMES)
    exact = work["integrated_exact"]
    op = resume["active_preparation"]
    s2 = roadmap["stages"][4]
    supplementary, = roadmap["supplementary_roadmaps"]
    trial, = [x for x in stat["capability_gaps"] if x["id"] == "STAT-03"]
    scope = trial["extended_conditioning"]
    task, = [x for x in tasks["tasks"] if x["id"] == "ASC-DEV-011"]
    if not (accepted["checkpoint"] == exact["checkpoint"] == work["checkpoint"] ==
            resume["checkpoint_id"] == dev["accepted_scientific_checkpoint"] ==
            active["accepted_science"] == doc["last_scientific_checkpoint"] ==
            supplementary["checkpoint"] == resume["supplementary_roadmap"]["checkpoint"] ==
            scope["checkpoint"] == task["accepted_science"] == CP and
            active["accepted_revision"] == exact["revision"] == accepted["revision"] and
            active["accepted_tree"] == exact["tree"] == accepted["tree"] and
            active["integrated_main"] == "7520887b4879961bb9b1e790399ef75fa63fd531" and
            active["integrated_tree"] == "d01002851f318c2a74b110a073d8fc02f30dcd77"):
        raise ValueError("Scientific identity mismatch")
    if not (s2["latest_evidence"] == supplementary["latest_evidence"] == scope["evidence"] ==
            resume["scientific_direction"]["evidence"] == dev["integrated_exact"] ==
            resume["supplementary_roadmap"]["extended_conditioning_evidence"] == LINK and
            scope["general_admission"] is False and
            work["scientific_roadmap"]["simulation_implemented"] is roadmap["simulation_implemented"] is True):
        raise ValueError("Scientific route mismatch")
    open_ids = ["REV-R42-001", "REV-R43-001", "REV-R45-001"]
    expected = {**accepted["findings"],
                "REV-R46-001": "RESOLVED_REVIEWED_A02_INVENTORY",
                "REV-R46-002": "RESOLVED_REVIEWED_A03_INDEX",
                "REV-R46-003": "RESOLVED_FROZEN_386_ONLY"}
    if not (active["candidate_decision"] == "ACCEPTED_WITH_FINDINGS_DEVELOPER_SCOPE" and
            active["reviewed_candidate"] == "f849d4428f37b332059e7ecadacdc8066f999720" and
            active["reviewed_tree"] == "1a6ac1818a9a7c10f88f8500b4b221e48019f00c" and
            active["previous_manager_checkpoint"] == "ASC-MGR-R46-A03" and
            active["manager_decision_revision"] == 2 and
            active["main_inventory"] == {
                "discovered": 789, "additions": 32, "remainder": 757,
                "required": 751, "unregistered_examples": 6} and
            active["readiness_budget"] == "EXHAUSTED" and
            all(x["active_packet"] == EVENT for x in (tasks, doc, dev, resume, roadmap, work, stat)) and
            stat["active_review"] == REVIEW and stat["research_sequence"]["status"] == "DESIGN_ONLY" and
            active["laboratory"] == {
                "total": 810,
                "offline_count": 806,
                "offline_sha256": "440c87ab4de768d5c285291ef9ee570d144aa3f96499b672663eb486f5f0a7e3",
                "prior_offline": "5eeb96d02ffb4e05406198b801ba5fb5799b50ec307ada2971d765af396f76d3",
                "previous": "bf5124520a8114b7dba425a702e4d961e4b8137b1a05ebaab8e479f7413e516f",
                "deferred_sha256": "aa710da161638982b60f298a10d691a882ac7a8c1d19149085ad6f58c9895261"}):
        raise ValueError("Candidate scope or enrollment mismatch")
    if not (active["findings"] == expected and op["open_findings"] == open_ids and
            accepted["findings"] == prior["findings"] and
            active["holds"] == accepted["holds"] == prior["holds"] and len(set(active["holds"])) == 9 and
            active["readiness_ms"] == prior["readiness"]["deadline_ms"] == 3000 and
            prior["readiness"]["cause"] == "UNKNOWN" and active["previous_merge_authorization"] == "UNKNOWN" and
            all(x["production_enabled"] is False for x in (doc, work, active, op, roadmap)) and
            op["merge_authorized"] is active["merge_authorized"] is False):
        raise ValueError("Finding or authority mismatch")
    if not (doc["id"] == active["documentation"] == "ASC-DOC-20261215-012" and
            doc["publication"] == "PREPARED_ONLY" and active["published_edition"] == "ASC-DOC-20261214-010" and
            op["packet"] == active["id"] == EVENT and active["integrated_status"] ==
            op["disposition"] == task["integration_status"] == STATUS and
            op["review"] == op["laboratory_scope"] == REVIEW and
            all(x["active_review"] == REVIEW for x in (work, doc, dev, roadmap, task)) and
            work["next_action"] == s2["next_work"] == active["next_action"] == op["next_action"] and
            work["next_action"].startswith("Return R46-A04 to the Manager") and
            "R45 accepted with separate X44" in task["progress"] and
            "remain under review" not in task["progress"] and
            "R46 integrated acceptance withheld on current main." in task["progress"]):
        raise ValueError("Active review mismatch")
