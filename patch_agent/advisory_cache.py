"""Convert Debian security tracker data into a validated advisory cache (offline).

The input is the tracker's ``data/json`` document already saved on disk: nothing here
downloads, reads the clock for the data, or touches the evidence store. The output is an
advisory cache for ONE release, keyed by source package, that passes
``patch_agent.assessment.validate_advisory_cache``.

Conservative rules (a doubtful record becomes "undetermined", never "fixed"):
- an advisory with no entry for the release is left out;
- ``resolved`` needs a fixed version that is a valid Debian version (``0`` means "not
  affected in this release"); otherwise the advisory becomes ``undetermined``;
- an unknown status becomes ``undetermined``; an unknown or missing urgency becomes
  ``not yet assigned``;
- a source package name or advisory id the contract cannot hold is skipped and counted.
The counts are returned so the operator can see what was adjusted.

Operator command::

    python -m patch_agent.advisory_cache --input tracker.json --release bookworm \\
        --output advisory-cache.json [--fetched-at 2026-11-29T22:59:00Z]

``--fetched-at`` defaults to the modification time of the input file (when it was saved).
"""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import tempfile

from patch_agent.assessment import CONTRACT_ERRORS, validate_advisory_cache
from patch_agent.debversion import parse_version

TRACKER_NAME = "debian-security-tracker"
TRACKER_URI = "https://security-tracker.debian.org/tracker/data/json"
STATUSES = ("resolved", "open", "undetermined")
URGENCIES = ("unimportant", "low", "medium", "high", "not yet assigned", "end-of-life")
SOURCE_NAME = re.compile(r"[a-z0-9][a-z0-9+.-]+")
ADVISORY_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
RELEASE_NAME = re.compile(r"[a-z][a-z0-9-]*")


def _valid_fixed_version(value) -> bool:
    if not isinstance(value, str) or not value or re.search(r"\s", value):
        return False
    try:
        parse_version(value)
    except ValueError:
        return False
    return True


def build_cache(tracker: dict, *, release: str, fetched_at: str, uri: str = TRACKER_URI):
    """Return ``(cache, stats)`` for one release. Raises ValueError if nothing applies."""
    if not isinstance(tracker, dict):
        raise ValueError("tracker data must be a JSON object keyed by source package")
    if not RELEASE_NAME.fullmatch(release):
        raise ValueError(f"invalid release name {release!r}")
    stats = {"source_packages": 0, "advisories": 0, "resolved": 0, "open": 0, "undetermined": 0,
             "adjusted_to_undetermined": 0, "urgency_defaulted": 0, "skipped_invalid_name_or_id": 0}
    packages = {}
    for source in sorted(tracker):
        entries = tracker[source]
        if not isinstance(entries, dict):
            continue
        advisories = []
        for advisory_id in sorted(entries):
            entry = entries[advisory_id]
            releases = entry.get("releases") if isinstance(entry, dict) else None
            info = releases.get(release) if isinstance(releases, dict) else None
            if not isinstance(info, dict):
                continue  # not tracked for this release
            if not SOURCE_NAME.fullmatch(source) or not ADVISORY_ID.fullmatch(advisory_id):
                stats["skipped_invalid_name_or_id"] += 1
                continue
            status, fixed = info.get("status"), info.get("fixed_version")
            if status == "resolved" and _valid_fixed_version(fixed):
                pass
            elif status in ("open", "undetermined"):
                fixed = None
            else:  # unknown status, or resolved without a usable fixed version
                status, fixed = "undetermined", None
                stats["adjusted_to_undetermined"] += 1
            urgency = info.get("urgency")
            if urgency not in URGENCIES:
                urgency = "not yet assigned"
                stats["urgency_defaulted"] += 1
            advisories.append({"id": advisory_id, "status": status, "fixed_version": fixed, "urgency": urgency})
            stats[status] += 1
            stats["advisories"] += 1
        if advisories:
            packages[source] = advisories
    stats["source_packages"] = len(packages)
    if not packages:
        raise ValueError(f"the tracker data has no advisory for release {release!r}")
    cache = {"schema_version": 1, "fetched_at": fetched_at,
             "source": {"name": TRACKER_NAME, "uri": uri}, "release": release, "packages": packages}
    return cache, stats


def convert_file(path, *, release: str, fetched_at: str | None = None):
    """Read a saved tracker document and return a validated ``(cache, stats)``."""
    path = Path(path)
    if fetched_at is None:
        fetched_at = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    tracker = json.loads(path.read_text(encoding="utf-8"))
    cache, stats = build_cache(tracker, release=release, fetched_at=fetched_at)
    validate_advisory_cache(cache)
    return cache, stats


def write_cache(cache: dict, output) -> None:
    """Write the cache atomically: a failed write never leaves a partial file behind."""
    output = Path(output)
    handle, temporary = tempfile.mkstemp(prefix=output.name + ".", dir=output.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(cache, stream, sort_keys=True, indent=1)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, output)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Convert saved Debian tracker data into an advisory cache.")
    parser.add_argument("--input", required=True, help="saved tracker data/json file")
    parser.add_argument("--release", required=True, help="Debian release, for example bookworm")
    parser.add_argument("--output", required=True, help="advisory cache file to write")
    parser.add_argument("--fetched-at", help="UTC time the data was saved, default: input file mtime")
    args = parser.parse_args(argv)
    try:
        cache, stats = convert_file(args.input, release=args.release, fetched_at=args.fetched_at)
        write_cache(cache, args.output)
    except (OSError, json.JSONDecodeError, *CONTRACT_ERRORS) as exc:
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(f"{args.release}: {stats['source_packages']} source packages, {stats['advisories']} advisories "
          f"(resolved {stats['resolved']}, open {stats['open']}, undetermined {stats['undetermined']})")
    print(f"adjusted to undetermined: {stats['adjusted_to_undetermined']}; urgency defaulted: "
          f"{stats['urgency_defaulted']}; skipped (invalid name or id): {stats['skipped_invalid_name_or_id']}")
    print(f"wrote {args.output} (fetched_at {cache['fetched_at']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
