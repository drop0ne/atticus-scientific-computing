"""Check the numbered reading guide against its reviewed machine inventory."""
import hashlib
import json
import re
import subprocess


HEADER = "| Section | Current canonical sources |\n| --- | --- |\n"
END = "\n\n## Additional technical records\n"
# Review any changes to the inventory even if both documents agree.
REGISTERED = "ad55bc48671bae00f971d62e5ff4357de8acc30b94aeee361de83d73ad948cec"


# Hash the entire reviewed introduction, including its final blank line.
# This closed grammar keeps the table outside any surrounding Markdown
# container, comment or fence without relying on a partial HTML parser.
# Recheck the rendered table before enrolling any new introduction.
INTRODUCTION = "661cc765b8757a0e543fc83b87f2381cc47b97c44815924493969054252295ba"


def check_rows(text, sections):
    if text.count(HEADER) != 1 or text.count(END) != 1:
        raise ValueError("Missing or duplicate source table")
    before, _, rest = text.partition(HEADER)
    if hashlib.sha256(before.encode("utf-8")).hexdigest() != INTRODUCTION:
        raise ValueError("Unreviewed source table context or position")
    table, _, after = rest.partition(END)
    if "|" in before or "|" in after:
        raise ValueError("Source row outside table")
    rows = table.split("\n")
    if len(rows) != len(sections) or len(rows) != 16:
        raise ValueError("Incomplete or duplicate source sections")
    for i, (section, row) in enumerate(zip(sections, rows)):
        paths = section["sources"]
        if section["id"] != f"{i:02d}" or not paths or len(set(paths)) != len(paths):
            raise ValueError("Invalid section or repeated source")
        links = " · ".join(f"[{p}](../{p})" for p in paths)
        if row != f"| {i:02d} — {section['title']} | {links} |":
            raise ValueError(f"Source row {i:02d} differs from registered title, links or order")


def check_paths(root, paths):
    for path in paths:
        if (not re.fullmatch(r"[a-zA-Z0-9_./+-]+", path) or
                any(part in ("", ".", "..") for part in path.split("/"))):
            raise ValueError("Invalid repository path")
        target = root / path
        if not target.is_file() or target.resolve() != target:
            raise ValueError("Missing or redirected source")
    # The lab mounts a verified snapshot without .git. The registered inventory
    # remains pinned there. Verify the index directly in a working checkout.
    if (root / ".git").exists():
        tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
        if not {path.encode("ascii") for path in paths} <= set(tracked.split(b"\0")):
            raise ValueError("Untracked documentation source")


def validate_index(root, doc):
    if (doc.get("current_index") != "docs/DOCUMENTATION_INDEX.md" or
            doc.get("coverage") != {"sections": "EXACT_ORDERED_MARKDOWN",
                                    "additional_sources": "TRACKED_COMPANION_INVENTORY_SELECTIVE_MARKDOWN"}):
        raise ValueError("Unregistered source coverage")
    root = root.resolve()
    sections, extra = doc["sections"], doc["additional_sources"]
    data = json.dumps([sections, extra], sort_keys=True, separators=(",", ":")).encode()
    if hashlib.sha256(data).hexdigest() != REGISTERED:
        raise ValueError("Review changed inventory before enrollment")
    check_paths(root, {p for s in sections for p in s["sources"]} | set(extra) | {doc["current_index"]})
    text = (root / doc["current_index"]).read_text(encoding="utf-8")
    check_rows(text, sections)
    if "[complete inventory](../state/documentation.json)" not in text:
        raise ValueError("Missing inventory route")
