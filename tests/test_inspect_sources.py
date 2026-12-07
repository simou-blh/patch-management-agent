"""Candidate source from ``apt-cache show`` (sample output only; not run on a lab host)."""

import importlib.util
import json
from pathlib import Path

import pytest

from patch_agent.evidence import validate_evidence_contract

MODULE_PATH = Path(__file__).resolve().parent.parent / "playbooks" / "library" / "inspect_packages.py"
spec = importlib.util.spec_from_file_location("inspect_packages_under_test", MODULE_PATH)
inspect_packages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inspect_packages)

INSTALLED = (
    "rsync\t3.2.7-1+deb12u6\trsync\t3.2.7-1+deb12u6\tamd64\tii \n"
    "demo-package\t1:1.0-1\tdemo-source\t1:1.0-1\tamd64\tii \n"
    "tzdata\t2024a-0+deb12u1\ttzdata\t2024a-0+deb12u1\tall\tii \n"
)
POLICY = """rsync:
  Installed: 3.2.7-1+deb12u6
  Candidate: 3.5.0+ds1-0+deb12u1
  Version table:
     3.5.0+ds1-0+deb12u1 500
        500 http://security.debian.org/debian-security bookworm-security/main amd64 Packages
 *** 3.2.7-1+deb12u6 500
        500 http://deb.debian.org/debian bookworm/main amd64 Packages
        100 /var/lib/dpkg/status
demo-package:
  Installed: 1:1.0-1
  Candidate: 1:1.0-2+b1
  Version table:
     1:1.0-2+b1 500
        500 https://repo.example.invalid/debian bookworm-security/main amd64 Packages
 *** 1:1.0-1 100
        100 /var/lib/dpkg/status
tzdata:
  Installed: 2024a-0+deb12u1
  Candidate: 2025b-0+deb12u1
  Version table:
     2025b-0+deb12u1 500
        500 http://security.debian.org/debian-security bookworm-security/main all Packages
 *** 2024a-0+deb12u1 500
        500 http://deb.debian.org/debian bookworm/main all Packages
"""
SHOW = """Package: rsync
Version: 3.5.0+ds1-0+deb12u1
Architecture: amd64
Maintainer: Paul Slootman <paul@debian.org>
Description: fast, versatile, remote (and local) file-copying tool
 rsync is a file transfer program, with accents: éè ü
 .
 Source: this continuation line must be ignored
Description-md5: 0123456789abcdef0123456789abcdef

Package: rsync
Version: 3.2.7-1+deb12u6
Architecture: amd64
Source: rsync (3.2.7-1+deb12u6)
Description: fast, versatile, remote (and local) file-copying tool

Package: demo-package
Version: 1:1.0-2+b1
Architecture: amd64
Source: demo-source (1:1.0-2)
Description: demo

Package: tzdata
Version: 2025b-0+deb12u1
Architecture: all
Description: time zone and daylight-saving time data
"""


def candidates(packages, key):
    return {c["version"]: c["source"] for c in packages[key]["candidates"]}


# ---- parse_apt_show -----------------------------------------------------------

def test_source_with_version_is_taken_as_written():
    sources = inspect_packages.parse_apt_show(SHOW)
    assert sources[("rsync", "amd64", "3.2.7-1+deb12u6")] == {"name": "rsync", "version": "3.2.7-1+deb12u6"}


def test_rebuild_keeps_the_source_version_not_the_binary_version():
    sources = inspect_packages.parse_apt_show(SHOW)
    assert sources[("demo-package", "amd64", "1:1.0-2+b1")] == {"name": "demo-source", "version": "1:1.0-2"}


def test_missing_source_field_means_same_name_and_version_as_the_binary():
    sources = inspect_packages.parse_apt_show(SHOW)
    assert sources[("rsync", "amd64", "3.5.0+ds1-0+deb12u1")] == {"name": "rsync", "version": "3.5.0+ds1-0+deb12u1"}
    assert sources[("tzdata", "all", "2025b-0+deb12u1")] == {"name": "tzdata", "version": "2025b-0+deb12u1"}


def test_source_field_without_version_uses_the_binary_version():
    text = "Package: libfoo1\nVersion: 2.0-1+b2\nArchitecture: amd64\nSource: foo\n"
    assert inspect_packages.parse_apt_show(text)[("libfoo1", "amd64", "2.0-1+b2")] == {"name": "foo", "version": "2.0-1+b2"}


def test_continuation_lines_are_ignored():
    text = "Package: a-pkg\nVersion: 1-1\nArchitecture: amd64\nDescription: x\n Source: evil (9)\n"
    assert inspect_packages.parse_apt_show(text)[("a-pkg", "amd64", "1-1")] == {"name": "a-pkg", "version": "1-1"}


@pytest.mark.parametrize("field", ["Foo", "bad name (1)", "foo (1 2)", "foo (1", "x (1)", ""])
def test_unusable_source_field_is_unknown_not_guessed(field):
    text = f"Package: a-pkg\nVersion: 1-1\nArchitecture: amd64\nSource: {field}\n"
    assert ("a-pkg", "amd64", "1-1") not in inspect_packages.parse_apt_show(text)


@pytest.mark.parametrize("missing", ["Package", "Version", "Architecture"])
def test_stanza_missing_a_key_field_is_ignored(missing):
    fields = {"Package": "a-pkg", "Version": "1-1", "Architecture": "amd64"}
    del fields[missing]
    text = "".join(f"{k}: {v}\n" for k, v in fields.items())
    assert inspect_packages.parse_apt_show(text) == {}


def test_first_stanza_wins_for_a_repeated_key():
    text = ("Package: a-pkg\nVersion: 1-1\nArchitecture: amd64\nSource: first (1-1)\n\n"
            "Package: a-pkg\nVersion: 1-1\nArchitecture: amd64\nSource: second (1-1)\n")
    assert inspect_packages.parse_apt_show(text)[("a-pkg", "amd64", "1-1")]["name"] == "first"


def test_empty_and_garbage_input_give_nothing():
    assert inspect_packages.parse_apt_show("") == {}
    assert inspect_packages.parse_apt_show("E: No packages found\n") == {}


# ---- collect ------------------------------------------------------------------

def test_candidates_get_their_own_source():
    packages = inspect_packages.collect(INSTALLED, POLICY, SHOW)
    assert candidates(packages, "rsync:amd64") == {
        "3.5.0+ds1-0+deb12u1": {"name": "rsync", "version": "3.5.0+ds1-0+deb12u1"},
        "3.2.7-1+deb12u6": {"name": "rsync", "version": "3.2.7-1+deb12u6"}}
    assert candidates(packages, "demo-package:amd64") == {"1:1.0-2+b1": {"name": "demo-source", "version": "1:1.0-2"}}


def test_architecture_all_packages_match_their_all_stanza():
    packages = inspect_packages.collect(INSTALLED, POLICY, SHOW)
    assert candidates(packages, "tzdata:all")["2025b-0+deb12u1"] == {"name": "tzdata", "version": "2025b-0+deb12u1"}


def test_candidate_without_a_stanza_stays_unknown():
    show = SHOW.split("\n\n")[0] + "\n"  # only the rsync 3.5.0 stanza
    packages = inspect_packages.collect(INSTALLED, POLICY, show)
    assert candidates(packages, "rsync:amd64")["3.5.0+ds1-0+deb12u1"] is not None
    assert candidates(packages, "rsync:amd64")["3.2.7-1+deb12u6"] is None
    assert candidates(packages, "demo-package:amd64") == {"1:1.0-2+b1": None}


def test_stanza_of_another_architecture_is_not_used():
    show = SHOW.replace("Architecture: amd64", "Architecture: i386")
    packages = inspect_packages.collect(INSTALLED, POLICY, show)
    assert candidates(packages, "rsync:amd64") == {"3.5.0+ds1-0+deb12u1": None, "3.2.7-1+deb12u6": None}


@pytest.mark.parametrize("show", [None, "", "E: No packages found\n"])
def test_without_show_output_every_candidate_source_stays_null(show):
    packages = inspect_packages.collect(INSTALLED, POLICY, show)
    assert all(c["source"] is None for p in packages.values() for c in p["candidates"])
    assert packages == inspect_packages.collect(INSTALLED, POLICY)  # old two-argument call unchanged


def test_installed_source_is_unchanged_by_show_output():
    with_show = inspect_packages.collect(INSTALLED, POLICY, SHOW)
    without = inspect_packages.collect(INSTALLED, POLICY)
    assert {k: v["source"] for k, v in with_show.items()} == {k: v["source"] for k, v in without.items()}


def test_candidate_sources_are_independent_objects():
    packages = inspect_packages.collect(INSTALLED, POLICY, SHOW)
    packages["rsync:amd64"]["candidates"][0]["source"]["name"] = "changed"
    again = inspect_packages.collect(INSTALLED, POLICY, SHOW)
    assert again["rsync:amd64"]["candidates"][0]["source"]["name"] == "rsync"


def test_result_is_deterministic():
    assert inspect_packages.collect(INSTALLED, POLICY, SHOW) == inspect_packages.collect(INSTALLED, POLICY, SHOW)


def test_host_record_is_valid_evidence_with_candidate_sources():
    record = inspect_packages.host_record(INSTALLED, POLICY, collected_at="2026-11-30T09:00:00Z", show_text=SHOW)
    evidence = {"schema_version": 1, "collected_at": "2026-11-30T09:00:02Z", "targets": ["vm-01"],
                "hosts": {"vm-01": record}}
    validate_evidence_contract(evidence)
    json.dumps(evidence)


# ---- _run ---------------------------------------------------------------------

def test_run_can_keep_output_of_a_failing_command_and_decodes_leniently(monkeypatch):
    seen = {}

    class Done:
        stdout = "ok"

    def fake_run(command, **kwargs):
        seen.update(kwargs)
        return Done()

    monkeypatch.setattr(inspect_packages.subprocess, "run", fake_run)
    assert inspect_packages._run(["apt-cache", "show", "x"], timeout=5, check=False) == "ok"
    assert seen["check"] is False and seen["errors"] == "replace" and seen["timeout"] == 5
    inspect_packages._run(["x"])
    assert seen["check"] is True


# ---- with the matching engine (needs the merged engine in the repo) ------------

def test_real_shaped_evidence_now_produces_a_patch_decision():
    from patch_agent.matching import assess

    fixtures = Path(__file__).resolve().parent / "fixtures" / "assessment"
    cache = json.loads((fixtures / "advisory-cache-valid.json").read_text(encoding="utf-8"))
    policy = ("demo-package:\n  Installed: 1:1.0-1\n  Candidate: 1:1.0-2\n  Version table:\n"
              "     1:1.0-2 500\n        500 https://repo.example.invalid/debian bookworm-security/main amd64 Packages\n"
              " *** 1:1.0-1 100\n        100 /var/lib/dpkg/status\n")
    show = "Package: demo-package\nVersion: 1:1.0-2\nArchitecture: amd64\nSource: demo-source (1:1.0-2)\n"
    record = inspect_packages.host_record(
        "demo-package\t1:1.0-1\tdemo-source\t1:1.0-1\tamd64\tii \n", policy,
        collected_at="2026-10-30T09:00:00Z", show_text=show)
    evidence = {"schema_version": 1, "collected_at": "2026-10-30T09:00:02Z", "targets": ["vm-01"],
                "hosts": {"vm-01": record}}
    out = assess(evidence, cache, assessed_at="2026-10-30T09:30:00Z")
    [result] = out["results"]
    assert result["decision"]["action"] == "patch" and result["decision"]["proposed_version"] == "1:1.0-2"
