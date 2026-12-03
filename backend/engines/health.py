"""Offline Account quality checks and selection rules."""

from __future__ import annotations

import calendar
import json
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

from backend.data.schema import OBJECTS
from backend.data.sources import DataSourceError, Source

CHECKS = ["Account Name formatting", "All Specialties", "Primary Specialty",
          "Phreesia Specialty Segment", "Billing Street", "Billing City", "Billing State",
          "Website", "Phone", "Prospect without Opportunity", "Organization Type",
          "Organization Sub-Type", "Ownership Classification", "Reported NPI Number"]
EXCLUDED_RECORD_TYPES = {"Archived", "Third Party", "Vendor"}
OPEN_STAGES = {"Open", "Prospecting", "Qualification", "Proposal", "Negotiation"}
FILTER_CONDITIONS = {"equals", "not equals", "contains", "not contains", "starts with",
                     "is blank", "is not blank"}


def _month_start(value: date, offset: int) -> date:
    month = value.year * 12 + value.month - 1 + offset
    return date(month // 12, month % 12 + 1, 1)


def date_window(preset: str, today: date, custom_start: str = "", custom_end: str = "",
                previous_end: str = "") -> tuple[date, date]:
    if preset == "last_week":
        start = today - timedelta(days=today.weekday() + 7)
        end = start + timedelta(days=6)
    elif preset == "last_month":
        start = _month_start(today, -1)
        end = _month_start(today, 0) - timedelta(days=1)
    elif preset == "last_3_months":
        start = _month_start(today, -3)
        end = _month_start(today, 0) - timedelta(days=1)
    elif preset == "custom":
        start, end = date.fromisoformat(custom_start), date.fromisoformat(custom_end)
    elif preset == "since_previous":
        if not previous_end:
            raise ValueError("No previous completed Health Check run exists")
        start, end = date.fromisoformat(previous_end) + timedelta(days=1), today
    else:
        raise ValueError("Unknown date preset")
    if start > end:
        raise ValueError("Start date must be on or before end date")
    return start, end


def _filter_matches(account: dict, item: dict) -> bool:
    field, condition = item.get("field"), item.get("condition")
    if field not in OBJECTS["Account"][1] or condition not in FILTER_CONDITIONS:
        raise ValueError("Unknown Health Check filter field or condition")
    actual = str(account.get(field, "")).strip().casefold()
    expected = str(item.get("value", "")).strip().casefold()
    return {"equals": lambda: actual == expected,
            "not equals": lambda: actual != expected,
            "contains": lambda: expected in actual,
            "not contains": lambda: expected not in actual,
            "starts with": lambda: actual.startswith(expected),
            "is blank": lambda: not actual,
            "is not blank": lambda: bool(actual)}[condition]()


def filters_match(account: dict, filters: list[dict]) -> bool:
    if len(filters) > 8:
        raise ValueError("Use up to eight additional filters")
    if not filters:
        return True
    groups: list[list[bool]] = [[]]
    for index, item in enumerate(filters):
        operator = str(item.get("operator", "AND")).upper()
        if operator not in {"AND", "OR"}:
            raise ValueError("Filter operator must be AND or OR")
        if index and operator == "OR":
            groups.append([])
        groups[-1].append(_filter_matches(account, item))
    return any(all(group) for group in groups)


class HealthCheck:
    def __init__(self, source: Source, registry_path: Path, today: date | None = None):
        self.source = source
        self.registry_path = Path(registry_path)
        self.today = today or date.today()
        self._npi_cache: dict[str, dict | None] = {}

    def _registry(self) -> dict:
        if not self.registry_path.is_file():
            raise DataSourceError("Fictional NPI registry is unavailable")
        try:
            return json.loads(self.registry_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise DataSourceError(f"Fictional NPI registry cannot be read: {error}") from error

    def _all(self, object_name: str, fields: list[str]) -> list[dict]:
        records = []
        offset = 0
        while True:
            page = self.source.query(object_name, fields, limit=1000, offset=offset)
            records.extend(page)
            if len(page) < 1000:
                return records
            offset += len(page)

    def _eligible(self, accounts: list[dict], start: date, end: date, filters: list[dict]) -> list[dict]:
        users = {item["id"]: item for item in self._all("User", OBJECTS["User"][1])}
        types = {item["id"]: item for item in self._all("RecordType", OBJECTS["RecordType"][1])}
        if not users or not types:
            raise DataSourceError("Mandatory exclusion data is unavailable")
        eligible = []
        for account in accounts:
            try:
                created = date.fromisoformat(account["created_date"])
            except (ValueError, KeyError) as error:
                raise DataSourceError(f"Created Date unavailable for Account {account['id']}") from error
            if not (start <= created <= end and filters_match(account, filters)):
                continue
            owner = users.get(account.get("owner_id"))
            record_type = types.get(account.get("record_type_id"))
            if not owner or not record_type:
                raise DataSourceError(f"Mandatory exclusion data unavailable for Account {account['id']}")
            if (account["account_type"].casefold() == "test" or "test account" in account["name"].casefold()
                    or owner.get("role", "").casefold() == "system admin"
                    or record_type["name"] in EXCLUDED_RECORD_TYPES):
                continue
            eligible.append(account)
        return eligible

    @staticmethod
    def _outcome(name: str, status: str, evidence: str) -> dict:
        return {"name": name, "status": status, "evidence": evidence}

    def _check(self, account: dict, accounts_by_id: dict[str, dict], registry: dict) -> tuple[list[dict], str]:
        results = []
        def field(index: int, key: str, valid: Callable[[str], bool] | None = None):
            value = str(account.get(key, "")).strip()
            good = bool(value) and (valid(value) if valid else True)
            results.append(self._outcome(CHECKS[index], "Pass" if good else "Flagged", f"{key}: {value or '(blank)'}"))

        field(0, "name", lambda v: len(v) >= 3 and v == v.strip() and "  " not in v and not v.isupper())
        field(1, "all_specialties")
        field(2, "primary_specialty", lambda v: v.casefold() in
              {part.strip().casefold() for part in re.split(r"[,;]", account.get("all_specialties", ""))})
        field(3, "specialty_segment")
        field(4, "billing_street")
        field(5, "billing_city")
        field(6, "billing_state", lambda v: bool(re.fullmatch(r"[A-Z]{2}", v)))
        field(7, "website", lambda v: bool(urlparse(v if "://" in v else "https://" + v).hostname and
                                            "." in (urlparse(v if "://" in v else "https://" + v).hostname or "")))
        field(8, "phone", lambda v: len(re.sub(r"\D", "", v)) >= 10)
        try:
            opportunities = self.source.related("Opportunity", account["id"])
            open_count = sum(item.get("stage") in OPEN_STAGES for item in opportunities)
            prospect_status = "Flagged" if account.get("account_type") == "Prospect" and not opportunities else "Pass"
            signoff = "Needs owner sign-off before editing" if account.get("account_type") == "Live" or (account.get("account_type") == "Prospect" and open_count) else "No"
            evidence = f"Account Type: {account.get('account_type')}; Opportunities: {len(opportunities)}; open: {open_count}"
        except (DataSourceError, OSError, KeyError) as error:
            prospect_status = "Not checked" if account.get("account_type") == "Prospect" else "Pass"
            signoff = "Needs owner sign-off before editing" if account.get("account_type") == "Live" else "Unknown"
            evidence = f"Opportunity information unavailable: {error}"
        results.append(self._outcome(CHECKS[9], prospect_status, evidence))
        field(10, "organization_type")
        field(11, "organization_subtype")
        parent_id = account.get("parent_id", "")
        ownership = account.get("ownership_classification", "").strip()
        parent = accounts_by_id.get(parent_id) if parent_id else None
        if parent_id and not parent:
            status, evidence = "Not checked", f"Direct ParentId {parent_id} unavailable"
        elif not ownership:
            status, evidence = "Flagged", "Ownership Classification is blank"
        elif parent_id and ownership.casefold() in {"independent", "standalone"}:
            status, evidence = "Flagged", f"Direct ParentId {parent_id} conflicts with {ownership}"
        elif not parent_id and ownership.casefold() in {"subsidiary", "child", "location"}:
            status, evidence = "Flagged", f"{ownership} has no direct ParentId"
        else:
            status, evidence = "Pass", f"Ownership: {ownership}; direct ParentId: {parent_id or '(none)'}"
        results.append(self._outcome(CHECKS[12], status, evidence))
        npi = account.get("reported_npi", "").strip()
        if not npi:
            status, evidence = "Flagged", "Reported NPI Number is blank"
        else:
            if npi not in self._npi_cache:
                self._npi_cache[npi] = registry.get(npi)
            entry = self._npi_cache[npi]
            if entry is None or entry.get("status") == "unavailable":
                status, evidence = "Not checked", f"Fictional registry lookup unavailable for {npi}"
            elif entry.get("account_id") == account["id"] and entry.get("name", "").casefold() == account["name"].casefold():
                status, evidence = "Pass", f"Fictional registry organization and Account ID match {npi}"
            else:
                status, evidence = "Flagged", f"Fictional registry organization conflicts for {npi}"
        results.append(self._outcome(CHECKS[13], status, evidence))
        return results, signoff

    def run(self, request: dict, previous_end: str = "", progress: Callable[[int, int, dict], None] | None = None,
            should_stop: Callable[[], bool] | None = None) -> dict:
        start, end = date_window(request.get("preset", ""), self.today, request.get("start", ""),
                                 request.get("end", ""), previous_end)
        filters = request.get("filters", [])
        if not isinstance(filters, list) or len(filters) > 8:
            raise ValueError("Use up to eight additional filters")
        threshold = int(request.get("creatorThreshold", 25))
        if threshold < 1:
            raise ValueError("Creator threshold must be positive")
        accounts = self._all("Account", OBJECTS["Account"][1])
        eligible = self._eligible(accounts, start, end, filters)
        registry = self._registry()
        by_id = {item["id"]: item for item in accounts}
        creators = Counter(item["created_by_id"] for item in eligible)
        results = []
        for index, account in enumerate(eligible, 1):
            if should_stop and should_stop():
                break
            checks, signoff = self._check(account, by_id, registry)
            result = {"account": account, "checks": checks, "signoff": signoff,
                      "flagged": any(item["status"] == "Flagged" for item in checks),
                      "fully_checked": all(item["status"] != "Not checked" for item in checks)}
            results.append(result)
            if progress:
                progress(index, len(eligible), result)
        ranked = [{"name": name, "count": sum(any(check["name"] == name and check["status"] == "Flagged"
                                                   for check in item["checks"]) for item in results)} for name in CHECKS]
        ranked.sort(key=lambda item: (-item["count"], CHECKS.index(item["name"])))
        return {"start": start.isoformat(), "end": end.isoformat(), "completed": len(results) == len(eligible),
                "creator_threshold": threshold,
                "summary": {"pulled": len(results), "eligible": len(eligible),
                            "flagged": sum(item["flagged"] for item in results),
                            "fully_checked_without_flags": sum(item["fully_checked"] and not item["flagged"] for item in results),
                            "not_fully_checked": sum(not item["fully_checked"] for item in results),
                            "owner_signoff": sum(item["signoff"] == "Needs owner sign-off before editing" for item in results)},
                "creator_volume": [{"creator_id": creator, "count": count, "highlight": count >= threshold}
                                   for creator, count in creators.most_common()],
                "chart": ranked, "accounts": results}
