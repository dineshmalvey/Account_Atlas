"""Offscreen smoke test for the bundled desktop view."""

import os
import sys
import tempfile
from pathlib import Path

from openpyxl import load_workbook
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from backend.persistence import LocalStore
from desktop.bridge import DesktopBridge
from desktop.main import INDEX, OfflinePage


def main() -> int:
    assert INDEX.is_file(), f"Missing build: {INDEX}"
    app = QApplication(sys.argv)
    with tempfile.TemporaryDirectory() as directory:
        view = QWebEngineView()
        page = OfflinePage(view.page().profile(), view)
        view.setPage(page)
        store = LocalStore(Path(directory) / "user.db")
        generated = INDEX.parents[2] / "training_data" / "generated"
        bridge = DesktopBridge(store, generated / "training.db", generated / "Salesforce_Objects_Training.xlsx",
                               Path(directory) / "indexes")
        merge_sample = INDEX.parents[2] / "samples" / "imports" / "merge_pairs.csv"
        assert merge_sample.is_file()
        QFileDialog.getOpenFileName = lambda *args: (str(merge_sample), "CSV")
        lookup_export = Path(directory) / "lookup_filtered.xlsx"
        QFileDialog.getSaveFileName = lambda *args: (str(lookup_export), "Excel workbook (*.xlsx)")
        QMessageBox.question = lambda *args: QMessageBox.StandardButton.No
        channel = QWebChannel(page)
        channel.registerObject("atlas", bridge)
        page.setWebChannel(channel)
        assert not page.acceptNavigationRequest(QUrl("https://example.com"), None, True)
        result = {"loaded": False, "lookup": False, "lookup_search": False,
                  "lookup_filter": False, "lookup_export": False, "lookup_empty": False,
                  "merge_import": False, "merge": False, "board": False,
                  "location": False, "matcher": False, "matcher_verification": False,
                  "health": False, "training": False}

        def verify_training() -> None:
            page.runJavaScript("document.body.innerText.includes('Answer key') && document.body.innerText.includes('Trainer overview') && document.body.innerText.includes('Completion history') && document.body.innerText.includes('MERGE-0001')",
                               lambda value: (result.__setitem__("training", result["training"] and bool(value)), app.quit()))

        def submit_training() -> None:
            page.runJavaScript("""(() => {const select = document.querySelector('.training-submit select'); select.value = 'Ready to Merge'; select.dispatchEvent(new Event('change', {bubbles: true}));})()""")
            QTimer.singleShot(350, lambda: page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Submit exercise'))?.click()"))
            QTimer.singleShot(1200, lambda: page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Reveal answer key'))?.click()"))
            QTimer.singleShot(1900, lambda: page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Trainer view'))?.click()"))
            QTimer.singleShot(3500, verify_training)

        def verify_training_prefill() -> None:
            page.runJavaScript("(() => {const fields = document.querySelectorAll('.merge-inputs textarea'); return fields.length === 2 && fields[0].value === 'ACC000000002001' && fields[1].value === 'ACC000000002002';})()",
                               lambda value: (result.__setitem__("training", bool(value)),
                                              page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Return to exercise'))?.click()"),
                                              QTimer.singleShot(450, submit_training)))

        def run_training() -> None:
            page.runJavaScript("""(() => {const field = document.querySelector('.training-filters input'); const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set; setter.call(field, 'MERGE-0001'); field.dispatchEvent(new Event('input', {bubbles: true}));})()""")
            QTimer.singleShot(400, lambda: page.runJavaScript("document.querySelector('.training-filters')?.closest('.results')?.querySelector('tbody tr')?.click()"))
            QTimer.singleShot(800, lambda: page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Open actual tool with these IDs'))?.click()"))
            QTimer.singleShot(1400, verify_training_prefill)

        def verify_board() -> None:
            page.runJavaScript("document.body.innerText.includes('Review items (1)') && document.body.innerText.includes('Pending with Patrycja') && document.body.innerText.includes('Possible duplicate training review')",
                               lambda value: (result.__setitem__("board", bool(value)),
                                              page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Location Analyzer'))?.click()"),
                                              QTimer.singleShot(500, run_location)))

        def add_board_item() -> None:
            page.runJavaScript("""(() => {
              const field = document.querySelector('.board-dialog input');
              const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
              setter.call(field, 'Possible duplicate training review');
              field.dispatchEvent(new Event('input', {bubbles: true}));
            })()""")
            QTimer.singleShot(350, lambda: page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Add review item'))?.click()"))
            QTimer.singleShot(3800, lambda: page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Training Review Board'))?.click()"))
            QTimer.singleShot(4500, verify_board)

        def verify_health() -> None:
            page.runJavaScript("document.body.innerText.includes('Run summary') && document.body.innerText.includes('Flagged by check') && document.body.innerText.includes('Creator volume')",
                               lambda value: (result.__setitem__("health", bool(value)),
                                              page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Training Center'))?.click()"),
                                              QTimer.singleShot(1800, run_training)))

        def run_health() -> None:
            page.runJavaScript("""(() => {const select = Array.from(document.querySelectorAll('select')).find(s => Array.from(s.options).some(o => o.value === 'last_week')); select.value = 'last_week'; select.dispatchEvent(new Event('change', {bubbles: true}));})()""")
            QTimer.singleShot(300, lambda: page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Run Health Check'))?.click()"))
            QTimer.singleShot(7500, verify_health)

        def verify_matcher() -> None:
            page.runJavaScript("document.body.innerText.includes('Review results') && document.body.innerText.includes('Best candidate') && document.body.innerText.includes('High')",
                               lambda value: (result.__setitem__("matcher", bool(value)),
                                              page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Run local verification'))?.click()"),
                                              QTimer.singleShot(750, verify_matcher_verification)))

        def verify_matcher_verification() -> None:
            page.runJavaScript("document.body.innerText.includes('Simulated NPI:') && document.body.innerText.includes('Simulated website:') && document.body.innerText.includes('Rule-based training explanation:') && document.body.innerText.includes('High')",
                               lambda value: (result.__setitem__("matcher_verification", bool(value)),
                                              page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Health Check'))?.click()"),
                                              QTimer.singleShot(600, run_health)))

        def run_matcher() -> None:
            page.runJavaScript("""
              (() => {
                const field = document.querySelector('.matcher-ids textarea');
                const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
                setter.call(field, 'ACC000000000001');
                field.dispatchEvent(new Event('input', { bubbles: true }));
              })()
            """)
            QTimer.singleShot(350, lambda: page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Run matching'))?.click()"))
            QTimer.singleShot(5500, verify_matcher)

        def verify_location() -> None:
            page.runJavaScript("document.body.innerText.includes('Child analysis') && document.body.innerText.includes('Linked direct child') && document.body.innerText.includes('Eligible') && document.body.innerText.includes('Merge checklist')",
                               lambda value: (result.__setitem__("location", bool(value)),
                                              page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Account Matcher'))?.click()"),
                                              QTimer.singleShot(500, run_matcher)))

        def run_location() -> None:
            page.runJavaScript("""
              (() => {
                const field = Array.from(document.querySelectorAll('h1')).find(h => h.textContent === 'Location Analyzer')?.parentElement?.querySelector('.text-input');
                const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                setter.call(field, 'ACC000000001001');
                field.dispatchEvent(new Event('input', { bubbles: true }));
              })()
            """)
            QTimer.singleShot(350, lambda: page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Analyze locations'))?.click()"))
            QTimer.singleShot(2200, verify_location)

        def verify_merge() -> None:
            page.runJavaScript("document.body.innerText.includes('Batch results') && document.body.innerText.includes('Manual Review') && document.body.innerText.includes('Practice ID')",
                               lambda value: (result.__setitem__("merge", bool(value)),
                                              page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Add this pair to Monday board'))?.click()"),
                                              QTimer.singleShot(300, add_board_item)))

        def run_merge() -> None:
            page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Import same-row pairs'))?.click()")
            QTimer.singleShot(550, lambda: page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Use these pairs'))?.click()"))
            QTimer.singleShot(1100, verify_merge_import)

        def verify_merge_import() -> None:
            page.runJavaScript("""(() => {
              const fields = document.querySelectorAll('.merge-inputs textarea');
              const mode = document.querySelector('.merge-inputs')?.closest('.lookup-panel')?.querySelector('select');
              return mode?.value === 'row_pairs' && fields[0]?.value === 'ACC000000002559\\nACC000000002903'
                && fields[1]?.value === 'ACC000000002560\\nACC000000002904';
            })()""", lambda value: (result.__setitem__("merge_import", bool(value)),
                                    page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Run checklist'))?.click()"),
                                    QTimer.singleShot(3300, verify_merge)))

        def verify_lookup() -> None:
            page.runJavaScript("document.body.innerText.includes('Training API ready') && document.body.innerText.includes('Results') && document.body.innerText.includes('Unmatched') && document.querySelector('.lookup-panel select')?.options.length > 0 && document.querySelectorAll('.field-choice input').length > 0 && Array.from(document.querySelectorAll('th')).some(h => h.textContent === 'Account.billing_zip') && (document.querySelector('.results table tbody tr:first-child td:last-child')?.textContent?.trim().length || 0) > 0 && !document.body.innerText.includes('Open Account Atlas in the desktop app.')",
                               lambda value: (result.__setitem__("lookup", bool(value)),
                                              page.runJavaScript("""(() => {
                                                const input = document.querySelector('.lookup-result-filters input');
                                                const value = document.querySelector('.results table tbody tr:first-child td:last-child')?.textContent?.trim();
                                                const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                                                setter.call(input, value); input.dispatchEvent(new Event('input', {bubbles: true}));
                                              })()"""),
                                              QTimer.singleShot(350, verify_lookup_search)))

        def verify_lookup_search() -> None:
            page.runJavaScript("document.querySelector('.results table tbody')?.querySelectorAll('tr').length === 1 && document.querySelector('.results .pager')?.textContent?.includes('of 1 matching inputs (27 total)')",
                               lambda value: (result.__setitem__("lookup_search", bool(value)),
                                              page.runJavaScript("""(() => {
                                                const input = document.querySelector('.lookup-result-filters input');
                                                const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                                                setter.call(input, ''); input.dispatchEvent(new Event('input', {bubbles: true}));
                                              })()"""),
                                              QTimer.singleShot(200, select_lookup_unmatched)))

        def select_lookup_unmatched() -> None:
            page.runJavaScript("""(() => {
              const select = document.querySelector('.lookup-result-filters select');
              select.value = 'unmatched'; select.dispatchEvent(new Event('change', {bubbles: true}));
            })()""")
            QTimer.singleShot(400, verify_lookup_filter)

        def verify_lookup_filter() -> None:
            page.runJavaScript("document.querySelector('.results table tbody')?.querySelectorAll('tr').length === 25 && document.querySelector('.results .pager')?.textContent?.includes('of 26 matching inputs (27 total)') && !document.querySelector('.results .pager button:last-child')?.disabled",
                               lambda value: (result.__setitem__("lookup_filter", bool(value)),
                                              page.runJavaScript("document.querySelector('.results .pager button:last-child')?.click()"),
                                              QTimer.singleShot(300, verify_lookup_page)))

        def verify_lookup_page() -> None:
            page.runJavaScript("document.querySelector('.results table tbody')?.querySelectorAll('tr').length === 1 && document.querySelector('.results .pager')?.textContent?.includes('Showing 26–26 of 26 matching inputs')",
                               lambda value: (result.__setitem__("lookup_filter", result["lookup_filter"] and bool(value)),
                                              page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Export all results'))?.click()"),
                                              QTimer.singleShot(950, verify_lookup_export)))

        def verify_lookup_export() -> None:
            if lookup_export.is_file():
                workbook = load_workbook(lookup_export, read_only=True, data_only=True)
                try:
                    result["lookup_export"] = workbook["Input results"].max_row == 28 and workbook["Matched records"].max_row == 2
                finally:
                    workbook.close()
            page.runJavaScript("""(() => {
              const select = document.querySelector('.lookup-result-filters select');
              select.value = 'multiple'; select.dispatchEvent(new Event('change', {bubbles: true}));
            })()""")
            QTimer.singleShot(300, verify_lookup_empty)

        def verify_lookup_empty() -> None:
            page.runJavaScript("document.querySelector('.results table tbody')?.textContent?.includes('No inputs match the current search and filter.') && document.querySelector('.results .pager')?.textContent?.includes('Showing 0–0 of 0 matching inputs')",
                               lambda value: (result.__setitem__("lookup_empty", bool(value)),
                                              page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Account Merge Checklist'))?.click()"),
                                              QTimer.singleShot(500, run_merge)))

        def finished(ok: bool) -> None:
            result["loaded"] = ok
            if not ok:
                app.quit()
                return
            page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Salesforce Data Lookup'))?.click()")
            QTimer.singleShot(650, lambda: page.runJavaScript("""(() => {
              const panel = Array.from(document.querySelectorAll('h1')).find(h => h.textContent === 'Salesforce Data Lookup')?.parentElement?.querySelector('.lookup-panel');
              const input = panel?.querySelector('textarea');
              const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
              setter.call(input, ['ACC000000000001', ...Array(26).fill('')].join('\\n')); input.dispatchEvent(new Event('input', {bubbles: true}));
              const accountChoices = panel?.querySelectorAll('.field-choice')[1];
              Array.from(accountChoices?.querySelectorAll('label') || []).find(label => label.textContent?.includes('Billing Zip'))?.querySelector('input')?.click();
            })()"""))
            QTimer.singleShot(1000, lambda: page.runJavaScript("Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('Run lookup'))?.click()"))
            QTimer.singleShot(2500, verify_lookup)

        view.loadFinished.connect(finished)
        QTimer.singleShot(75000, app.quit)
        view.load(QUrl.fromLocalFile(str(Path(INDEX))))
        app.exec()
        print(f"Qt local React load: {result['loaded']}; lookup: {result['lookup']}; search: {result['lookup_search']}; filter/pages: {result['lookup_filter']}; full export: {result['lookup_export']}; empty filter: {result['lookup_empty']}; merge import: {result['merge_import']}; merge: {result['merge']}; board: {result['board']}; location: {result['location']}; matcher: {result['matcher']}; local verification: {result['matcher_verification']}; health: {result['health']}; training: {result['training']}")
        return 0 if all(result.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
