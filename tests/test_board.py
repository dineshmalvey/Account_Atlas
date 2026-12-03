"""Local board and owner draft behavior, without launching Outlook."""

import html
import sqlite3
import sys
import types
from pathlib import Path

import pytest

from backend.board import BOARD_STATUS, REVIEWER, SUBJECT, ClassicOutlookDraft, ReviewBoard, compose_draft
from backend.data.sources import TrainingAPI, TrainingExcel
from backend.persistence import LocalStore
from training_data.generate import generate


RETAIN = "ACC000000002001"
DISSOLVE = "ACC000000002002"


class VerifiedFakeOutlook:
    def __init__(self):
        self.calls = 0

    def create_and_verify(self, path, recipients, subject, html_body, retain_name,
                          dissolve_name, retain_url, dissolve_url):
        self.calls += 1
        assert recipients and all(address.endswith(".invalid") for address in recipients)
        assert subject == SUBJECT
        assert "Hope you're well!" in html_body
        assert retain_name in html.unescape(html_body)
        assert dissolve_name in html.unescape(html_body)
        assert retain_url in html.unescape(html_body)
        assert dissolve_url in html.unescape(html_body)
        path.write_bytes(b"Verified fake Outlook template for isolated test")


class UnavailableOutlook:
    def create_and_verify(self, *args):
        raise RuntimeError("Classic Outlook is unavailable for this training session")


@pytest.fixture
def board_env(tmp_path):
    generated = tmp_path / "generated"
    generate(generated)
    store = LocalStore(tmp_path / "local" / "user.db")
    source = TrainingAPI(generated / "training.db")
    return tmp_path, generated, store, source


def test_board_item_mapping_draft_and_idempotent_retry(board_env):
    root, _generated, store, source = board_env
    fake = VerifiedFakeOutlook()
    board = ReviewBoard(store, source, root / "board", fake)
    store.save_merge_review(RETAIN, DISSOLVE, True, "Original review note")
    item = board.add_pair(RETAIN, DISSOLVE, "Possible duplicate owner review")
    assert item["id"] == 1
    assert item["Retain account"] == item["checklist"]["retain_name"]
    assert item["Dissolve Account"] == item["checklist"]["dissolve_name"]
    assert item["Request_Type"] == "Possible duplicate owner review"
    assert item["Status"] == BOARD_STATUS
    assert item["Priority"] == "Medium"
    assert item["Assigned reviewer"] == REVIEWER
    assert item["Created Date"] == item["created_at"]
    assert item["notes"] == "Original review note"
    assert item["subject"] == SUBJECT
    assert item["draft_status"] == "Verified unsent Outlook template"
    assert item["retry_status"] == "Complete"
    assert set(attachment["kind"] for attachment in item["attachments"]) == {"checklist", "outlook_template"}
    assert all(Path(attachment["path"]).is_file() for attachment in item["attachments"])
    assert item["Retain_Acc_URL"].startswith("file:///")
    assert item["Dissolve_Acc_URL"].startswith("file:///")
    assert item["Retain_Acc_AO"] and item["Dissolve_Acc_AO"]
    assert item["owner_emails"]["retain"].endswith(".invalid")
    assert item["owner_emails"]["dissolve"].endswith(".invalid")
    assert item["recipients"] == list(dict.fromkeys(
        [item["owner_emails"]["dissolve"], item["owner_emails"]["retain"]]))
    duplicate = board.add_pair(RETAIN, DISSOLVE, "Different text")
    assert duplicate["id"] == item["id"]
    assert duplicate["Request_Type"] == item["Request_Type"]
    store.update_board_item(item["id"], notes="Keep this note")
    retried = board.retry(item["id"])
    assert retried["notes"] == "Keep this note"
    assert len(retried["attachments"]) == 2
    assert len(store.board_items()) == 1
    assert fake.calls == 2


@pytest.mark.parametrize("failure_mode", ["interrupted", "attachment_failure"])
def test_failure_then_retry_reuses_item_and_preserves_attachment(board_env, failure_mode):
    root, _generated, store, source = board_env
    fake = VerifiedFakeOutlook()
    board = ReviewBoard(store, source, root / "board", fake)
    item = board.add_pair(RETAIN, DISSOLVE, "Owner sign-off", failure_mode)
    assert item["retry_status"] == "Needs attention"
    assert len(item["attachments"]) == 0
    store.update_board_item(item["id"], notes="Preserve after retry")
    completed = board.retry(item["id"])
    assert completed["id"] == item["id"]
    assert completed["retry_status"] == "Complete"
    assert completed["notes"] == "Preserve after retry"
    assert len(completed["attachments"]) == 2
    assert len(store.board_items()) == 1
    interrupted_again = board.retry(item["id"], "interrupted")
    assert interrupted_again["retry_status"] == "Needs attention"
    assert len(interrupted_again["attachments"]) == 2


def test_unavailable_outlook_keeps_item_and_checklist_for_retry(board_env):
    root, _generated, store, source = board_env
    board = ReviewBoard(store, source, root / "board", UnavailableOutlook())
    item = board.add_pair(RETAIN, DISSOLVE, "Need approval")
    assert item["retry_status"] == "Needs attention"
    assert item["draft_status"] == "Needs attention"
    assert "Classic Outlook is unavailable" in item["last_error"]
    assert [attachment["kind"] for attachment in item["attachments"]] == ["checklist"]
    fake = VerifiedFakeOutlook()
    board.outlook = fake
    completed = board.retry(item["id"])
    assert completed["retry_status"] == "Complete"
    assert len(completed["attachments"]) == 2


def test_html_encoding_greetings_and_verified_recipients():
    retain = {"name": "Retain <script>"}
    dissolve = {"name": "Dissolve & Co"}
    owner_r = {"name": "System Admin", "email": "admin@account-atlas.invalid"}
    owner_d = {"name": "Unassigned User", "email": "not-an-address"}
    body, rendered, recipients = compose_draft(retain, dissolve, owner_r, owner_d,
                                                "file:///retain.html", "file:///dissolve.html",
                                                ["Review <owner> before merge"])
    assert body.startswith("Hi System Admin,")
    assert "Hope you're well!" in body
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered
    assert "Dissolve &amp; Co" in rendered
    assert "Review &lt;owner&gt;" in rendered
    assert 'href="file:///retain.html"' in rendered
    assert 'href="file:///dissolve.html"' in rendered
    assert recipients == ["admin@account-atlas.invalid"]
    body2, _rendered2, recipients2 = compose_draft(retain, dissolve, owner_r,
        {"name": "Patrycja Witanowska", "email": "patrycja@account-atlas.invalid"},
        "file:///retain.html", "file:///dissolve.html", [])
    assert body2.startswith("Hi Patrycja,")
    assert recipients2 == ["patrycja@account-atlas.invalid", "admin@account-atlas.invalid"]


def test_board_uses_excel_source_too(board_env):
    root, generated, store, _source = board_env
    source = TrainingExcel(generated / "Salesforce_Objects_Training.xlsx", root / "index")
    item = ReviewBoard(store, source, root / "board", UnavailableOutlook()).add_pair(
        RETAIN, DISSOLVE, "Check ownership")
    assert item["checklist"]["verdict"] == "Manual Review"
    assert item["retry_status"] == "Needs attention"


def test_request_type_is_required(board_env):
    root, _generated, store, source = board_env
    board = ReviewBoard(store, source, root / "board", UnavailableOutlook())
    with pytest.raises(ValueError, match="Request Type"):
        board.add_pair(RETAIN, DISSOLVE, "")


def test_missing_owner_email_is_not_invented(board_env):
    root, generated, store, source = board_env
    with sqlite3.connect(generated / "training.db") as connection:
        owner = connection.execute("SELECT owner_id FROM Account WHERE id = ?", (RETAIN,)).fetchone()[0]
        connection.execute("UPDATE User SET email = '' WHERE id = ?", (owner,))
    item = ReviewBoard(store, source, root / "board", VerifiedFakeOutlook()).add_pair(
        RETAIN, DISSOLVE, "Check owner")
    assert item["recipients"] == []
    assert item["retry_status"] == "Needs attention"
    assert "No verified fictional owner email" in item["last_error"]
    assert [attachment["kind"] for attachment in item["attachments"]] == ["checklist"]


def test_classic_outlook_template_is_reopened_and_verified(monkeypatch, tmp_path):
    class FakeMail:
        To = ""
        Subject = ""
        HTMLBody = ""

        def SaveAs(self, path, format_code):
            assert format_code == 2
            Path(path).write_bytes(b"isolated fake template")

    class FakeOutlook:
        def __init__(self):
            self.mail = FakeMail()
            self.bad_to = False

        def CreateItem(self, kind):
            assert kind == 0
            return self.mail

        def CreateItemFromTemplate(self, path):
            assert Path(path).is_file()
            return (types.SimpleNamespace(To="wrong@account-atlas.invalid", Subject=self.mail.Subject,
                                          HTMLBody=self.mail.HTMLBody) if self.bad_to else self.mail)

    outlook = FakeOutlook()
    client = types.ModuleType("win32com.client")
    client.Dispatch = lambda name: outlook
    package = types.ModuleType("win32com")
    package.client = client
    monkeypatch.setitem(sys.modules, "win32com", package)
    monkeypatch.setitem(sys.modules, "win32com.client", client)
    body, formatted, recipients = compose_draft(
        {"name": "Retained Clinic"}, {"name": "Dissolving Clinic"},
        {"name": "Owner Retain", "email": "retain@account-atlas.invalid"},
        {"name": "Owner Dissolve", "email": "dissolve@account-atlas.invalid"},
        "file:///retain.html", "file:///dissolve.html", ["Review ownership"])
    assert body.startswith("Hi Owner,")
    path = tmp_path / "draft.oft"
    ClassicOutlookDraft._create_template(path, recipients, SUBJECT, formatted,
        "Retained Clinic", "Dissolving Clinic", "file:///retain.html", "file:///dissolve.html")
    assert path.is_file()
    assert outlook.mail.To == "; ".join(recipients)
    outlook.bad_to = True
    with pytest.raises(RuntimeError, match="verification"):
        ClassicOutlookDraft._create_template(path, recipients, SUBJECT, formatted,
            "Retained Clinic", "Dissolving Clinic", "file:///retain.html", "file:///dissolve.html")
