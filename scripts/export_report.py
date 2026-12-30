#!/usr/bin/env python3
"""Export the deterministic ProofBeforePromise assessment as formatted JSON."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine import build_report  # noqa: E402


def main() -> None:
    output = ROOT / "artifacts" / "sample_report.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(build_report(), indent=2) + "\n", encoding="utf-8")
    print(f"Exported {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
