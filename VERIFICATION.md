# Verification — updated 3 December 2026

This report covers the completed source release. The full suite ran against the staged Windows project; the final ZIP was then extracted to a temporary folder and exercised with the desktop smoke checks.

| Check | Result |
| --- | --- |
| `npm run build` | Passed with the Data Lookup worker, progress, and Stop interface; React production bundle generated. |
| `.venv\Scripts\python.exe -m pytest -q` | Passed: 80 tests in 339.62 seconds. |
| `python -m tests.desktop_smoke` (Qt offscreen) | Passed: local React load, Lookup, Merge, Review Board, Location, Matcher, Health, and a guided Training Center exercise. |
| `python -m tests.visual_smoke` (Qt offscreen) | Passed: 1440- and 900-pixel layout, asset references, Settings navigation, and reduced-motion video pause. |
| Edge headless visual check | 500-pixel home layout rendered without visible clipping; the cards, navigation, selector, and background were inspected. |
| Exports | Automated tests opened and checked CSV/XLSX output for Lookup, Merge, Location, Matcher, and Health. |
| Data-source parity | Automated scenario and source tests passed for the local Training API and Training Excel adapters. |
| Offline boundary | Request-interceptor test rejected HTTP, HTTPS, WebSocket, FTP, and mail URLs while allowing local assets. Source scan found no network-client calls; fictional `.invalid` URLs are data values. |
| Release ZIP | 117 project files, hashed in the manifest and verified after extraction. |
| Sample files | Five CSV imports and five actual XLSX exports were generated; each workbook opened and contained its expected result sheet. |
| Post-package targeted check | Offline test passed (1 passed); changed Python files compiled. |
| Post-bridge focused tests | 4 passed in 54.77 seconds, including CSV/XLSX lookup import and offline boundary checks. |
| Visible Windows check | Window, Home, populated Lookup metadata, and native import dialog observed with a managed-session-only Qt sandbox override. |
| Desktop dialog adapters | 4 focused tests passed: Lookup import/export and Merge, Location, Matcher, and Health save routes. Saved CSV/XLSX content, extension choice, event logging, and cancellation were checked. |
| Merge pair import | Focused tests passed for CSV and a selected XLSX sheet, reversed column order, blank row preservation, and rejection of the same column twice. A two-pair fictional CSV was bundled. |
| Merge interface walkthrough | Offscreen desktop smoke passed: selected the bundled CSV through a stubbed file picker, confirmed row pairing and direction, ran both checklists, and continued through the remaining tools. |
| Account enrichment | Focused tests passed for Account and related Opportunity rows, no-related-ID behavior, API/Excel parity, duplicate/unmatched order, and Account fields in XLSX and CSV. The extended export test was rerun after the full suite (1 passed). Offscreen UI walkthrough displayed a populated enriched column. |
| Matcher local verification | Positive and failed fictional NPI/domain checks, missing-registry behavior, non-fictional domain rejection, unchanged confidence, CSV/XLSX columns, and rejected-candidate worksheet passed. Offscreen UI walkthrough ran verification and showed the labeled explanation. |
| Lookup result navigation | Offscreen desktop walkthrough searched an enriched Account field, filtered 26 unmatched inputs across two pages, checked the empty Multiple matches state, and exported all 27 inputs while a filter was active. |
| Lookup worker and Stop | Focused tests passed for progress, active-run rejection, cooperative Stop, ordered completed results, and Not processed placeholders. The offscreen walkthrough passed through the asynchronous bridge. |

The full Python suite reported **80 passed, 0 failed, 0 skipped**. Tests include all five engines, source adapters, generated-data integrity, review and reset persistence, export contents, and the offline boundary. They do not replace native file-dialog or classic Outlook checks.

## Five-tool evidence

| Tool | Workflow and export checked | Source coverage | Guided exercises |
| --- | --- | --- | ---: |
| Account Matcher | Matching, conflicts, reviews, model, optional local verification, CSV/XLSX | 500 scenario outcomes checked in both sources | 500 |
| Location Analyzer | Linked/unlinked analysis, exclusions, merge evidence, CSV/XLSX | 500 scenario outcomes checked in both sources | 500 |
| Account Merge Checklist | 15 checks, batch/Stop, same-row CSV/XLSX import, reviews, CSV/XLSX export | 500 scenario verdicts checked in both sources | 500 |
| Salesforce Data Lookup | Input preservation, exact lookup, import, Account enrichment, search/filter/pagination, batch progress/Stop, CSV/XLSX export | API/Excel parity checked for representative inputs | 500 |
| Health Check | 14 checks, exclusions, reviews, chart export | API/Excel parity checked for representative date range | 500 |

The generated object counts are recorded in `training_data/generated/data_manifest.json` and summarized in `README.md`. The five exports in `samples/exports` are real output from the local engines.

The initial visible Windows launch exited in this managed session while Qt WebEngine's process sandbox was enabled. A launch with a GPU-only override also exited; with a temporary test-only `QTWEBENGINE_DISABLE_SANDBOX=1` override and no GPU override, the window opened. The visible check then exposed a startup race: analysis components requested data before the Qt bridge completed, leaving Lookup's object and field lists empty. The bridge now shares one readiness promise, and the visible Lookup screen showed its Account object, ID lookup field, and output-field choices after the fix. The native import dialog opened. Selecting a file and completing import/export through that dialog, an ordinary launch without the managed-session override, and classic Outlook `.oft` behavior remain unverified manually. The shipped launcher keeps the normal Qt sandbox setting. Lookup analysis now runs in a worker; import previews still run on the UI thread.

The strengthened offscreen walkthrough checks that Lookup metadata is populated and no desktop-bridge error appears before proceeding through every tool. A focused Lookup file-adapter test covers selecting CSV/XLSX files, worksheet headers, duplicate IDs, and blank inputs through the bridge API. Two new save-dialog adapter tests use fictional analysis results and exercise Merge and Health XLSX output, Location and Matcher CSV output, a missing filename extension selected as CSV, event logging, and cancel behavior. The dialogs are stubbed in these tests, so the native Windows picker still needs a manual completion check.

The ambient video and still image are bundled locally. Playback pauses on page visibility changes, window blur, or reduced motion. The Settings preference is persisted by the desktop bridge. Video playback itself can vary with graphics support; the still background remains available.

## Visible Windows checklist

1. Extract the ZIP, run `install_training.bat`, then `launch_training.bat`. Confirm the icon, home cards, source selector, and all five tool pages appear.
2. In Training Center, open one exercise per tool, run its actual analysis, return, submit, and reveal the answer. Repeat with both Training API and Training Excel selected.
3. Import `samples/imports/lookup_ids.csv`, `location_children.csv`, `merge_pairs.csv`, and both Matcher CSVs through the native file dialogs. Confirm Merge pairs retain their row order and direction. Export one result from each tool and open the saved files.
4. Run larger Lookup, Merge, Location, Matcher, and Health batches; confirm progress and Stop preserve completed rows. Save a review note and confirm it survives restart.
5. Create a Review Board item from a Manual Review or Escalate merge pair. Check the unsent owner draft and retry state. If classic Outlook is installed, verify the `.oft` template opens with fictional recipients and is never sent.
6. Toggle Reduce motion in Settings and minimize/restore the app. Confirm video pauses and the still remains. Reset training data and confirm the chosen progress-retention option.
