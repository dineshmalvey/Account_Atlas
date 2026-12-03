"""Explainable, local-only pre-merge checklist for fictional Accounts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Callable

from backend.data.schema import OBJECTS
from backend.data.sources import DataSourceError, Source, normalize_id


CHECK_NAMES = [
    "Dissolving Account owner", "Retained Account owner", "Active Contracts",
    "Opportunities", "Go Live Date License", "Practice ID", "Open Cases",
    "Dissolving Account Archives", "Retained Account Archives", "Archived Parent Account",
    "Key Features", "Whitespace Products and Usage", "Locations", "Licenses",
    "Account Type Escalation",
]
ESCALATION_TYPES = {"Live", "Implementation", "Archived", "Prospect"}
ID_PATTERN = re.compile(r"^[A-Za-z0-9]{15}(?:[A-Za-z0-9]{3})?$")


@dataclass(frozen=True)
class MergePair:
    retain: str
    dissolve: str


def clean_account_id(value: str) -> str:
    value = value.strip()
    if not ID_PATTERN.fullmatch(value):
        raise ValueError(f"Invalid synthetic Account ID: {value or '<blank>'}")
    if len(value) == 18 and not value.endswith("TNG"):
        raise ValueError(f"Invalid synthetic 18-character Account ID: {value}")
    value = normalize_id(value)
    if not value.startswith("ACC"):
        raise ValueError(f"Not a synthetic Account ID: {value}")
    return value


def parse_pairs(mode: str, retained: list[str], dissolving: list[str]) -> list[MergePair]:
    """Validate pairing direction without constructing a Cartesian product."""
    if mode not in {"one_to_one", "one_to_many", "row_pairs"}:
        raise ValueError("Choose one-to-one, one-to-many, or row-pairs mode")
    if mode == "one_to_one" and (len(retained) != 1 or len(dissolving) != 1):
        raise ValueError("One-to-one mode requires one retained and one dissolving ID")
    if mode == "one_to_many" and (len(retained) != 1 or not dissolving):
        raise ValueError("One-to-many mode requires one retained ID and at least one dissolving ID")
    if mode == "row_pairs" and (not retained or len(retained) != len(dissolving)):
        raise ValueError("Row-pairs mode requires equal nonempty row counts")
    pairs = []
    seen = set()
    for retain_raw, dissolve_raw in (zip(retained, dissolving) if mode == "row_pairs" else
                                     ((retained[0], value) for value in dissolving)):
        retain, dissolve = clean_account_id(retain_raw), clean_account_id(dissolve_raw)
        if retain == dissolve:
            raise ValueError(f"Self-merge is not allowed: {retain}")
        if (retain, dissolve) in seen:
            raise ValueError(f"Duplicate merge pair: {retain} ← {dissolve}")
        seen.add((retain, dissolve))
        pairs.append(MergePair(retain, dissolve))
    return pairs


def _finding(number: int, status: str, summary: str, evidence: list[dict] | None = None) -> dict:
    return {"number": number, "name": CHECK_NAMES[number - 1], "status": status,
            "summary": summary, "evidence": evidence or []}


def _months(as_of: date) -> list[str]:
    year, month = as_of.year, as_of.month
    result = []
    for _ in range(4):
        result.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0: month, year = 12, year - 1
    return result


class MergeEngine:
    def __init__(self, source: Source, as_of: date | None = None):
        self.source = source
        self.as_of = as_of or date.today()

    def _account(self, account_id: str) -> dict | None:
        matches = self.source.query("Account", OBJECTS["Account"][1], "id", account_id, 1)
        return matches[0] if matches else None

    def _related(self, object_name: str, account_id: str) -> list[dict]:
        return self.source.related(object_name, account_id)

    def _check(self, number: int, function: Callable[[], dict]) -> dict:
        try:
            return function()
        except (DataSourceError, OSError, KeyError, TypeError, ValueError) as error:
            return _finding(number, "Incomplete", f"Required training data unavailable: {error}")

    def analyze(self, pair: MergePair) -> dict:
        try:
            retained, dissolving = self._account(pair.retain), self._account(pair.dissolve)
        except (DataSourceError, OSError, KeyError) as error:
            return self._incomplete_pair(pair, f"Account source unavailable: {error}")
        if retained is None or dissolving is None:
            missing = [identifier for identifier, record in ((pair.retain, retained), (pair.dissolve, dissolving)) if record is None]
            return {"retain_id": pair.retain, "dissolve_id": pair.dissolve, "retain_name": retained["name"] if retained else "",
                    "dissolve_name": dissolving["name"] if dissolving else "", "verdict": "Not processed",
                    "error": f"Account not found: {', '.join(missing)}", "checks": []}

        def owner_check(number: int, account: dict) -> dict:
            owner_id = account.get("owner_id")
            if not owner_id:
                return _finding(number, "Incomplete", "Account owner is missing")
            owner = self.source.query("User", OBJECTS["User"][1], "id", owner_id, 1)
            if not owner:
                return _finding(number, "Incomplete", f"Owner record not found: {owner_id}")
            shared = retained["owner_id"] == dissolving["owner_id"]
            note = "Shared owner; combine coordination action" if shared else "Owner identified"
            return _finding(number, "Pass", f"{owner[0]['name']} — {note}", owner)

        def related_check(number: int, object_name: str, account: dict,
                          predicate: Callable[[dict], bool] = lambda record: True,
                          label: str | None = None, review: bool = True) -> dict:
            records = [record for record in self._related(object_name, account["id"]) if predicate(record)]
            status = "Review" if records and review else "Pass"
            summary = f"{len(records)} {label or object_name} record(s)" if records else f"No relevant {label or object_name} records"
            return _finding(number, status, summary, records)

        checks: list[dict] = []
        checks.append(self._check(1, lambda: owner_check(1, dissolving)))
        checks.append(self._check(2, lambda: owner_check(2, retained)))
        checks.append(self._check(3, lambda: related_check(3, "Contract", dissolving,
                      lambda record: record["status"] in {"Active", "Activated"}, "active contract")))
        checks.append(self._check(4, lambda: related_check(4, "Opportunity", dissolving,
                      lambda record: record["stage"] == "Closed Won" or record["stage"] not in {"Closed Lost", "Not Qualified", "Closed Won"},
                      "open or Closed Won opportunity")))

        def go_live() -> dict:
            licenses = self._related("License", dissolving["id"])
            dates = [record for record in licenses if record.get("go_live_date")]
            if dissolving.get("go_live_date"):
                dates.insert(0, {"account_id": dissolving["id"], "go_live_date": dissolving["go_live_date"]})
            return _finding(5, "Review" if dates else "Pass", f"{len(dates)} populated go-live date(s)" if dates else "No go-live date", dates)
        checks.append(self._check(5, go_live))

        practice_id = dissolving.get("practice_id", "")
        checks.append(_finding(6, "Review" if practice_id else "Pass",
                               f"Practice ID: {practice_id}" if practice_id else "No Practice ID", [{"practice_id": practice_id}] if practice_id else []))
        checks.append(self._check(7, lambda: related_check(7, "Case", dissolving,
                      lambda record: record["status"] in {"Open", "Pending", "On Hold"}, "open case")))
        checks.append(self._check(8, lambda: related_check(8, "Archive", dissolving)))
        checks.append(self._check(9, lambda: related_check(9, "Archive", retained)))

        def archived_parent() -> dict:
            parent_id = dissolving.get("parent_id", "")
            if not parent_id:
                return _finding(10, "Pass", "No parent Account relationship")
            parent = self._account(parent_id)
            if parent is None:
                return _finding(10, "Incomplete", f"Parent Account not found: {parent_id}")
            archived = parent.get("account_type") == "Archived"
            return _finding(10, "Review" if archived else "Pass",
                            "Archived parent Account" if archived else "Parent Account is not Archived", [parent])
        checks.append(self._check(10, archived_parent))
        checks.append(self._check(11, lambda: related_check(11, "KeyFeature", dissolving)))

        def product_usage() -> dict:
            products = self._related("AccountProduct", dissolving["id"])
            if not products:
                return _finding(12, "Pass", "No Account Product records")
            usage = self._related("ProductUsage", dissolving["id"])
            months = _months(self.as_of)
            categories = []
            incomplete = False
            for product in products:
                matching = [row for row in usage if row["product"] == product["product"] and row["month"] in months]
                by_month = {row["month"]: row for row in matching}
                if len(by_month) < 4:
                    category = "Usage not confirmed"; incomplete = True
                elif all(int(by_month[month]["usage_count"]) == 0 for month in months):
                    category = "No recorded usage"
                else:
                    category = "Usage found"
                categories.append({"product": product["product"], "category": category, "months": matching})
            return _finding(12, "Incomplete" if incomplete else "Review",
                            "; ".join(f"{item['product']}: {item['category']}" for item in categories), categories)
        checks.append(self._check(12, product_usage))
        checks.append(self._check(13, lambda: related_check(13, "Location", dissolving, review=False)))
        checks.append(self._check(14, lambda: related_check(14, "License", dissolving)))
        account_type = dissolving.get("account_type", "")
        checks.append(_finding(15, "Escalate" if account_type in ESCALATION_TYPES else "Pass",
                               f"Dissolving Account Type: {account_type or '<blank>'}"))

        statuses = {check["status"] for check in checks}
        verdict = "Escalate" if "Escalate" in statuses else (
            "Manual Review" if statuses & {"Review", "Incomplete"} else "Ready to Merge")
        return {"retain_id": pair.retain, "dissolve_id": pair.dissolve,
                "retain_name": retained["name"], "dissolve_name": dissolving["name"],
                "verdict": verdict, "error": "", "checks": checks}

    def _incomplete_pair(self, pair: MergePair, message: str) -> dict:
        return {"retain_id": pair.retain, "dissolve_id": pair.dissolve,
                "retain_name": "", "dissolve_name": "", "verdict": "Manual Review", "error": message,
                "checks": [_finding(index, "Incomplete", message) for index in range(1, 16)]}

    def analyze_batch(self, pairs: list[MergePair], progress: Callable[[int, int, dict], None] | None = None,
                      should_stop: Callable[[], bool] | None = None) -> list[dict]:
        results = []
        stopped = False
        for index, pair in enumerate(pairs, 1):
            if should_stop and should_stop(): stopped = True
            if stopped:
                result = {"retain_id": pair.retain, "dissolve_id": pair.dissolve,
                          "retain_name": "", "dissolve_name": "", "verdict": "Not processed",
                          "error": "Stopped by user", "checks": []}
            else:
                result = self.analyze(pair)
            results.append(result)
            if progress: progress(index, len(pairs), result)
        return results
