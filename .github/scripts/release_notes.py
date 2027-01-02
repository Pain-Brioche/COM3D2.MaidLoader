#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Function: Render the release body
"""Render the release body.

Rules:
1. If `.github/release-notes/<tag>.md` exists, use it as the body as-is
   (hand-written notes take precedence, e.g. for breaking changes that need wording).
2. Otherwise render `template.md` with:
   - {{CHANGELOG}}             changelog list built from commit subjects;
   - {{REPO}} {{TAG}} {{VERSION}} {{FULL_CHANGELOG_URL}}.

Version bump commits (`Bump version to ...`) are filtered out of the changelog because
their subject carries no useful change information.
"""

import argparse
import os
import re
import subprocess
import sys

# Commit subjects skipped when building the changelog
SKIP_SUBJECT_PATTERNS = [
    re.compile(r"^bump version", re.IGNORECASE),
    re.compile(r"^reformat", re.IGNORECASE),
]


def git(*args):
    result = subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        sys.exit(f"::error::git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def previous_tag(tag):
    """The previous tag along the history (not sorted by version number)."""
    result = subprocess.run(
        ["git", "describe", "--tags", "--abbrev=0", f"{tag}^"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def changelog(tag, repo, prev):
    """Return the changelog list."""
    rev_range = f"{prev}..{tag}" if prev else tag
    raw = git("log", "--no-merges", "--reverse", "--pretty=format:%H%x1f%s%x1f%b%x1e", rev_range)
    lines = []
    for record in raw.split("\x1e"):
        record = record.strip("\n")
        if not record.strip():
            continue
        sha, _, rest = record.partition("\x1f")
        subject, _, _body = rest.partition("\x1f")
        subject = subject.strip()
        if any(p.search(subject) for p in SKIP_SUBJECT_PATTERNS):
            continue
        url = f"https://github.com/{repo}/commit/{sha.strip()}"
        lines.append(f"- [{subject}]({url})")

    if not lines:
        lines.append("- No user-visible changes in this release.")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Render the release body")
    parser.add_argument("--tag", required=True)
    parser.add_argument("--repo", required=True, help="owner/name")
    parser.add_argument("--template", default=os.path.join(".github", "release-notes", "template.md"))
    parser.add_argument("--override-dir", default=os.path.join(".github", "release-notes"))
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    override = os.path.join(args.override_dir, f"{args.tag}.md")
    if os.path.isfile(override):
        with open(override, encoding="utf-8") as f:
            body = f.read()
        print(f"using hand-written notes: {override}")
    else:
        with open(args.template, encoding="utf-8") as f:
            body = f.read()

        prev = previous_tag(args.tag)
        version = args.tag[1:] if args.tag.lower().startswith("v") else args.tag
        full_changelog = (
            f"https://github.com/{args.repo}/compare/{prev}...{args.tag}"
            if prev else f"https://github.com/{args.repo}/commits/{args.tag}"
        )
        replacements = {
            "{{REPO}}": args.repo,
            "{{TAG}}": args.tag,
            "{{VERSION}}": version,
            "{{CHANGELOG}}": changelog(args.tag, args.repo, prev),
            "{{FULL_CHANGELOG_URL}}": full_changelog,
        }
        for key, value in replacements.items():
            body = body.replace(key, value)

        leftover = re.findall(r"\{\{[A-Z_]+\}\}", body)
        if leftover:
            sys.exit(f"::error::unresolved placeholders: {sorted(set(leftover))}")
        print(f"rendered from template, previous tag: {prev or '(none)'}")

    with open(args.output, "w", encoding="utf-8", newline="\n") as f:
        f.write(body.rstrip() + "\n")
    print(f"wrote {args.output} ({len(body)} chars)")


if __name__ == "__main__":
    main()
