# Fictional practice files

The `imports` folder contains CSV examples for the app's file-import controls. All IDs and domains are synthetic.

| File | Use |
| --- | --- |
| `lookup_ids.csv` | Data Lookup: choose Account, ID, CSV, and the `Account ID` column. It includes a duplicate, a blank, and an unmatched ID. |
| `location_children.csv` | Location Analyzer: choose **Choose parent & children**, enter parent `ACC000000001601`, then import the `Child Account ID` column. |
| `merge_pairs.csv` | Merge Checklist: import both ID columns as same-row pairs, then run the checklist. Retained ID is on the left of each pair. |
| `matcher_incoming.csv` | Account Matcher: select incoming file and map the named columns. |
| `matcher_reference.csv` | Account Matcher: select a separate reference file and map the same columns. |

The `exports` folder contains actual results from the five analysis/export paths. The Lookup workbook includes selected additional Account fields. The Matcher workbook includes optional local verification evidence for its viable candidates. These are reference examples, not answer keys. Run `.venv\Scripts\python.exe -m samples.create_samples` from the project root to regenerate them from the bundled fictional dataset.
