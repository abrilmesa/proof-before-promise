# ProofBeforePromise — submission checklist

## What to upload

Check each item against the competition's own submission form. This list reflects the materials prepared in this repository. It is not the official rules.

| # | Item | File | Status |
|---|---|---|---|
| 1 | Project write-up (2–3 pages, PDF) | `submission/ProofBeforePromise_Writeup.pdf` | Built; 3 pages |
| 2 | Project archive (source, plugin, ledger, tests, run record, dashboard, docs) | `submission/ProofBeforePromise_AbrilMesa_Submission.zip` | Built |
| 3 | Demo video (3–5 minutes) | — | **Still to record**, from `demo_script.md` and `demo_shot_list.md` |
| 4 | MyGrowthPlan project description | `submission/mygrowthplan_description.md` | Ready to paste |
| 5 | Screenshots, if the form asks for images | `submission/screenshots/` (7 PNGs, captured from the running app) | Built |
| 6 | Judge guide | `submission/START_HERE.md` (also inside the ZIP) | Built |

Editable source of the write-up: `submission/writeup/ProofBeforePromise_Writeup.html`. Rebuild the PDF with `python3 scripts/build_writeup.py`.

## Final manual review (before uploading)

### Content
- [ ] Read the PDF end to end. All 3 pages, nothing clipped, and the numbers match what you see when you run the project.
- [ ] Check the external source [1] still opens: https://ai-act-service-desk.ec.europa.eu/en/employment-0
- [ ] Confirm the author name and byline are how you want to be credited.
- [x] Local folder path: decided. The ZIP carries a declared, verified redaction (`<PROJECT_ROOT>`, 9 replacements in 4 agent reports; see `DISTRIBUTION_REDACTIONS.json` in the ZIP). The canonical run in the repository is unchanged.
- [ ] Re-read the MyGrowthPlan text against the form's word or character limit, and shorten it if needed.
- [ ] If any of this will also be published outside the competition (for example on LinkedIn or a website), have it reviewed by your institution's Communications team first.

### Reproducibility (in a fresh terminal)
- [ ] Unzip the archive into an empty folder and follow `START_HERE.md` steps 2–5 exactly.
- [ ] `python3 -m unittest discover -s tests` ends with `OK`.
- [ ] `python3 scripts/verify_citations.py` prints `PASS`.
- [ ] `python3 scripts/verify_submission.py --release` prints `PASS`. Run this in the repository after any change: it fails if the ZIP, sample report or live plugin evidence is out of date.

### Demo video
- [ ] Immediately before recording, run `python3 scripts/verify_submission.py --release` in the repository and confirm it prints `PASS`.
- [ ] Record from `demo_script.md` and `demo_shot_list.md`, aiming for about 4:20 and no more than 5 minutes. Pre-type the Claude Code prompts.
- [ ] Use the recorded agent run rather than live agent calls (see the fallback plan).
- [ ] Make sure no personal details appear on screen: email, home-folder paths, other browser tabs, notifications.
- [ ] Watch the recording once before uploading. Every number spoken must be visible on screen.

### Repository hygiene
- [ ] Nothing has been pushed or merged to `main`. Do that only if and when you choose to.
- [ ] If you change any file after this point, rebuild the affected outputs and re-run `verify_submission.py --release` before uploading:
  - `scripts/build_writeup.py`
  - `scripts/capture_screenshots.py`
  - `scripts/export_report.py`
  - `scripts/build_submission.py`
