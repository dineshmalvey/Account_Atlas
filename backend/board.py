"""Local review board and unsent owner sign-off draft simulation."""

from __future__ import annotations

import hashlib
import html
import re
from pathlib import Path

from backend.data.schema import OBJECTS
from backend.data.sources import DataSourceError, Source
from backend.engines.merge import MergeEngine, MergePair, clean_account_id
from backend.exports.merge import export_merge
from backend.persistence import LocalStore

SUBJECT = "Quick check on a possible duplicate account"
REVIEWER = "Patrycja Witanowska (fictional training label)"
BOARD_STATUS = "Pending with Patrycja"
GENERIC_NAMES = {"system admin", "payerpath"}


def _verified_email(user: dict | None) -> str:
    if not user:
        return ""
    email = str(user.get("email", "")).strip()
    return email if re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.invalid", email) else ""


def _greeting(dissolving_owner: dict | None, retaining_owner: dict | None) -> str:
    person = dissolving_owner
    if person and person.get("name", "").strip().casefold() == "unassigned user":
        person = retaining_owner
    name = str((person or {}).get("name", "")).strip()
    if not name:
        return "Hello"
    return f"Hi {name if name.casefold() in GENERIC_NAMES else name.split()[0]}"


def _account_page(path: Path, account: dict) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    name = html.escape(account.get("name", ""))
    fields = "".join(f"<dt>{html.escape(key.replace('_', ' ').title())}</dt><dd>{html.escape(str(value))}</dd>"
                     for key, value in account.items() if key in {"id", "name", "account_type", "billing_city",
                                                                    "billing_state", "website", "phone"})
    path.write_text(f'<!doctype html><html><head><meta charset="utf-8"><title>{name}</title></head>'
                    f'<body><h1>{name}</h1><p>Account Atlas Training · fictional local record</p><dl>{fields}</dl></body></html>',
                    encoding="utf-8")
    return path.resolve().as_uri()


def compose_draft(retain: dict, dissolve: dict, retaining_owner: dict | None,
                  dissolving_owner: dict | None, retain_url: str, dissolve_url: str,
                  cautions: list[str]) -> tuple[str, str, list[str]]:
    greeting = _greeting(dissolving_owner, retaining_owner)
    recipient_emails = list(dict.fromkeys(email for email in
                                           (_verified_email(dissolving_owner), _verified_email(retaining_owner)) if email))
    caution_text = "; ".join(cautions) if cautions else "No additional checklist cautions were identified."
    body = (f"{greeting},\n\nHope you're well!\n\nWe are reviewing a possible duplicate account. "
            f"The dissolving Account is {dissolve['name']} ({dissolve_url}); the retained Account is "
            f"{retain['name']} ({retain_url}). Is the dissolving Account still needed? "
            f"Please share any concerns before merging.\n\nChecklist cautions: {caution_text}\n\n"
            "This is an unsent fictional training draft.")
    links = (f'<a href="{html.escape(dissolve_url, quote=True)}">{html.escape(dissolve["name"])}</a>',
             f'<a href="{html.escape(retain_url, quote=True)}">{html.escape(retain["name"])}</a>')
    html_body = ("<!doctype html><html><head><meta charset=\"utf-8\"></head><body>"
                 f"<p>{html.escape(greeting)},</p><p>Hope you're well!</p>"
                 f"<p>We are reviewing a possible duplicate account. The dissolving Account is {links[0]}; "
                 f"the retained Account is {links[1]}. Is the dissolving Account still needed? "
                 "Please share any concerns before merging.</p>"
                 f"<p><strong>Checklist cautions:</strong> {html.escape(caution_text)}</p>"
                 "<p>This is an unsent fictional training draft.</p></body></html>")
    return body, html_body, recipient_emails


class ClassicOutlookDraft:
    """Use classic Outlook COM only when available. Never send a message."""

    def create_and_verify(self, path: Path, recipients: list[str], subject: str,
                          html_body: str, retain_name: str, dissolve_name: str,
                          retain_url: str, dissolve_url: str) -> None:
        try:
            import pythoncom  # type: ignore[import-not-found]
            import win32com.client  # type: ignore[import-not-found]
            pythoncom.CoInitialize()
            try:
                self._create_template(path, recipients, subject, html_body, retain_name,
                                      dissolve_name, retain_url, dissolve_url)
            finally:
                pythoncom.CoUninitialize()
        except (ImportError, OSError, AttributeError) as error:
            raise RuntimeError(f"Classic Outlook is unavailable: {error}") from error

    @staticmethod
    def _create_template(path: Path, recipients: list[str], subject: str, html_body: str,
                         retain_name: str, dissolve_name: str, retain_url: str, dissolve_url: str) -> None:
        import win32com.client  # type: ignore[import-not-found]
        outlook = win32com.client.Dispatch("Outlook.Application")
        mail = outlook.CreateItem(0)
        mail.To = "; ".join(recipients)
        mail.Subject = subject
        mail.HTMLBody = html_body
        mail.SaveAs(str(path), 2)  # olTemplate; creates an unsent .oft
        reopened = outlook.CreateItemFromTemplate(str(path))
        actual_to = str(reopened.To).casefold()
        actual_html = str(reopened.HTMLBody)
        if (any(email.casefold() not in actual_to for email in recipients)
                or reopened.Subject != subject
                or "Hope you're well!" not in actual_html
                or retain_name not in html.unescape(actual_html)
                or dissolve_name not in html.unescape(actual_html)
                or retain_url not in html.unescape(actual_html)
                or dissolve_url not in html.unescape(actual_html)
                or _greeting_text(html_body) not in html.unescape(actual_html)):
            raise RuntimeError("Saved Outlook template failed content verification")


def _greeting_text(html_body: str) -> str:
    match = re.search(r"<p>(Hi [^<]+|Hello),</p>", html_body)
    return html.unescape(match.group(1)) if match else ""


class ReviewBoard:
    def __init__(self, store: LocalStore, source: Source, directory: Path, outlook=None):
        self.store = store
        self.source = source
        self.directory = Path(directory)
        self.outlook = outlook or ClassicOutlookDraft()

    def _record(self, object_name: str, identifier: str) -> dict | None:
        if not identifier:
            return None
        found = self.source.query(object_name, OBJECTS[object_name][1], "id", identifier, 1)
        return found[0] if found else None

    def _owner(self, identifier: str) -> dict | None:
        try:
            return self._record("User", identifier)
        except (DataSourceError, OSError):
            return None

    def add_pair(self, retain_id: str, dissolve_id: str, request_type: str,
                 failure_mode: str = "none") -> dict:
        retain_id, dissolve_id = clean_account_id(retain_id), clean_account_id(dissolve_id)
        request_type = request_type.strip()
        if not request_type or len(request_type) > 500:
            raise ValueError("Enter a Request Type of up to 500 characters")
        existing = self.store.find_board_pair(retain_id, dissolve_id)
        if existing:
            return existing
        if failure_mode not in {"none", "interrupted", "attachment_failure"}:
            raise ValueError("Unknown simulated failure mode")
        checklist = MergeEngine(self.source).analyze(MergePair(retain_id, dissolve_id))
        if checklist["verdict"] not in {"Manual Review", "Escalate"}:
            raise ValueError("Only Manual Review and Escalate pairs can be added to the review board")
        retain = self._record("Account", retain_id)
        dissolve = self._record("Account", dissolve_id)
        if not retain or not dissolve:
            raise DataSourceError("Both Account records must be available")
        retain_owner = self._owner(retain.get("owner_id", ""))
        dissolve_owner = self._owner(dissolve.get("owner_id", ""))
        retain_url = _account_page(self.directory / "accounts" / f"{retain_id}.html", retain)
        dissolve_url = _account_page(self.directory / "accounts" / f"{dissolve_id}.html", dissolve)
        cautions = [f"{check['name']}: {check['summary']}" for check in checklist["checks"]
                    if check["status"] != "Pass"]
        body, formatted, recipients = compose_draft(retain, dissolve, retain_owner, dissolve_owner,
                                                       retain_url, dissolve_url, cautions)
        data = {"CheckPoint_summary": "; ".join(cautions) or "No checklist cautions", "Retain account": retain["name"],
                "Dissolve Account": dissolve["name"], "R_Type": retain.get("account_type", ""),
                "D_Type": dissolve.get("account_type", ""), "Request_Type": request_type,
                "Status": BOARD_STATUS, "Priority": "Medium", "Created Date": "",
                "Assigned reviewer": REVIEWER,
                "Retain_Acc_AO": (retain_owner or {}).get("name", ""),
                "Dissolve_Acc_AO": (dissolve_owner or {}).get("name", ""),
                "Retain_Acc_URL": retain_url, "Dissolve_Acc_URL": dissolve_url,
                "Email_Body": body, "Formatted_Email_Draft": formatted,
                "Create_Email_Draft": True, "subject": SUBJECT, "recipients": recipients,
                "draft_status": "Needs attention", "checklist": checklist}
        prior_review = self.store.get_merge_review(retain_id, dissolve_id)
        owner_emails = {"retain": _verified_email(retain_owner), "dissolve": _verified_email(dissolve_owner)}
        item_id, created = self.store.create_board_item(retain_id, dissolve_id, data,
                                                        prior_review["notes"], owner_emails)
        if created:
            data["Created Date"] = self.store.board_item(item_id)["created_at"]
            self.store.update_board_item(item_id, data=data)
            return self.retry(item_id, failure_mode)
        return self.store.board_item(item_id)

    def retry(self, item_id: int, failure_mode: str = "none") -> dict:
        if failure_mode not in {"none", "interrupted", "attachment_failure"}:
            raise ValueError("Unknown simulated failure mode")
        item = self.store.board_item(item_id)
        if failure_mode == "interrupted":
            return self.store.update_board_item(item_id, retry_status="Needs attention",
                                                last_error="Simulated upload interruption")
        item_dir = self.directory / "attachments" / str(item_id)
        item_dir.mkdir(parents=True, exist_ok=True)
        checklist_path = item_dir / "checklist.xlsx"
        attached = {attachment["kind"]: attachment for attachment in item["attachments"]}
        if "checklist" not in attached or not checklist_path.is_file():
            export_merge(checklist_path, [item["checklist"]], "Local training board")
            if failure_mode == "attachment_failure":
                return self.store.update_board_item(item_id, retry_status="Needs attention",
                                                    last_error="Simulated checklist attachment failure")
            self.store.add_board_attachment(item_id, "checklist", str(checklist_path),
                                            hashlib.sha256(checklist_path.read_bytes()).hexdigest())
        if not item["recipients"]:
            data = {key: value for key, value in item.items() if key not in
                    {"id", "retain_id", "dissolve_id", "notes", "retry_status", "last_error",
                     "created_at", "updated_at", "owner_emails", "attachments"}}
            data["draft_status"] = "Needs attention"
            return self.store.update_board_item(item_id, data=data, retry_status="Needs attention",
                                                last_error="No verified fictional owner email address")
        template_path = item_dir / "owner-signoff.oft"
        try:
            self.outlook.create_and_verify(template_path, item["recipients"], SUBJECT,
                                           item["Formatted_Email_Draft"], item["Retain account"],
                                           item["Dissolve Account"], item["Retain_Acc_URL"], item["Dissolve_Acc_URL"])
        except Exception as error:
            data = {key: value for key, value in item.items() if key not in
                    {"id", "retain_id", "dissolve_id", "notes", "retry_status", "last_error",
                     "created_at", "updated_at", "owner_emails", "attachments"}}
            data["draft_status"] = "Needs attention"
            return self.store.update_board_item(item_id, data=data, retry_status="Needs attention",
                                                last_error=str(error))
        if not template_path.is_file():
            raise RuntimeError("Outlook template was not saved")
        self.store.add_board_attachment(item_id, "outlook_template", str(template_path),
                                        hashlib.sha256(template_path.read_bytes()).hexdigest())
        data = {key: value for key, value in item.items() if key not in
                {"id", "retain_id", "dissolve_id", "notes", "retry_status", "last_error",
                 "created_at", "updated_at", "owner_emails", "attachments"}}
        data["draft_status"] = "Verified unsent Outlook template"
        return self.store.update_board_item(item_id, data=data, retry_status="Complete", last_error="")
