"""Black Box: a tamper check for the Approval Desk history.

Every history entry carries a fingerprint (a SHA-256 hash) that covers the
entry's own contents and the previous entry's fingerprint. Change, remove or
reorder one entry and every fingerprint after it stops matching.

This shows that a log was changed. It cannot stop someone who rewrites the
whole file and recomputes every fingerprint. To close that gap, keep a copy of
the latest fingerprint somewhere else and check against it with --head.

Use it from the terminal:
  python -m desk.blackbox export desk_history.jsonl report.json
  python -m desk.blackbox verify report.json
  python -m desk.blackbox verify desk_history.jsonl --head <fingerprint you kept>
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime

GENESIS = "0" * 64  # the "previous fingerprint" of the very first entry


def fingerprint_of(entry, previous):
    """The fingerprint of an entry, given the one before it."""
    body = {key: value for key, value in entry.items() if key not in ("prev", "hash")}
    text = previous + "|" + json.dumps(body, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def seal(entry, previous):
    """The entry with its link to the previous entry and its own fingerprint added."""
    return {**entry, "prev": previous, "hash": fingerprint_of(entry, previous)}


def verify(entries, head=None):
    """Check a list of entries, oldest first. Returns (intact, message)."""
    previous = GENESIS
    for number, entry in enumerate(entries, 1):
        if "hash" not in entry or "prev" not in entry:
            return False, f"Entry {number} has no fingerprint."
        if entry["prev"] != previous:
            return False, f"Entry {number} does not follow entry {number - 1}: an entry was removed or reordered."
        if entry["hash"] != fingerprint_of(entry, previous):
            return False, f"Entry {number} was changed after it was recorded."
        previous = entry["hash"]
    if head is not None and previous != head:
        return False, "The latest fingerprint does not match the one you kept: entries were removed or replaced."
    return True, f"Intact: {len(entries)} entries, latest fingerprint {previous[:16]}."


def load_entries(path):
    """Entries from a history file (one JSON entry per line) or an exported report."""
    with open(path, encoding="utf-8") as source:
        text = source.read()
    try:
        whole = json.loads(text)
        if isinstance(whole, dict) and "entries" in whole:
            return whole["entries"]
    except json.JSONDecodeError:
        pass
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def build_report(entries):
    """The report an auditor keeps: the entries and the latest fingerprint."""
    return {
        "exported": datetime.now().isoformat(timespec="seconds"),
        "head": entries[-1]["hash"] if entries else GENESIS,
        "entries": entries,
    }


def main():
    parser = argparse.ArgumentParser(description="Black Box for the Approval Desk history")
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export", help="write a report from the saved history")
    export.add_argument("history")
    export.add_argument("report")
    check = commands.add_parser("verify", help="check that a history or report has not been altered")
    check.add_argument("file")
    check.add_argument("--head", help="the latest fingerprint you kept, to catch removed entries")
    args = parser.parse_args()

    if args.command == "export":
        report = build_report(load_entries(args.history))
        with open(args.report, "w", encoding="utf-8") as out:
            json.dump(report, out, indent=2)
        print(f"Wrote {args.report}: {len(report['entries'])} entries. Keep this fingerprint safe: {report['head']}")
        return 0

    intact, message = verify(load_entries(args.file), args.head)
    print(("OK. " if intact else "TAMPERED. ") + message)
    return 0 if intact else 1


if __name__ == "__main__":
    sys.exit(main())
