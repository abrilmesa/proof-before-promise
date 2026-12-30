"""The privacy-safe distribution: a declared, verifiable ZIP-only redaction that never touches the canonical run.

The private project-root path is never written into this file; every test computes it at run time.
"""

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import build_submission as bs  # noqa: E402
import run_record  # noqa: E402

RUN = ROOT / "runs" / "2026-11-13-PBP-2026-001-decision-room"
IN_DISTRIBUTION_COPY = (ROOT / bs.MANIFEST_NAME).is_file()  # an unzipped copy ships the manifest at its root

# Fixtures are assembled at run time so this file itself never contains a literal local path,
# key header, or address (the distribution privacy scan would rightly reject it otherwise).
FAKE_MAC_PATH = "/" + "Users" + "/someone/project"
FAKE_LINUX_PATH = "/" + "home" + "/someone/x"
FAKE_MAC_TEMP = "/private/var/" + "folders" + "/ab/T/x"
FAKE_KEY_HEADER = "-----BEGIN OPENSSH " + "PRIVATE KEY-----"
FAKE_EMAIL = "someone" + "@" + "realcompany.org"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class TempProject(unittest.TestCase):
    """A small throwaway project whose root path is known only at run time."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve() / "project"
        self.root.mkdir()
        self.root_text = str(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def write(self, relative: str, text: str) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


class DeclarationTests(unittest.TestCase):
    def test_exactly_four_declared_files_and_nine_replacements(self):
        self.assertEqual(len(bs.DECLARED_REDACTIONS), 4)
        self.assertEqual(sum(bs.DECLARED_REDACTIONS.values()), 9)
        self.assertEqual(bs.EXPECTED_TOTAL_REPLACEMENTS, 9)
        self.assertEqual(bs.PLACEHOLDER, "<PROJECT_ROOT>")
        for relative in bs.DECLARED_REDACTIONS:
            self.assertTrue(relative.startswith("runs/2026-11-13-PBP-2026-001-decision-room/"), relative)


class RedactionRuleTests(TempProject):
    def test_exact_substitution_succeeds_and_round_trips(self):
        canonical = f"Read {self.root_text}/data and {self.root_text}/ledger.\n".encode()
        redacted = bs.redact(canonical, self.root_text, 2)
        self.assertEqual(redacted, b"Read <PROJECT_ROOT>/data and <PROJECT_ROOT>/ledger.\n")
        bs.check_redaction(canonical, redacted, self.root_text, 2)

    def test_incorrect_counts_fail(self):
        canonical = f"{self.root_text}/a {self.root_text}/b".encode()
        for expected in (1, 3, 0):
            with self.assertRaisesRegex(bs.DistributionError, "expected"):
                bs.redact(canonical, self.root_text, expected)

    def test_altered_non_path_content_fails(self):
        canonical = f"Files: {self.root_text}/data\nVerdict: PASS\n".encode()
        tampered = bs.redact(canonical, self.root_text, 1).replace(b"PASS", b"FAIL")
        with self.assertRaisesRegex(bs.DistributionError, "other than the declared"):
            bs.check_redaction(canonical, tampered, self.root_text, 1)

    def test_placeholder_already_in_canonical_fails(self):
        with self.assertRaisesRegex(bs.DistributionError, "already occurs"):
            bs.redact(f"<PROJECT_ROOT> {self.root_text}".encode(), self.root_text, 1)

    def test_undeclared_substitution_fails(self):
        self.write("README.md", f"see {self.root_text}/notes\n")
        with self.assertRaisesRegex(bs.DistributionError, "not a declared redaction"):
            bs.distribution_files(self.root, declared={})

    def test_declared_file_with_wrong_count_fails_the_build(self):
        self.write("runs/x/report.md", f"{self.root_text}/a\n")
        with self.assertRaisesRegex(bs.DistributionError, "expected 2 occurrences"):
            bs.distribution_files(self.root, declared={"runs/x/report.md": 2})

    def test_declared_build_writes_a_manifest_without_the_private_path(self):
        self.write("runs/x/report.md", f"I read {self.root_text}/data.\n")
        files = bs.distribution_files(self.root, declared={"runs/x/report.md": 1})
        manifest_bytes = files[bs.MANIFEST_NAME]
        manifest = json.loads(manifest_bytes)
        self.assertNotIn(self.root_text.encode(), manifest_bytes)
        entry = manifest["files"][0]
        self.assertEqual(set(entry), {"path", "canonical_sha256", "redacted_sha256", "placeholder", "replacements", "reason"})
        self.assertEqual(entry["canonical_sha256"], sha((self.root / "runs/x/report.md").read_bytes()))
        self.assertEqual(entry["redacted_sha256"], sha(files["runs/x/report.md"]))


class PrivacyScanTests(TempProject):
    def scan(self, data: bytes, name: str = "file.md") -> list[str]:
        return bs.privacy_problems({name: data}, self.root)

    def test_remaining_absolute_paths_fail(self):
        for data in (f"see {FAKE_MAC_PATH}/x".encode(), f"see {FAKE_LINUX_PATH}".encode(), f"cache in {FAKE_MAC_TEMP}".encode(),
                     b"C:\\Users\\someone\\x".replace(b"\\\\", b"\\"), f"{self.root_text}/x".encode()):
            self.assertTrue(self.scan(data), data)

    def test_usernames_secrets_emails_and_junk_fail(self):
        username = sorted(bs.local_usernames(self.root))[0]
        self.assertTrue(self.scan(f"owner {username}".encode()))
        self.assertTrue(self.scan(b"key sk-ant-" + b"a" * 30))
        self.assertTrue(self.scan(FAKE_KEY_HEADER.encode()))
        self.assertTrue(self.scan(f"contact {FAKE_EMAIL}".encode()))
        self.assertTrue(self.scan(b"x", name="web/__pycache__/app.cpython-314.pyc"))
        self.assertTrue(self.scan(b"x", name="data/.DS_Store"))

    def test_reserved_example_addresses_and_patterns_are_allowed(self):
        self.assertEqual(self.scan(b"git -c user.email=t@example.invalid commit"), [])
        self.assertEqual(self.scan(b'pattern r"/Users/[A-Za-z]" in a test'), [])


class ShippedManifestTests(TempProject):
    """In an unzipped copy, already-redacted files are accepted only if they match the shipped manifest exactly."""

    def ship(self, redacted_sha: str, replacements: int = 1) -> None:
        self.write("runs/x/report.md", "I read <PROJECT_ROOT>/data.\n")
        manifest = {"placeholder": bs.PLACEHOLDER, "total_replacements": replacements, "files": [{
            "path": "runs/x/report.md", "canonical_sha256": "c" * 64, "redacted_sha256": redacted_sha,
            "placeholder": bs.PLACEHOLDER, "replacements": replacements, "reason": "test"}]}
        (self.root / bs.MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")

    def test_matching_manifest_is_accepted(self):
        self.ship(sha(b"I read <PROJECT_ROOT>/data.\n"))
        files = bs.distribution_files(self.root, declared={"runs/x/report.md": 1})
        self.assertEqual(json.loads(files[bs.MANIFEST_NAME])["files"][0]["canonical_sha256"], "c" * 64)

    def test_stale_hashes_fail(self):
        self.ship("0" * 64)
        with self.assertRaisesRegex(bs.DistributionError, "does not match the shipped redaction manifest"):
            bs.distribution_files(self.root, declared={"runs/x/report.md": 1})

    def test_wrong_declared_count_in_manifest_fails(self):
        self.ship(sha(b"I read <PROJECT_ROOT>/data.\n"), replacements=2)
        with self.assertRaises(bs.DistributionError):
            bs.distribution_files(self.root, declared={"runs/x/report.md": 1})


class CanonicalRunTests(unittest.TestCase):
    def test_canonical_run_still_verifies_unchanged(self):
        result = run_record.verify_run(RUN)
        self.assertEqual(result["result"], "PASS", result["failures"])
        record = json.loads((RUN / "record.json").read_text(encoding="utf-8"))
        recorded = {s["report"]: s["report_sha256"] for s in record["steps"] if "report" in s}
        recorded.update({s["file"]: s["sha256"] for s in record["superseded_reports"]})
        root = str(ROOT.resolve())
        occurrences = 0
        for relative, count in bs.DECLARED_REDACTIONS.items():
            text = (ROOT / relative).read_text(encoding="utf-8")
            key = relative.split("decision-room/", 1)[1]
            if IN_DISTRIBUTION_COPY:
                self.assertEqual(text.count(bs.PLACEHOLDER), count, relative)
            else:  # source repository: the canonical report is untouched and still matches record.json
                self.assertEqual(text.count(root), count, relative)
                self.assertNotIn(bs.PLACEHOLDER, text, relative)
                self.assertEqual(hashlib.sha256(text.encode("utf-8")).hexdigest(), recorded[key], relative)
                occurrences += text.count(root)
        if not IN_DISTRIBUTION_COPY:
            self.assertEqual(occurrences, 9)

    def test_redacted_hash_counts_as_canonical_only_through_the_manifest(self):
        if not IN_DISTRIBUTION_COPY:  # source repository: hashes are plain SHA-256
            path = ROOT / next(iter(bs.DECLARED_REDACTIONS))
            text = path.read_text(encoding="utf-8")
            self.assertEqual(run_record.report_sha256(path, text), hashlib.sha256(text.encode()).hexdigest())
            self.assertEqual(run_record.report_sha256(path, text + "tampered"), hashlib.sha256((text + "tampered").encode()).hexdigest())


class ArchiveAgreementTests(unittest.TestCase):
    def build_temp(self, folder: Path) -> Path:
        archive = folder / "bundle.zip"
        bs.build(archive)
        return archive

    def rewrite(self, source: Path, target: Path, change) -> Path:
        with zipfile.ZipFile(source) as original, zipfile.ZipFile(target, "w") as copy:
            for info in original.infolist():
                copy.writestr(info, change(info.filename, original.read(info.filename)))
        return target

    def test_redacted_zip_passes_only_when_manifest_and_bytes_agree(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            archive = self.build_temp(folder)
            self.assertEqual(bs.verify_distribution(archive), [])
            manifest_name = bs.ROOT_FOLDER + bs.MANIFEST_NAME
            report_name = bs.ROOT_FOLDER + next(iter(bs.DECLARED_REDACTIONS))

            def stale_manifest(name, data):
                if name != manifest_name:
                    return data
                manifest = json.loads(data)
                manifest["files"][0]["redacted_sha256"] = "0" * 64
                return json.dumps(manifest, indent=2).encode()

            def altered_report(name, data):
                return data.replace(b"Obstacles", b"Obstacle") if name == report_name else data

            def restored_path(name, data):
                return data.replace(bs.PLACEHOLDER.encode(), FAKE_MAC_PATH.encode()) if name == report_name else data

            for label, change in (("stale manifest", stale_manifest), ("altered report", altered_report),
                                  ("restored path", restored_path)):
                tampered = self.rewrite(archive, folder / f"{label}.zip", change)
                self.assertTrue(bs.verify_distribution(tampered), label)

    def test_committed_archive_is_the_verified_redacted_distribution(self):
        archive = bs.ARCHIVE
        if archive.is_file():  # an unzipped copy cannot contain itself; the repository must (see test_submission_package)
            self.assertEqual(bs.verify_distribution(archive), [])
            with zipfile.ZipFile(archive) as bundle:
                manifest = json.loads(bundle.read(bs.ROOT_FOLDER + bs.MANIFEST_NAME))
                everything = b"".join(bundle.read(n) for n in bundle.namelist())
            self.assertEqual(manifest["total_replacements"], 9)
            self.assertEqual(sorted(e["path"] for e in manifest["files"]), sorted(bs.DECLARED_REDACTIONS))
            self.assertNotIn(str(ROOT.resolve()).encode(), everything)


if __name__ == "__main__":
    unittest.main()
