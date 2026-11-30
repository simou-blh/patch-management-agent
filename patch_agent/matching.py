"""Match advisories to inspected packages and produce an assessment result.

Offline and deterministic: the caller supplies trusted evidence, an advisory cache and the
assessment time. Nothing here fetches data, reads the clock or the evidence store, judges
evidence freshness (the collector does), or approves anything. The release of the hosts is
not recorded in evidence; the caller must make sure it equals the cache release.
"""

from copy import deepcopy
from functools import cmp_to_key

from patch_agent.assessment import canonical_sha256, validate_advisory_cache, validate_assessment_result
from patch_agent.debversion import compare_versions, is_fixed, parse_version
from patch_agent.evidence import validate_evidence_contract

# Debian urgency -> plan priority. Anything else (not yet assigned, end-of-life) is medium;
# critical is never produced automatically.
PRIORITIES = {"unimportant": "low", "low": "low", "medium": "medium", "high": "high"}
PRIORITY_ORDER = ("low", "medium", "high")


def _parses(version: str) -> bool:
    try:
        parse_version(version)
    except ValueError:
        return False
    return True


def _priority(urgencies) -> str:
    ranks = [PRIORITY_ORDER.index(PRIORITIES.get(urgency, "medium")) for urgency in urgencies]
    return PRIORITY_ORDER[max(ranks)] if ranks else "medium"


def _finding(advisory: dict, source_version: str) -> dict:
    if advisory["status"] == "resolved":
        fixed = advisory["fixed_version"]
        # Advisories carry source package versions, so the source version is compared.
        if is_fixed(source_version, fixed):
            status, reason = "fixed", "installed_at_or_after_fix"
        else:
            status, reason = "affected", "installed_before_fix"
    elif advisory["status"] == "open":
        status, reason, fixed = "affected", "advisory_open", None
    else:
        status, reason, fixed = "uncertain", "advisory_undetermined", None
    return {"advisory_id": advisory["id"], "status": status, "fixed_version": fixed,
            "urgency": advisory["urgency"], "reason": reason}


def _choose_candidate(package: dict, source: dict, fixes: list):
    """Lowest newer candidate whose source resolves every fix, else (None, why)."""
    newer = [c for c in package["candidates"]
             if _parses(c["version"]) and compare_versions(c["version"], package["installed"]) > 0]
    if not newer:
        return None, "no newer candidate version is available"
    newer.sort(key=cmp_to_key(lambda a, b: compare_versions(a["version"], b["version"])))
    source_unknown = False
    for candidate in newer:
        candidate_source = candidate["source"]
        if candidate_source is None or not _parses(candidate_source["version"]):
            source_unknown = True
            continue
        if candidate_source["name"] != source["name"]:
            continue
        if all(is_fixed(candidate_source["version"], fix) for fix in fixes):
            return candidate, None
    if source_unknown:
        return None, "a newer candidate has an unknown source, so the fix cannot be confirmed"
    return None, "no available candidate resolves it"


def _defer(priority: str, reason: str) -> dict:
    return {"action": "defer", "proposed_version": None, "proposed_source_version": None,
            "priority": priority, "reason": reason}


def _assess_package(host: str, package_id: str, package: dict, advisories: dict) -> dict:
    source = deepcopy(package["source"])
    result = {"host": host, "package": package_id, "installed": package["installed"],
              "source": source, "status": "uncertain", "findings": [], "decision": None}
    if source is None:
        result["decision"] = _defer("medium", "The source package is unknown, so advisories cannot be matched.")
        return result
    if not (_parses(package["installed"]) and _parses(source["version"])):
        raise ValueError(f"{host}/{package_id}: unparseable installed or source version; correct the evidence")

    findings = [_finding(advisory, source["version"])
                for advisory in sorted(advisories.get(source["name"], []), key=lambda a: a["id"])]
    result["findings"] = findings
    affected = [f for f in findings if f["status"] == "affected"]
    uncertain = [f for f in findings if f["status"] == "uncertain"]
    if affected:
        result["status"] = "affected"
    elif uncertain:
        result["status"] = "uncertain"
    elif findings:
        result["status"] = "fixed"
    else:
        result["status"] = "no_known_advisory"
    if not (affected or uncertain):
        return result

    priority = _priority([f["urgency"] for f in affected + uncertain])
    ids = ", ".join(f["advisory_id"] for f in affected)
    if uncertain:
        result["decision"] = _defer(priority, "An advisory on this package is undetermined, so the package is deferred.")
    elif any(f["fixed_version"] is None for f in affected):
        result["decision"] = _defer(priority, f"No fixed version is published for {ids}.")
    else:
        candidate, why = _choose_candidate(package, source, [f["fixed_version"] for f in affected])
        if candidate is None:
            result["decision"] = _defer(priority, f"Deferred for {ids}: {why}.")
        else:
            result["decision"] = {
                "action": "patch", "proposed_version": candidate["version"],
                "proposed_source_version": candidate["source"]["version"], "priority": priority,
                "reason": f"Candidate {candidate['version']} (source {candidate['source']['version']}) resolves {ids}."}
    return result


def assess(evidence: dict, cache: dict, *, assessed_at: str) -> dict:
    """Assess every package of every host and return a validated assessment result.

    Raises ValidationError or ValueError for invalid inputs, a failed host, an
    unparseable installed or source version, or an assessment time before its inputs.
    """
    validate_evidence_contract(evidence)
    validate_advisory_cache(cache)
    results = []
    for host in sorted(evidence["hosts"]):
        record = evidence["hosts"][host]
        if record["status"] != "ok":
            raise ValueError(f"{host}: inspection failed; assess only successful hosts")
        for package_id in sorted(record["packages"]):
            results.append(_assess_package(host, package_id, record["packages"][package_id], cache["packages"]))
    assessment = {
        "schema_version": 1, "assessed_at": assessed_at,
        "evidence_collected_at": evidence["collected_at"], "evidence_sha256": canonical_sha256(evidence),
        "advisory_fetched_at": cache["fetched_at"], "advisory_cache_sha256": canonical_sha256(cache),
        "release": cache["release"], "results": results}
    validate_assessment_result(assessment)
    return assessment
