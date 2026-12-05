import copy
import json
from pathlib import Path

import pytest

from patch_agent.advisory_cache import TRACKER_URI, build_cache, convert_file, main, write_cache
from patch_agent.assessment import CONTRACT_ERRORS, validate_advisory_cache

FIXTURES = Path(__file__).parent / "fixtures" / "assessment"
FETCHED_AT = "2026-11-29T22:59:00Z"


@pytest.fixture
def tracker():
    return json.loads((FIXTURES / "tracker-sample.json").read_text(encoding="utf-8"))


@pytest.fixture
def built(tracker):
    return build_cache(tracker, release="bookworm", fetched_at=FETCHED_AT)


def test_real_tracker_records_become_resolved_advisories(built):
    cache, _ = built
    assert cache["packages"]["jq"] == [
        {"id": "CVE-2026-41257", "status": "resolved", "fixed_version": "1.6-2.1+deb12u2", "urgency": "not yet assigned"}]
    assert cache["packages"]["rsync"] == [
        {"id": "CVE-2026-70458", "status": "resolved", "fixed_version": "3.5.0+ds1-0+deb12u1", "urgency": "not yet assigned"}]


def test_envelope_names_the_tracker_and_the_release(built):
    cache, _ = built
    assert cache["schema_version"] == 1 and cache["release"] == "bookworm" and cache["fetched_at"] == FETCHED_AT
    assert cache["source"] == {"name": "debian-security-tracker", "uri": TRACKER_URI}


def test_result_passes_the_cache_contract(built):
    validate_advisory_cache(built[0])


def test_statuses_and_fixed_versions(built):
    demo = {a["id"]: a for a in built[0]["packages"]["demo-source"]}
    assert demo["CVE-2026-0001"]["fixed_version"] == "1:1.0-2" and demo["CVE-2026-0001"]["status"] == "resolved"
    assert (demo["CVE-2026-0010"]["status"], demo["CVE-2026-0010"]["fixed_version"]) == ("open", None)
    assert (demo["CVE-2026-0011"]["status"], demo["CVE-2026-0011"]["fixed_version"]) == ("undetermined", None)


def test_not_affected_marker_zero_is_kept(built):
    assert built[0]["packages"]["other-source"] == [
        {"id": "CVE-2026-0020", "status": "resolved", "fixed_version": "0", "urgency": "unimportant"}]


def test_other_releases_are_left_out(built):
    cache, _ = built
    assert "trixie-only" not in cache["packages"]
    assert [a["id"] for a in cache["packages"]["demo-source"]] == ["CVE-2026-0001", "CVE-2026-0010", "CVE-2026-0011"]
    trixie, _ = build_cache(json.loads((FIXTURES / "tracker-sample.json").read_text()), release="trixie", fetched_at=FETCHED_AT)
    assert trixie["packages"]["jq"][0]["fixed_version"] == "1.7.1-6+deb13u3"
    assert set(trixie["packages"]) == {"jq", "rsync", "demo-source", "trixie-only"}


def test_doubtful_records_become_undetermined_never_fixed(built):
    weird = {a["id"]: a for a in built[0]["packages"]["weird-source"]}
    assert weird["CVE-2026-0030"]["status"] == "undetermined"   # resolved without a fixed version
    assert weird["CVE-2026-0031"]["status"] == "undetermined"   # fixed version is not a Debian version
    assert weird["CVE-2026-0032"]["status"] == "undetermined"   # unknown status
    assert all(a["fixed_version"] is None for a in weird.values() if a["status"] == "undetermined")


def test_unknown_urgency_defaults_and_is_counted(built):
    weird = {a["id"]: a for a in built[0]["packages"]["weird-source"]}
    assert weird["CVE-2026-0033"] == {"id": "CVE-2026-0033", "status": "open", "fixed_version": None,
                                      "urgency": "not yet assigned"}


def test_invalid_names_and_ids_are_skipped_and_counted(built):
    cache, stats = built
    assert "Bad Name" not in cache["packages"]
    assert all(a["id"] != "bad id!" for a in cache["packages"]["weird-source"])
    assert stats["skipped_invalid_name_or_id"] == 2


def test_stats_add_up(built):
    cache, stats = built
    total = sum(len(v) for v in cache["packages"].values())
    assert stats["advisories"] == total == stats["resolved"] + stats["open"] + stats["undetermined"]
    assert stats["source_packages"] == len(cache["packages"])
    assert stats["adjusted_to_undetermined"] == 3 and stats["urgency_defaulted"] == 1


def test_output_is_sorted_and_deterministic(tracker):
    first = build_cache(tracker, release="bookworm", fetched_at=FETCHED_AT)
    shuffled = {k: tracker[k] for k in reversed(list(tracker))}
    second = build_cache(shuffled, release="bookworm", fetched_at=FETCHED_AT)
    assert first == second
    assert list(first[0]["packages"]) == sorted(first[0]["packages"])
    assert json.dumps(first[0]) == json.dumps(second[0])


def test_input_is_not_modified(tracker):
    before = copy.deepcopy(tracker)
    build_cache(tracker, release="bookworm", fetched_at=FETCHED_AT)
    assert tracker == before


def test_release_without_advisories_is_refused(tracker):
    with pytest.raises(ValueError, match="no advisory"):
        build_cache(tracker, release="bullseye", fetched_at=FETCHED_AT)


@pytest.mark.parametrize("release", ["", "Bookworm", "book worm", "../x"])
def test_invalid_release_name_is_refused(tracker, release):
    with pytest.raises(ValueError, match="release"):
        build_cache(tracker, release=release, fetched_at=FETCHED_AT)


@pytest.mark.parametrize("data", [[], "x", None, 5])
def test_non_object_tracker_data_is_refused(data):
    with pytest.raises(ValueError):
        build_cache(data, release="bookworm", fetched_at=FETCHED_AT)


def test_malformed_entries_are_ignored_not_fatal(tracker):
    tracker["junk"] = ["not", "a", "dict"]
    tracker["jq"]["CVE-2026-9999"] = "not a dict"
    tracker["jq"]["CVE-2026-9998"] = {"releases": []}
    cache, _ = build_cache(tracker, release="bookworm", fetched_at=FETCHED_AT)
    assert [a["id"] for a in cache["packages"]["jq"]] == ["CVE-2026-41257"]


def test_bad_fetched_at_is_caught_by_the_contract(tracker):
    cache, _ = build_cache(tracker, release="bookworm", fetched_at="yesterday")
    with pytest.raises(CONTRACT_ERRORS):
        validate_advisory_cache(cache)


# ---- files and the command ----------------------------------------------------

def test_convert_file_defaults_fetched_at_to_the_file_time(tmp_path):
    source = tmp_path / "tracker.json"
    source.write_text((FIXTURES / "tracker-sample.json").read_text(encoding="utf-8"), encoding="utf-8")
    import os
    os.utime(source, (1795993140, 1795993140))  # 2026-11-29T22:59:00Z
    cache, _ = convert_file(source, release="bookworm")
    assert cache["fetched_at"] == "2026-11-29T22:59:00Z"


def test_write_cache_round_trips_and_leaves_no_temp_file(built, tmp_path):
    out = tmp_path / "cache.json"
    write_cache(built[0], out)
    assert json.loads(out.read_text(encoding="utf-8")) == built[0]
    assert [p.name for p in tmp_path.iterdir()] == ["cache.json"]


def test_failed_write_keeps_the_previous_file(built, tmp_path, monkeypatch):
    out = tmp_path / "cache.json"
    out.write_text("old", encoding="utf-8")
    monkeypatch.setattr(json, "dump", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        write_cache(built[0], out)
    assert out.read_text(encoding="utf-8") == "old" and [p.name for p in tmp_path.iterdir()] == ["cache.json"]


def test_command_writes_a_valid_cache_and_prints_three_lines(tmp_path, capsys):
    out = tmp_path / "cache.json"
    code = main(["--input", str(FIXTURES / "tracker-sample.json"), "--release", "bookworm",
                 "--output", str(out), "--fetched-at", FETCHED_AT])
    lines = capsys.readouterr().out.strip().splitlines()
    assert code == 0 and len(lines) == 3 and lines[0].startswith("bookworm: 5 source packages")
    validate_advisory_cache(json.loads(out.read_text(encoding="utf-8")))


def test_command_reports_errors_without_writing(tmp_path, capsys):
    out = tmp_path / "cache.json"
    assert main(["--input", str(FIXTURES / "tracker-sample.json"), "--release", "bullseye", "--output", str(out)]) == 1
    assert "no advisory" in capsys.readouterr().err and not out.exists()
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert main(["--input", str(bad), "--release", "bookworm", "--output", str(out)]) == 1
    assert main(["--input", str(tmp_path / "missing.json"), "--release", "bookworm", "--output", str(out)]) == 1
    assert not out.exists()


# ---- with the matching engine, on the real jq/rsync records ----------------------

def test_real_records_drive_a_patch_decision_through_the_engine(built):
    from patch_agent.matching import assess

    origins = [{"uri": "http://security.debian.org/debian-security", "suite": "bookworm-security", "component": "main"}]
    evidence = {"schema_version": 1, "collected_at": "2026-11-30T09:00:02Z", "targets": ["vm-01"], "hosts": {"vm-01": {
        "status": "ok", "collected_at": "2026-11-30T09:00:00Z", "error": None, "packages": {
            "rsync:amd64": {"installed": "3.2.7-1+deb12u6", "source": {"name": "rsync", "version": "3.2.7-1+deb12u6"},
                            "candidates": [{"version": "3.5.0+ds1-0+deb12u1", "origins": origins,
                                            "source": {"name": "rsync", "version": "3.5.0+ds1-0+deb12u1"}}]},
            "jq:amd64": {"installed": "1.6-2.1+deb12u2", "source": {"name": "jq", "version": "1.6-2.1+deb12u2"},
                         "candidates": []}}}}}
    cache = copy.deepcopy(built[0])
    cache["fetched_at"] = "2026-11-30T08:00:00Z"
    out = assess(evidence, cache, assessed_at="2026-11-30T09:30:00Z")
    results = {r["package"]: r for r in out["results"]}
    assert results["rsync:amd64"]["status"] == "affected"
    assert results["rsync:amd64"]["decision"]["action"] == "patch"
    assert results["rsync:amd64"]["decision"]["proposed_version"] == "3.5.0+ds1-0+deb12u1"
    assert results["jq:amd64"]["status"] == "fixed" and results["jq:amd64"]["decision"] is None
