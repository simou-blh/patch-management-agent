import copy
import json
from pathlib import Path

import pytest

from patch_agent.assessment import CONTRACT_ERRORS, canonical_sha256, validate_assessment_result
from patch_agent.matching import assess

FIXTURES = Path(__file__).parent / "fixtures" / "assessment"
ASSESSED_AT = "2026-10-30T09:30:00Z"
ORIGINS = [{"uri": "https://repo.example.invalid/debian", "suite": "bookworm-security", "component": "main"}]
DEMO = "demo-package:amd64"


def candidate(version, source=None):
    return {"version": version, "origins": ORIGINS,
            "source": None if source is None else {"name": source[0], "version": source[1]}}


def package(installed, source, candidates=()):
    return {"installed": installed, "candidates": list(candidates),
            "source": None if source is None else {"name": source[0], "version": source[1]}}


def vulnerable(candidates=None):
    if candidates is None:
        candidates = [candidate("1:1.0-2", ("demo-source", "1:1.0-2"))]
    return package("1:1.0-1", ("demo-source", "1:1.0-1"), candidates)


def evidence_of(hosts):
    return {"schema_version": 1, "collected_at": "2026-10-30T09:00:02Z", "targets": sorted(hosts),
            "hosts": {name: {"status": "ok", "collected_at": "2026-10-30T09:00:00Z",
                             "packages": packages, "error": None} for name, packages in hosts.items()}}


@pytest.fixture
def cache():
    return json.loads((FIXTURES / "advisory-cache-valid.json").read_text(encoding="utf-8"))


def one(packages, cache, package_id=DEMO):
    out = assess(evidence_of({"vm-01": packages}), cache, assessed_at=ASSESSED_AT)
    [result] = [r for r in out["results"] if r["package"] == package_id]
    return result


def add_advisory(cache, source, advisory_id, fixed, urgency="high", status="resolved"):
    cache["packages"].setdefault(source, []).append(
        {"id": advisory_id, "status": status, "fixed_version": fixed, "urgency": urgency})


# ---- the patch path ---------------------------------------------------------

def test_vulnerable_package_gets_a_patch_decision(cache):
    result = one({DEMO: vulnerable()}, cache)
    assert result["status"] == "affected"
    assert result["findings"] == [{"advisory_id": "CVE-2026-0001", "status": "affected",
                                   "fixed_version": "1:1.0-2", "urgency": "high",
                                   "reason": "installed_before_fix"}]
    assert result["decision"] == {
        "action": "patch", "proposed_version": "1:1.0-2", "proposed_source_version": "1:1.0-2",
        "priority": "high", "reason": "Candidate 1:1.0-2 (source 1:1.0-2) resolves CVE-2026-0001."}


def test_lowest_resolving_candidate_wins_and_older_ones_are_ignored(cache):
    candidates = [candidate("1:0.9-1", ("demo-source", "1:0.9-1")),
                  candidate("1:1.0-1", ("demo-source", "1:1.0-1")),
                  candidate("1:1.0-3", ("demo-source", "1:1.0-3")),
                  candidate("1:1.0-2", ("demo-source", "1:1.0-2"))]
    decision = one({DEMO: vulnerable(candidates)}, cache)["decision"]
    assert (decision["action"], decision["proposed_version"]) == ("patch", "1:1.0-2")


def test_candidate_must_resolve_every_affected_advisory(cache):
    add_advisory(cache, "demo-source", "CVE-2026-0008", "1:1.0-3", urgency="low")
    candidates = [candidate("1:1.0-2", ("demo-source", "1:1.0-2")),
                  candidate("1:1.0-3", ("demo-source", "1:1.0-3"))]
    decision = one({DEMO: vulnerable(candidates)}, cache)["decision"]
    assert decision["proposed_version"] == "1:1.0-3"
    assert decision["priority"] == "high"
    assert "CVE-2026-0001, CVE-2026-0008" in decision["reason"]


def test_binary_version_may_differ_from_its_source_version(cache):
    candidates = [candidate("1:1.0-2+b1", ("demo-source", "1:1.0-2"))]
    decision = one({DEMO: vulnerable(candidates)}, cache)["decision"]
    assert (decision["proposed_version"], decision["proposed_source_version"]) == ("1:1.0-2+b1", "1:1.0-2")


def test_source_version_decides_not_the_binary_version(cache):
    # A rebuild is a newer binary version, but its source is still below the fix.
    candidates = [candidate("1:1.0-1+b1", ("demo-source", "1:1.0-1"))]
    decision = one({DEMO: vulnerable(candidates)}, cache)["decision"]
    assert decision["action"] == "defer"
    assert "no available candidate resolves it" in decision["reason"]


# ---- deferrals --------------------------------------------------------------

def test_candidate_with_unknown_source_defers(cache):
    decision = one({DEMO: vulnerable([candidate("1:1.0-2")])}, cache)["decision"]
    assert decision["action"] == "defer"
    assert decision["proposed_version"] is None and decision["proposed_source_version"] is None
    assert "unknown source" in decision["reason"]


def test_no_newer_candidate_defers(cache):
    candidates = [candidate("1:1.0-1", ("demo-source", "1:1.0-1"))]
    decision = one({DEMO: vulnerable(candidates)}, cache)["decision"]
    assert decision["action"] == "defer" and "no newer candidate" in decision["reason"]
    assert one({DEMO: vulnerable([])}, cache)["decision"]["action"] == "defer"


def test_candidate_from_another_source_package_is_ignored(cache):
    candidates = [candidate("1:1.0-2", ("other-source", "1:1.0-2"))]
    assert one({DEMO: vulnerable(candidates)}, cache)["decision"]["action"] == "defer"


def test_unorderable_candidate_version_is_ignored(cache):
    candidates = [candidate("???", ("demo-source", "1:1.0-2"))]
    assert one({DEMO: vulnerable(candidates)}, cache)["decision"]["action"] == "defer"


def test_open_advisory_defers_with_its_priority(cache):
    result = one({"open-package:amd64": package("2.0-1", ("open-source", "2.0-1"))}, cache, "open-package:amd64")
    assert result["status"] == "affected"
    assert result["decision"] == {"action": "defer", "proposed_version": None, "proposed_source_version": None,
                                  "priority": "low", "reason": "No fixed version is published for CVE-2026-0002."}


def test_undetermined_advisory_defers(cache):
    result = one({"pending-package:amd64": package("3.0-1", ("pending-source", "3.0-1"))}, cache,
                 "pending-package:amd64")
    assert result["status"] == "uncertain"
    assert result["decision"]["action"] == "defer" and result["decision"]["priority"] == "medium"


def test_an_undetermined_advisory_defers_the_whole_package(cache):
    add_advisory(cache, "demo-source", "CVE-2026-0009", None, urgency="low", status="undetermined")
    decision = one({DEMO: vulnerable()}, cache)["decision"]
    assert decision["action"] == "defer" and decision["priority"] == "high"


def test_unknown_source_defers_with_medium_priority(cache):
    result = one({"mystery:amd64": package("3.1-1", None)}, cache, "mystery:amd64")
    assert (result["status"], result["findings"]) == ("uncertain", [])
    assert result["decision"]["action"] == "defer" and result["decision"]["priority"] == "medium"


# ---- packages that need nothing ---------------------------------------------

def test_fixed_package_has_no_decision(cache):
    result = one({DEMO: package("1:1.0-2", ("demo-source", "1:1.0-2"))}, cache)
    assert (result["status"], result["decision"]) == ("fixed", None)
    assert result["findings"][0]["reason"] == "installed_at_or_after_fix"


def test_package_without_advisories_is_recorded_as_assessed(cache):
    result = one({"clean-package:amd64": package("4.2-1", ("clean-source", "4.2-1"))}, cache, "clean-package:amd64")
    assert (result["status"], result["findings"], result["decision"]) == ("no_known_advisory", [], None)


def test_not_affected_marker_counts_as_fixed(cache):
    add_advisory(cache, "clean-source", "CVE-2026-0020", "0", urgency="unimportant")
    result = one({"clean-package:amd64": package("4.2-1", ("clean-source", "4.2-1"))}, cache, "clean-package:amd64")
    assert result["status"] == "fixed"


# ---- priority ---------------------------------------------------------------

@pytest.mark.parametrize("urgency,priority", [
    ("unimportant", "low"), ("low", "low"), ("medium", "medium"), ("high", "high"),
    ("not yet assigned", "medium"), ("end-of-life", "medium")])
def test_priority_from_urgency(cache, urgency, priority):
    cache["packages"]["demo-source"][0]["urgency"] = urgency
    assert one({DEMO: vulnerable()}, cache)["decision"]["priority"] == priority


def test_priority_is_the_highest_among_affected_findings(cache):
    cache["packages"]["demo-source"][0]["urgency"] = "low"
    add_advisory(cache, "demo-source", "CVE-2026-0008", "1:1.0-2", urgency="medium")
    assert one({DEMO: vulnerable()}, cache)["decision"]["priority"] == "medium"


# ---- whole assessments ------------------------------------------------------

def test_fleet_assessment_covers_every_host_and_package_in_order(cache):
    hosts = {"vm-02": {DEMO: package("1:1.0-2", ("demo-source", "1:1.0-2"))},
             "vm-01": {DEMO: vulnerable(), "mystery:amd64": package("3.1-1", None)}}
    out = assess(evidence_of(hosts), cache, assessed_at=ASSESSED_AT)
    assert [(r["host"], r["package"], r["status"]) for r in out["results"]] == [
        ("vm-01", DEMO, "affected"), ("vm-01", "mystery:amd64", "uncertain"), ("vm-02", DEMO, "fixed")]
    validate_assessment_result(out)


def test_result_is_bound_to_its_inputs(cache):
    evidence = evidence_of({"vm-01": {DEMO: vulnerable()}})
    out = assess(evidence, cache, assessed_at=ASSESSED_AT)
    assert out["evidence_sha256"] == canonical_sha256(evidence)
    assert out["advisory_cache_sha256"] == canonical_sha256(cache)
    assert out["evidence_collected_at"] == evidence["collected_at"]
    assert out["advisory_fetched_at"] == cache["fetched_at"]
    assert out["release"] == "bookworm"


def test_assessment_is_deterministic_and_leaves_inputs_untouched(cache):
    evidence = evidence_of({"vm-01": {DEMO: vulnerable(), "mystery:amd64": package("3.1-1", None)}})
    before = copy.deepcopy((evidence, cache))
    first = assess(evidence, cache, assessed_at=ASSESSED_AT)
    second = assess(evidence, cache, assessed_at=ASSESSED_AT)
    assert first == second and (evidence, cache) == before
    first["results"][0]["source"]["name"] = "changed"
    assert evidence["hosts"]["vm-01"]["packages"][DEMO]["source"]["name"] == "demo-source"


# ---- refusals ---------------------------------------------------------------

def test_failed_host_is_refused(cache):
    evidence = evidence_of({"vm-01": {DEMO: vulnerable()}})
    evidence["hosts"]["vm-01"].update(status="error", packages={}, error={"code": "unreachable", "message": "down"})
    with pytest.raises(ValueError, match="inspection failed"):
        assess(evidence, cache, assessed_at=ASSESSED_AT)


@pytest.mark.parametrize("which", ["installed", "source"])
def test_unparseable_versions_are_refused(cache, which):
    bad = package("!!!", ("demo-source", "1:1.0-1")) if which == "installed" else package("1:1.0-1", ("demo-source", "!!!"))
    with pytest.raises(ValueError, match="unparseable"):
        one({DEMO: bad}, cache)


def test_assessment_time_before_its_inputs_is_refused(cache):
    with pytest.raises(ValueError):
        assess(evidence_of({"vm-01": {DEMO: vulnerable()}}), cache, assessed_at="2026-10-30T08:59:00Z")


def test_invalid_inputs_are_refused(cache):
    evidence = evidence_of({"vm-01": {DEMO: vulnerable()}})
    broken_evidence = copy.deepcopy(evidence)
    broken_evidence["extra"] = 1
    with pytest.raises(CONTRACT_ERRORS):
        assess(broken_evidence, cache, assessed_at=ASSESSED_AT)
    broken_cache = copy.deepcopy(cache)
    broken_cache["extra"] = 1
    with pytest.raises(CONTRACT_ERRORS):
        assess(evidence, broken_cache, assessed_at=ASSESSED_AT)
    with pytest.raises(CONTRACT_ERRORS):
        assess(evidence, cache, assessed_at="yesterday")
