import tempfile
import unittest
from pathlib import Path

from backend.persistence import LocalStore


class LocalStoreTests(unittest.TestCase):
    def test_preferences_and_history_survive_reopen(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "training.db"
            store = LocalStore(path)
            store.set_preference("source", "excel")
            store.log_event("source_changed", {"source": "excel"})
            reopened = LocalStore(path)
            self.assertEqual(reopened.get_preference("source"), "excel")
            self.assertEqual(reopened.recent_events()[0]["detail"]["source"], "excel")


if __name__ == "__main__":
    unittest.main()
