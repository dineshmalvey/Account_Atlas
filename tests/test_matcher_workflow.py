import json
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer

from backend.persistence import LocalStore
from desktop.bridge import DesktopBridge
from training_data.generate import OUTPUT


def test_matcher_bridge_worker_source_parity_and_reviews(tmp_path: Path):
    app = QCoreApplication.instance() or QCoreApplication([])
    store = LocalStore(tmp_path / "local.db")
    bridge = DesktopBridge(store, OUTPUT / "training.db", OUTPUT / "Salesforce_Objects_Training.xlsx",
                           tmp_path / "indexes")
    request = {"mode": "compare", "incoming": {"type": "training_ids", "ids": ["ACC000000000001"]},
               "reference": {"type": "training"}, "matchingMode": "detailed",
               "selectedFields": ["name", "billing_street", "billing_city", "billing_state", "billing_zip", "website"]}

    def run_once():
        loop = QEventLoop()
        completed = []
        progress = []
        finished = lambda value: (completed.extend(json.loads(value)), loop.quit())
        failed = lambda message: (completed.append({"error": message}), loop.quit())
        on_progress = lambda index, total, value: progress.append((index, total))
        bridge.matcherFinished.connect(finished)
        bridge.matcherFailed.connect(failed)
        bridge.matcherProgress.connect(on_progress)
        started = json.loads(bridge.startMatcher(json.dumps(request)))
        assert started["ok"]
        assert not json.loads(bridge.startMatcher(json.dumps(request)))["ok"]
        QTimer.singleShot(15000, loop.quit)
        loop.exec()
        assert bridge._matcher_worker is not None
        bridge._matcher_worker.wait()
        bridge.matcherFinished.disconnect(finished)
        bridge.matcherFailed.disconnect(failed)
        bridge.matcherProgress.disconnect(on_progress)
        assert progress == [(1, 1)]
        assert len(completed) == 1, completed
        return completed[0]

    api = run_once()
    assert api["confidence"] == "High"
    assert api["best_match"]["account"]["id"] == "ACC000000000002"
    assert json.loads(bridge.setSource("excel"))["ok"]
    excel = run_once()
    assert api == excel
    review = json.loads(bridge.saveMatcherReview(json.dumps({
        "incomingKey": api["incoming"]["id"],
        "candidateId": api["best_match"]["account"]["id"],
        "decision": "Confirm match", "notes": "Verified training pair",
    })))
    assert review["ok"]
    reopened = LocalStore(tmp_path / "local.db")
    assert reopened.get_matcher_review("ACC000000000001", "ACC000000000002")["decision"] == "Confirm match"
