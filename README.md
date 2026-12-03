# Account Atlas Training

An offline Windows training simulator for fictional Salesforce-style account analysis.

## Overview

The project contains all five analysis tools, the local Training Review Board, and the Training Center. A React interface runs inside a PySide6 WebEngine window. Python analysis engines use either a local SQLite Training API or an indexed Excel workbook. Local SQLite stores preferences, reviews, board items, attempts, and history. The generated universe contains fictional records for 14 objects, 2,500 guided scenarios, separate answer keys, and a fictional NPI registry. The WebEngine request guard blocks nonlocal URLs.

## Requirements and installation

- Windows 10 or 11, 64-bit, with Python 3.11 and the Windows `py` launcher.
- Internet access is needed once to install Python packages. Running the app afterward is offline.
- Node.js is needed only to rebuild the React interface. The release ZIP includes the production build.
- Classic Outlook is optional. Without it, owner drafts remain local and the review item shows **Needs attention**.

Extract `Account_Atlas_Training.zip`, open the `Account_Atlas_Training` folder, and run `install_training.bat`. It creates `.venv` and installs the pinned-range Python requirements. Then run `launch_training.bat`. Keep `training_data/generated`, `frontend/dist`, and `assets` beside the launcher. The app stores personal progress and preferences under `%LOCALAPPDATA%\AccountAtlasTraining`.

## Build and launch

Run `launch_training.bat` after installation. To rebuild React from source, install Node.js and run `build_training.bat`; it installs Python packages, runs `npm ci`, and writes `frontend/dist`. To regenerate the fictional dataset, run `.venv\Scripts\python.exe -m training_data.generate` from the project root. Reset from Training Center is the recommended way to restore the full starting environment while using the app.

## Offline boundary

The desktop view accepts local file, Qt resource, data, and blob URLs only. The request interceptor blocks all other schemes. The bridge exposes a small set of local preference and history operations. No production integrations or credentials are used.

## Data

All records are synthetic. Training API reads the local SQLite database, and Training Excel reads the generated workbook through a local index. The Health Check NPI registry is a separate fictional JSON file.

| Object | Rows | Object | Rows |
| --- | ---: | --- | ---: |
| User | 30 | RecordType | 5 |
| Account | 3,500 | Opportunity | 403 |
| Contact | 3,500 | Case | 340 |
| Location | 3,500 | Quote | 240 |
| Contract | 216 | Archive | 192 |
| KeyFeature | 125 | AccountProduct | 250 |
| ProductUsage | 1,000 | License | 161 |

There are 500 scenarios for each of Account Matcher, Data Lookup, Location Analyzer, Account Merge Checklist, and Health Check. The scenario and answer-key files are separate.

## Testing

Run `python -m unittest discover -s tests` for the standard-library persistence test, and `python -m pytest -q` for all tests. Run `python -m training_data.generate` to regenerate the same logical records and workbook. An offscreen desktop smoke check is available with `python -m tests.desktop_smoke`; use `QT_QPA_PLATFORM=offscreen` and `QTWEBENGINE_DISABLE_SANDBOX=1` when no display is available. The sandbox override is for the automated offscreen check only.

On Windows, `verify_training.bat` runs the Python suite and both offscreen desktop checks. `VERIFICATION.md` records the completed checks and the visible-session checklist. The release ZIP can be built with `.venv\Scripts\python.exe scripts\package_release.py` and checked after extraction with `.venv\Scripts\python.exe scripts\verify_release.py` from the source project. The ZIP deliberately excludes `.venv` and `node_modules`; installation creates the Python environment on the target PC.

The visual smoke check is `python -m tests.visual_smoke` with the same offscreen environment variables. It checks the bundled ambient assets, desktop and compact layouts, Settings navigation, and reduced motion. The ambient WebM and SVG still are bundled in the React build. Playback pauses when the page becomes hidden, the window loses focus, or reduced motion is enabled; the still remains available when video does not play. A visible Windows session was inspected with a temporary Qt sandbox override required by this managed test environment; the app's normal launcher does not set that override. A native import dialog opened, but completing import/export through the dialog still needs a manual pass on the target desktop.

## Synthetic dataset

Generated files live in `training_data/generated`. `training.db` is the canonical local source. `Salesforce_Objects_Training.xlsx` has the same records. `scenario_manifest.json` describes 500 cases for each of the five tools. `answer_keys.json` is kept separate from normal records. `data_manifest.json` documents counts and identifier namespaces. The fixed seed is 271828 and the fixed scenario anchor date is 2026-11-25. Domains end in the reserved `.invalid` suffix, NPI labels start with `SIM-NPI-`, and all object IDs are synthetic.

## Shared data sources

The Training API reads local SQLite and provides object descriptions, exact field lookup, filtering, pagination, relationship queries, and controlled permission or query failures. It makes no HTTP calls. The Training Excel adapter reads the workbook and saves a JSON index under the app's local data directory. The index is valid only when the workbook path, size, modification time, and schema version agree. The desktop source selector applies to all five analysis tools. Workbook refresh reads the synthetic SQLite database in a background Qt thread, rebuilds the workbook, and invalidates the saved index.

## Data Lookup

Open the desktop app, select **Salesforce Data Lookup**, choose an object and exact lookup field, select output fields, then paste values or import a CSV/XLSX file. Choose the worksheet and input column for a file. For Account results or objects with an Account ID, select optional **Additional Account fields**; these appear as `Account.*` columns beside the chosen object fields. Rows without an Account ID stay blank in those columns. Run lookup to view counts and paged input results. Search input values, returned object fields, and enriched Account fields; filter to Matched, Unmatched, or Multiple matches. The page count reflects the filtered view. **Export all results** still includes every input. The app preserves duplicate, blank, and unmatched inputs, accepts synthetic 15- and 18-character ID forms, and exports to CSV or XLSX. Excel exports include `Input results`, `Matched records`, and `Run details`. The app asks whether to open a saved export.

Lookup batches run in a Qt worker with progress and cooperative Stop. Stopping preserves completed inputs in order and marks the rest **Not processed**; exports include those rows. Native file-dialog completion still needs a manual desktop pass.

## Account Merge Checklist

Select **Account Merge Checklist**, then choose one-to-one, one-to-many, or same-row pairing. Paste synthetic Account IDs in Retained and Dissolving columns, or import a CSV/XLSX file with separate retained and dissolving columns. For Excel, select the worksheet and both ID columns. Import fills the same-row form so the direction can be reviewed before running. Same-row mode pairs line 1 with line 1, not every ID with every other ID. The 15 checks show their status, reason, and underlying records. Verdict precedence is Escalate, then Manual Review, then Ready to Merge. Invalid IDs, self-merges, duplicates, missing Accounts, and unequal row counts are reported. Long batches run in a Qt worker; Stop preserves completed pairs and marks unfinished pairs Not processed. Review notes and Reviewed state are saved in local SQLite. Excel and CSV exports contain every pair; XLSX also includes all findings, supporting records, product usage, and failed or unprocessed pairs. The app asks whether to open the saved file. No Account merge is ever executed.

The generator includes 500 merge scenarios. The engine's verdicts match all 500 in both Training API and Training Excel modes. Additional Account fields in merge exports are planned for a later stage. A visible Windows desktop session was inspected with a temporary managed-session Qt override; native file-picker completion still needs a manual check.

## Location Analyzer

Select **Location Analyzer**, enter a synthetic parent Account ID, then choose **Use Salesforce hierarchy** to inspect linked children or **Choose parent & children** to paste or import child IDs. Manual mode accepts unlinked children and reports the relationship type. The engine applies all 14 hard exclusions before hold conditions and shows every relevant reason, evidence record, completeness issue, and Opportunity/Case/Quote count. For eligible children, it runs the same 15-check merge engine and displays merge readiness separately from location eligibility. Long batches run in a Qt worker with progress and Stop; unfinished children are marked Not processed. CSV exports contain every child. XLSX exports also include action data, Opportunity mapping, Case and Quote evidence, merge checklists, and chosen additional Account fields.

The 500 location scenarios cover 25 families, including every exclusion, each hold, linked and unlinked relationships, Not Qualified Opportunities, and exclusion-over-hold precedence. Both sources return the same outcomes for all 500. Current limitations: a visible Windows desktop session and native file-dialog import/export interaction have not yet been manually verified.

## Account Matcher

Open **Account Matcher** and choose Compare incoming with reference or Match within same file. Incoming records can be selected by synthetic training Account IDs or imported from CSV/XLSX. A comparison run can use the current Training API/Excel universe or a separate CSV/XLSX reference file. Imported files require explicit column mapping; the screen suggests mappings and can preview original and normalized values. Choose Basic exact-key or Detailed evidence matching, select scoring fields, and press **Run matching**. Loading and previewing do not start analysis.

The matcher normalizes names, streets, ZIPs, domains, email domains, and phones. An index retrieves candidates by distinctive name terms, acronym, street, domain, ZIP, email, and phone, with broader geographic fallback. State, city, five-digit ZIP, website-root-domain, and physical-address contradictions always disqualify a pair, even if a field is excluded from scoring. Different suites and missing evidence require review. Results show High, Medium / Review needed, or No Match; evidence scores, successful paths, hard conflicts, top three viable candidates, and rejected candidates are visible. The local reviewer can Confirm match, Not a match, or Skip and save notes. A hard-conflict candidate cannot be confirmed from the interface. Stop preserves completed rows and marks the rest Not processed.

CSV and XLSX exports include exactly one `best_match` row per incoming row. XLSX also contains `top3_candidates`, `rejected_candidates`, `mapping_main`, `mapping_secondary`, and run details; candidates are never padded. No Match rows leave matched Account fields blank. Additional Account fields may be selected. **Run local verification** checks the selected candidate against the bundled fictional NPI registry and compares reserved `.invalid` website domains. It produces a clearly labeled rule-based training explanation. Failed or unavailable checks say **Not verified**; verification never changes confidence. Optional results appear in CSV/XLSX exports. **Train from saved reviews** fits a local model using synthetic labels and saved reviews, with organization-separated train, validation, and held-out groups. The model gives advisory suggestions only for uncertain, non-conflicting pairs; it never overrides hard rules or the engine verdict. The 500 matcher scenario outcomes and best candidates match in both Training API and Training Excel modes.

Current limitations: verification is a fictional local simulation and is run on demand for one candidate at a time. Large import previews run on the UI thread. Native file-dialog interactions have not yet been manually completed.

## Health Check

Open **Health Check**, choose the previous complete week, previous complete month, previous three complete months, a custom range, or dates since the previous completed run. Add up to eight Account filters; AND is evaluated before OR. Date and mandatory exclusions apply to every branch. The run excludes Test Accounts, System Admin owned Accounts, and Archived, Third Party, and Vendor record types. Created By does not cause exclusion. If owner or record type information cannot be read, the run stops with an explicit error.

Each eligible Account receives 14 Pass, Flagged, or Not checked outcomes with evidence. NPI checks use only `fictional_npi_registry.json`; blank values and likely mismatches are flagged, while missing registry entries are Not checked. The independent owner sign-off warning covers Live Accounts and Prospects with an open Opportunity; unavailable Opportunity data shows Unknown. Summary shows counts, creator volume against a configurable threshold, and a clickable 14-check chart. Accounts can be searched, filtered, paged, inspected, annotated, and marked Reviewed. Completed and stopped runs, plus reviews, are stored in local SQLite. CSV exports contain all selected Account rows; Excel exports contain Summary, Accounts, and Findings sheets with a native bar chart. Export flagged and Export all are available.

Current limitations: a visible Windows desktop session and native file dialogs have not yet been manually verified. NPI entries are intentionally fictional and never sent to a real registry.

## Training Review Board and unsent owner drafts

Run **Account Merge Checklist**. For a **Manual Review** or **Escalate** pair, use **Add this pair to Monday board** on its result row or detail screen, then enter a free-text Request Type. The app creates one local item per retained/dissolving pair. Its retained Account is the item name. It stores the checklist summary, Account types and owner labels, status **Pending with Patrycja**, priority **Medium**, fictional reviewer label, local Account links, and owner emails in a separate local table. The board screen shows item details, checklist cautions, a formatted unsent owner draft, attachments, notes, and retry status.

The owner draft uses only verified fictional `.invalid` addresses and includes both owners when distinct and available. It uses the exact subject **Quick check on a possible duplicate account**, greets the dissolving owner normally, and contains both clickable local Account links. No email is sent. On Windows, the optional `pywin32` dependency lets classic Outlook save an unsent `.oft` template and reopen it for recipient, subject, greeting, phrase, name, and link checks. If classic Outlook or a verified address is unavailable, the item remains **Needs attention** with the checklist attachment and a **Retry** action. The app does not claim a verified `.oft` until that verification succeeds.

The item form and board Retry control can simulate an interrupted upload or attachment failure. Retrying reuses the same item and attachment slots, preserving notes and existing files. The review board is entirely local; it never connects to Monday.com. The offscreen desktop test exercises item creation and the board screen. Classic Outlook COM behavior and native file opening have not yet been manually verified in a visible Windows session.

## Training Center

Select **Training Center** to choose among 2,500 guided scenarios, 500 for each tool. Filter by tool, difficulty, scenario family, learning objective, or search text. Each exercise gives a task and supplied IDs without exposing its expected result. **Open actual tool with these IDs** selects and preloads the correct analysis screen. Run the tool, inspect its findings, return to the exercise, choose an outcome, and submit. After submission, **Reveal answer key** shows expected result, evidence, rules, incorrect alternatives, why review or escalation is needed, and what a seasoned reviewer should notice. The screen highlights evidence rules absent from the trainee's notes. **Retry** opens the tool again with the same IDs.

The **Trainer view** shows expected outcomes, rule coverage, counts, completion history, and progress. Attempts and answer reveals persist in local SQLite across launches. The trainee catalog and normal analysis screens do not expose answer keys.

**Reset training data** asks for confirmation and regenerates deterministic fictional records, workbook, registry, scenarios, and answer keys. It clears local analysis history, review decisions and notes, board items and attachments, Excel indexes, and the local matcher model. A separate checkbox controls whether training attempts and progress are cleared. Reset only writes the generated training directory and the application's local storage. It runs in a background worker and refuses to start while analysis or board work is active.

Current limitations: a visible Windows desktop session, native file dialogs, and classic Outlook have not yet been manually verified. The offscreen desktop walkthrough covers a guided merge exercise through tool prefill, submission, answer reveal, and trainer view.

## Trainer quick start

1. Run `launch_training.bat`, then open **Training Center** in the left navigation.
2. Select a tool and an exercise. Read the task and supplied IDs; the expected result is hidden.
3. Choose **Open actual tool with these IDs**. Run the analysis and inspect its evidence.
4. Choose **Return to exercise**, select your outcome, add reasoning, and submit.
5. Choose **Reveal answer key** to compare the expected outcome and evidence. **Trainer view** shows coverage and completion history.
6. To restart, choose **Reset training data** in Training Center, confirm, and choose whether to clear saved attempts and progress.

## Samples, history, and settings

`samples/imports` contains fictional CSV files for Lookup, Location, Merge, and Matcher; `samples/exports` contains one actual XLSX export from each tool. See `samples/README.md` for exact import choices. Run `.venv\Scripts\python.exe -m samples.create_samples` to recreate the files from bundled data.

**History** records local preference changes. **Settings** stores Reduce motion on this computer. The data-source selector switches the five analysis tools between the Training API and Training Excel. The ambient video pauses on window blur, page hiding, or reduced motion, with a local still-image fallback.

## Troubleshooting

- **Python launcher not found:** install Python 3.11 for Windows with the `py` launcher, then rerun `install_training.bat`.
- **Missing React build:** the release includes `frontend/dist`. If it was removed, install Node.js and run `build_training.bat`.
- **Missing training data:** restore `training_data/generated` from the release ZIP, or run `.venv\Scripts\python.exe -m training_data.generate`.
- **Training Excel is slow on first use:** the first selection builds a local index; later launches reuse it until the workbook changes.
- **Owner draft needs attention:** review the fictional addresses and install classic Outlook if `.oft` templates are required. The app never sends mail.
- **Offscreen Qt errors:** use `verify_training.bat` for the configured automated check; run `launch_training.bat` normally for visible use.

## Known limitations

Large file-import previews can pause the interface briefly. Completing native file-dialog workflows, an ordinary visible launch without the managed-session override, and classic Outlook COM behavior remain to be verified on the target desktop. These limits and the completed test evidence are detailed in `VERIFICATION.md`.

