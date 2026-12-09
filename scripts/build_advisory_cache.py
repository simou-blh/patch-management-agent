"""Build the advisory cache from Debian's official tracker JSON (S2.2).

Fetches https://security-tracker.debian.org/tracker/data/json once (the
dataset the advisory-cache contract names as its source), maps the requested
suite's slice into the advisory-cache v1 contract, validates it, and writes
data/advisory-cache.json. No scraping, no HTML, one official dataset.

Usage (WSL, from the clone):
  uv run --no-sync python scripts/build_advisory_cache.py --probe
  uv run --no-sync python scripts/build_advisory_cache.py --packages rsync,curl,openssl
  uv run --no-sync python scripts/build_advisory_cache.py      # full bookworm slice
"""

import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from patch_agent.assessment import validate_advisory_cache  # noqa: E402

TRACKER_URL = "https://security-tracker.debian.org/tracker/data/json"
OUT = Path(__file__).resolve().parent.parent / "data" / "advisory-cache.json"


def fetch(url: str, timeout: float = 180.0) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "patch-agent-lab/1.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def probe(data: bytes) -> None:
    doc = json.loads(data)
    names = sorted(doc)[:5]
    print(f"sources in dataset: {len(doc)}")
    print("first source names:", names)
    print("sample keys:", sorted(doc[names[0]].keys()))
    print(json.dumps(doc[names[0]], indent=1)[:1200])


def map_package(entry: dict, suite: str) -> list | None:
    """Map one tracker source-package entry to advisory-cache v1 advisories.

    Tracker conventions preserved: the CVE/DSA id is the entry key;
    ``fixed_version: "0"`` means "not vulnerable in this suite" (the matching
    engine's ``is_fixed`` handles it); status ``open`` means still vulnerable
    in the suite (matching maps it to ``affected``).
    """
    advisories = []
    for ident, record in entry.items():
        if not isinstance(record, dict):
            continue
        if not str(ident).upper().startswith(("CVE", "DSA", "DTSA", "DLA")):
            continue
        releases = record.get("releases", {})
        suite_record = releases.get(suite)
        if suite_record is None:
            continue
        status = suite_record.get("status", "unknown")
        fixed = suite_record.get("fixed_version")
        urgency = record.get("urgency") or suite_record.get("urgency") or "not yet assigned"
        if status == "open" or fixed in (None, ""):
            out_status = "open" if status == "open" else "undetermined"
            advisories.append({"id": ident, "status": out_status,
                               "fixed_version": None, "urgency": urgency})
        else:
            advisories.append({"id": ident, "status": "resolved",
                               "fixed_version": fixed, "urgency": urgency})
    return advisories or None


def build(data: bytes, suite: str, only_packages: set[str] | None) -> dict:
    doc = json.loads(data)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    packages, matched, skipped = {}, 0, 0
    for source_name, entry in doc.items():
        if only_packages and source_name not in only_packages:
            continue
        advisories = map_package(entry, suite)
        if advisories is None:
            skipped += 1
            continue
        packages[source_name] = advisories
        matched += 1
    return {"schema_version": 1, "fetched_at": now, "release": suite,
            "source": {"name": "debian-security-tracker", "uri": TRACKER_URL},
            "packages": packages}, matched, skipped


def main(argv):
    suite, only, do_probe = "bookworm", None, False
    args = list(argv)
    while args:
        arg = args.pop(0)
        if arg == "--suite":
            suite = args.pop(0)
        elif arg == "--packages":
            only = {p.strip() for p in args.pop(0).split(",") if p.strip()}
        elif arg == "--probe":
            do_probe = True
    print(f"fetching {TRACKER_URL} (one official dataset — check size before full use)")
    data = fetch(TRACKER_URL)
    print(f"downloaded {len(data) / 1024 / 1024:.1f} MB")
    if do_probe:
        probe(data)
        return 0
    cache, matched, skipped = build(data, suite, only)
    validate_advisory_cache(cache)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(cache, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
    print(f"advisories for {matched} source package(s); {skipped} without suite advisories")
    print(f"published (validated): {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
