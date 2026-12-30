#!/usr/bin/env python3
"""Build the clean, deterministic submission ZIP from the verified project tree.

    python3 scripts/build_submission.py            # write submission/ProofBeforePromise_AbrilMesa_Submission.zip
    python3 scripts/build_submission.py --list     # print what would be archived

Contents: every file git tracks or would track (tracked plus untracked, minus
.gitignore), excluding VCS data, OS files, caches, local Claude settings,
temporary files, and any ZIP archives. Entries are sorted, timestamps fixed, and
permissions normalized, so the same tree always produces byte-identical bytes.
`verify_submission.py --release` then checks every archived file against the tree.

Privacy-safe distribution (Phase 5B). Four recorded agent reports list the files
they read by absolute path, which exposes the author's local username and
folders. The canonical reports under runs/ are never changed. Only inside the
ZIP, the complete absolute project-root path is replaced with the literal
<PROJECT_ROOT> in exactly those four declared files, exactly nine times. The
build fails closed if a count differs, an undeclared file contains the path, any
other byte changes, or any absolute local path, username, secret, cache, or
personal identifier remains. DISTRIBUTION_REDACTIONS.json, at the root of the
distributed project, declares every substitution with canonical and redacted
SHA-256 hashes and never records the private path itself.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = PROJECT_ROOT / "submission" / "ProofBeforePromise_AbrilMesa_Submission.zip"
ROOT_FOLDER = "ProofBeforePromise/"
FIXED_TIME = (2026, 11, 14, 0, 0, 0)
EXCLUDED_PARTS = {".git", "__pycache__", ".DS_Store"}
EXCLUDED_SUFFIXES = (".pyc", ".zip", ".tmp", ".swp", "~")
EXCLUDED_FILES = {".claude/settings.local.json"}

PLACEHOLDER = "<PROJECT_ROOT>"
MANIFEST_NAME = "DISTRIBUTION_REDACTIONS.json"
_RUN = "runs/2026-11-13-PBP-2026-001-decision-room/"
# The only files allowed to change in the distribution, and exactly how many substitutions each needs.
DECLARED_REDACTIONS = {
    _RUN + "reports/2-skeptic.md": 1,
    _RUN + "reports/3-decision-officer.md": 2,
    _RUN + "reports/4-claim-auditor.md": 3,
    _RUN + "superseded/4-claim-auditor.initial.md": 3,
}
EXPECTED_TOTAL_REPLACEMENTS = 9
REDACTION_REASON = ("The agent listed the files it read by absolute path, which exposes the author's local "
                    "username and folders. Only that path is replaced; the report is otherwise verbatim.")
# Absolute local paths and secrets that must never ship. Searched in every member's bytes (paths) or text (secrets, emails).
# ("fold[e]rs" so that this source line does not match itself.)
PATH_PATTERNS = (rb"/Users/[A-Za-z0-9._-]+/", rb"/home/[A-Za-z0-9._-]+/", rb"/private/var/fold[e]rs/", rb"[A-Za-z]:\\Users\\")
SECRET_PATTERNS = (r"sk-ant-[A-Za-z0-9_-]{10,}", r"\bsk-[A-Za-z0-9]{32,}", r"\bghp_[A-Za-z0-9]{30,}", r"\bxox[abpr]-[A-Za-z0-9-]{10,}",
                   r"-----BEGIN [A-Z ]*PRIVATE KEY-----", r"\bAKIA[0-9A-Z]{16}\b")
EMAIL_PATTERN = r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})"
# RFC 2606 / RFC 6761 reserved names can never identify a person (e.g. the test fixture t@example.invalid).
RESERVED_EMAIL_DOMAIN = r"(^|\.)(example\.(com|net|org)|example|invalid|test|localhost)$"


class DistributionError(Exception):
    """The distribution would not be exactly the declared, privacy-safe transformation of the tree."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_redaction(canonical: bytes, redacted: bytes, root: str, expected: int, placeholder: str = PLACEHOLDER) -> None:
    """Fail unless `redacted` is `canonical` with exactly `expected` root paths replaced and nothing else changed."""
    token, mark = root.encode("utf-8"), placeholder.encode("utf-8")
    if redacted.count(mark) != expected:
        raise DistributionError(f"expected {expected} placeholders, found {redacted.count(mark)}")
    if token in redacted:
        raise DistributionError("the project-root path is still present after redaction")
    if redacted.replace(mark, token) != canonical:
        raise DistributionError("bytes other than the declared project-root path were changed")


def redact(canonical: bytes, root: str, expected: int, placeholder: str = PLACEHOLDER) -> bytes:
    """Replace the absolute project-root path with the placeholder, exactly `expected` times, or fail."""
    token, mark = root.encode("utf-8"), placeholder.encode("utf-8")
    if mark in canonical:
        raise DistributionError("the placeholder already occurs in the canonical file")
    found = canonical.count(token)
    if found != expected:
        raise DistributionError(f"expected {expected} occurrences of the project-root path, found {found}")
    redacted = canonical.replace(token, mark)
    check_redaction(canonical, redacted, root, expected, placeholder)
    return redacted


def local_usernames(root: Path) -> set[str]:
    """Usernames that must not appear in the distribution: the account running the build and the path owner."""
    names = {Path.home().name}
    parts = root.resolve().parts
    for marker in ("Users", "home"):
        if marker in parts and parts.index(marker) + 1 < len(parts):
            names.add(parts[parts.index(marker) + 1])
    return {name for name in names if len(name) >= 3}


def privacy_problems(files: dict[str, bytes], root: Path) -> list[str]:
    """Absolute local paths, usernames, secrets, emails, caches and junk left in the distribution."""
    problems, usernames = [], local_usernames(root)
    for name, data in sorted(files.items()):
        if is_excluded(name):
            problems.append(f"{name}: excluded file type (cache, OS, VCS, temporary or archive)")
        for pattern in PATH_PATTERNS:
            if re.search(pattern, data):
                problems.append(f"{name}: contains an absolute local path matching {pattern.decode()}")
        for username in usernames:
            if username.encode("utf-8") in data:
                problems.append(f"{name}: contains a local username")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue  # binary (PDF, PNG): path and username checks above still apply
        problems += [f"{name}: contains a secret-like token ({pattern})" for pattern in SECRET_PATTERNS if re.search(pattern, text)]
        problems += [f"{name}: contains an email address" for domain in re.findall(EMAIL_PATTERN, text)
                     if not re.search(RESERVED_EMAIL_DOMAIN, domain.lower())][:1]
    return problems


def load_manifest(root: Path) -> dict | None:
    path = root / MANIFEST_NAME
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def distribution_files(root: Path = PROJECT_ROOT, declared: dict[str, int] | None = None) -> dict[str, bytes]:
    """Every archived path and the exact bytes it must have, including the redaction manifest.

    In the source repository the canonical reports contain the project-root path and are redacted here.
    In an unzipped distribution they are already redacted; their bytes must then match the shipped manifest.
    """
    root = root.resolve()
    declared = DECLARED_REDACTIONS if declared is None else declared
    root_text = str(root)
    shipped = load_manifest(root)
    shipped_entries = {entry["path"]: entry for entry in (shipped or {}).get("files", [])}
    files, entries = {}, []
    for relative in archive_members(root):
        if relative == MANIFEST_NAME:
            continue  # regenerated below, never copied
        data = (root / relative).read_bytes()
        if relative in declared:
            if root_text.encode("utf-8") in data or shipped is None:
                redacted = redact(data, root_text, declared[relative])
                entries.append({"path": relative, "canonical_sha256": sha256(data), "redacted_sha256": sha256(redacted),
                                "placeholder": PLACEHOLDER, "replacements": declared[relative], "reason": REDACTION_REASON})
            else:
                entry = shipped_entries.get(relative)
                if (entry is None or entry.get("redacted_sha256") != sha256(data) or entry.get("replacements") != declared[relative]
                        or data.count(PLACEHOLDER.encode("utf-8")) != declared[relative]):
                    raise DistributionError(f"{relative}: does not match the shipped redaction manifest")
                redacted = data
                entries.append(entry)
            files[relative] = redacted
        elif root_text.encode("utf-8") in data:
            raise DistributionError(f"{relative}: contains the project-root path but is not a declared redaction")
        else:
            files[relative] = data
    missing = sorted(set(declared) - set(files))
    if missing:
        raise DistributionError(f"declared redaction files are missing: {missing}")
    if declared:
        total = sum(entry["replacements"] for entry in entries)
        if declared is DECLARED_REDACTIONS and total != EXPECTED_TOTAL_REPLACEMENTS:
            raise DistributionError(f"expected {EXPECTED_TOTAL_REPLACEMENTS} replacements in total, found {total}")
        manifest = {
            "about": ("Privacy-safe distribution copy. In each listed file, every occurrence of the absolute project-root "
                      f"path was replaced with the literal {PLACEHOLDER}; no other byte changed. The canonical, unredacted "
                      "reports remain in the source repository, and canonical_sha256 matches the hashes recorded in the "
                      "run's record.json."),
            "placeholder": PLACEHOLDER,
            "total_replacements": total,
            "files": sorted(entries, key=lambda entry: entry["path"]),
        }
        files[MANIFEST_NAME] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    problems = privacy_problems(files, root)
    if problems:
        raise DistributionError("privacy check failed: " + "; ".join(problems[:8]))
    return dict(sorted(files.items()))


def verify_distribution(archive: Path = ARCHIVE, root: Path = PROJECT_ROOT, declared: dict[str, int] | None = None) -> list[str]:
    """Problems with an archive: it must equal the declared transformation of the tree, byte for byte."""
    try:
        expected = distribution_files(root, declared)
    except DistributionError as error:
        return [f"cannot build the expected distribution: {error}"]
    with zipfile.ZipFile(archive) as bundle:
        actual = {name[len(ROOT_FOLDER):]: bundle.read(name) for name in bundle.namelist()
                  if name.startswith(ROOT_FOLDER) and not name.endswith("/")}
    problems = [f"{name}: missing from the archive" for name in sorted(set(expected) - set(actual))]
    problems += [f"{name}: not part of the distribution" for name in sorted(set(actual) - set(expected))]
    problems += [f"{name}: archived bytes differ from the declared distribution" for name in sorted(set(expected) & set(actual))
                 if expected[name] != actual[name]]
    if MANIFEST_NAME in actual:
        manifest = json.loads(actual[MANIFEST_NAME])
        for entry in manifest["files"]:
            if sha256(actual.get(entry["path"], b"")) != entry["redacted_sha256"]:
                problems.append(f"{entry['path']}: redacted_sha256 in the manifest does not match the archived bytes")
    problems += privacy_problems(actual, root)
    return problems


def candidate_files(root: Path = PROJECT_ROOT) -> list[str]:
    """Tracked files plus untracked files that .gitignore does not exclude.

    Outside a git checkout (for example, an unzipped copy of the submission), every file
    under the root is a candidate; is_excluded() then removes the same junk .gitignore would.
    """
    if (root / ".git").exists():
        result = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=root,
                                capture_output=True, check=True)
        return sorted({name for name in result.stdout.decode("utf-8").split("\0") if name})
    return sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file())


def is_excluded(relative: str) -> bool:
    parts = set(Path(relative).parts)
    return (bool(parts & EXCLUDED_PARTS) or relative.endswith(EXCLUDED_SUFFIXES)
            or relative in EXCLUDED_FILES or Path(relative).name.startswith(".#"))


def archive_members(root: Path = PROJECT_ROOT) -> list[str]:
    return [rel for rel in candidate_files(root) if (root / rel).is_file() and not is_excluded(rel)]


def build(destination: Path = ARCHIVE, root: Path = PROJECT_ROOT, declared: dict[str, int] | None = None) -> list[str]:
    files = distribution_files(root, declared)  # raises DistributionError before anything is written
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for relative, data in files.items():
            info = zipfile.ZipInfo(ROOT_FOLDER + relative, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            source = root / relative
            executable = source.is_file() and source.stat().st_mode & 0o111
            info.external_attr = (0o100755 if executable else 0o100644) << 16
            bundle.writestr(info, data, compresslevel=9)
    return list(files)


def main(argv: list[str]) -> int:
    if "--list" in argv:
        print("\n".join(archive_members()))
        return 0
    members = build()
    print(f"wrote {ARCHIVE.relative_to(PROJECT_ROOT)}: {len(members)} files, {ARCHIVE.stat().st_size:,} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
