"""Local parent/child eligibility analysis for fictional Accounts."""

from __future__ import annotations

from datetime import date
from typing import Callable

from backend.data.schema import OBJECTS
from backend.data.sources import DataSourceError, Source
from backend.engines.merge import MergeEngine, MergePair, clean_account_id, parse_pairs


EXCLUSION_RULES = [
    "PM-system mismatch", "Private Equity/Platform", "Buying Power", "Affiliation Safe ID mismatch",
    "CCPN mismatch", "Data-hosting mismatch", "Corporate Owner/Unified mismatch",
    "Child Type Archived", "Child Type Implementation", "Child Type Live",
    "Child Type Permanently Closed", "Parent Type Archived", "Parent Type Permanently Closed",
    "Other/Accountable Care Organization",
]
HOLD_RULES = [
    "PM system TBD", "Hospital or Health System", "Prospect without active Opportunity",
    "Relevant Cases", "Quotes", "Missing direct-parent relationship", "Incomplete information",
]
INACTIVE_OPPORTUNITY_STAGES = {"Not Qualified", "Closed Lost", "Closed Won"}
OPEN_CASE_STATUSES = {"Open", "Pending", "On Hold"}


def _reason(rule: str, kind: str, explanation: str, evidence: list[dict] | None = None) -> dict:
    return {"rule": rule, "kind": kind, "explanation": explanation, "evidence": evidence or []}


def _populated_mismatch(left: str, right: str) -> bool:
    return bool(left and right and left.casefold().strip() != right.casefold().strip())


class LocationAnalyzer:
    def __init__(self, source: Source, as_of: date | None = None):
        self.source = source
        self.merge_engine = MergeEngine(source, as_of)

    def _account(self, account_id: str) -> dict | None:
        records = self.source.query("Account", OBJECTS["Account"][1], "id", account_id, 1)
        return records[0] if records else None

    def resolve_children(self, mode: str, parent_id: str, child_ids: list[str] | None = None) -> tuple[str, list[str]]:
        parent_id = clean_account_id(parent_id)
        if mode == "manual":
            if not child_ids:
                raise ValueError("Enter at least one child Account ID")
            pairs = parse_pairs("one_to_many", [parent_id], child_ids)
            return parent_id, [pair.dissolve for pair in pairs]
        if mode != "hierarchy":
            raise ValueError("Choose Salesforce hierarchy or parent and children")
        if self._account(parent_id) is None:
            raise ValueError(f"Parent Account not found: {parent_id}")
        children: list[str] = []
        offset = 0
        while True:
            page = self.source.query("Account", ["id"], "parent_id", parent_id, 1000, offset)
            children.extend(record["id"] for record in page)
            if len(page) < 1000: break
            offset += len(page)
        return parent_id, children

    def analyze(self, parent_id: str, child_id: str) -> dict:
        parent_id, child_id = clean_account_id(parent_id), clean_account_id(child_id)
        if parent_id == child_id:
            raise ValueError("Parent and child Account IDs must differ")
        try:
            parent, child = self._account(parent_id), self._account(child_id)
        except (DataSourceError, OSError, KeyError) as error:
            return self._unprocessed(parent_id, child_id, f"Account source unavailable: {error}")
        if not parent or not child:
            missing = [identifier for identifier, record in ((parent_id, parent), (child_id, child)) if record is None]
            return self._unprocessed(parent_id, child_id, f"Account not found: {', '.join(missing)}")

        direct = child.get("parent_id", "") == parent_id
        relationship_type = ("Linked direct child" if direct else
                             "Unlinked" if not child.get("parent_id") else "Linked to a different parent")
        exclusions: list[dict] = []
        holds: list[dict] = []
        missing: list[str] = []

        def exclude(rule: str, explanation: str, evidence: list[dict] | None = None) -> None:
            exclusions.append(_reason(rule, "Exclusion", explanation, evidence))

        def hold(rule: str, explanation: str, evidence: list[dict] | None = None) -> None:
            holds.append(_reason(rule, "Hold", explanation, evidence))

        if direct and _populated_mismatch(parent.get("pm_system", ""), child.get("pm_system", "")) and "TBD" not in child.get("pm_system", "").upper():
            exclude(EXCLUSION_RULES[0], "Child and direct parent have different confirmed PM systems")
        classification = " ".join(child.get(field, "") for field in
                                  ("organization_type", "organization_subtype", "ownership_classification")).casefold()
        if "private equity" in classification or "platform" in classification:
            exclude(EXCLUSION_RULES[1], "Child is classified as Private Equity or Platform")
        if child.get("buying_power", "").casefold() in {"yes", "true", "confirmed"}:
            exclude(EXCLUSION_RULES[2], "Child has confirmed Buying Power")
        for rule, field in ((EXCLUSION_RULES[3], "affiliation_safe_id"),
                            (EXCLUSION_RULES[4], "ccpn"), (EXCLUSION_RULES[5], "data_hosting")):
            if _populated_mismatch(parent.get(field, ""), child.get(field, "")):
                exclude(rule, f"Parent and child {field.replace('_', ' ')} values differ")
        if _populated_mismatch(parent.get("corporate_owner", ""), child.get("corporate_owner", "")):
            exclude(EXCLUSION_RULES[6], "Specified Corporate Owner/Unified values differ")
        for account_type, rule in (("Archived", EXCLUSION_RULES[7]),
                                   ("Implementation", EXCLUSION_RULES[8]),
                                   ("Live", EXCLUSION_RULES[9]),
                                   ("Permanently Closed", EXCLUSION_RULES[10])):
            if child.get("account_type") == account_type:
                exclude(rule, f"Child Account Type is {account_type}")
        for account_type, rule in (("Archived", EXCLUSION_RULES[11]),
                                   ("Permanently Closed", EXCLUSION_RULES[12])):
            if parent.get("account_type") == account_type:
                exclude(rule, f"Parent Account Type is {account_type}")
        if ("accountable care organization" in classification or
                child.get("organization_type", "").casefold() == "other"):
            exclude(EXCLUSION_RULES[13], "Child is classified as Other or Accountable Care Organization")

        pm = child.get("pm_system", "")
        if "TBD" in pm.upper():
            hold(HOLD_RULES[0], "Child PM system is marked TBD")
        if any(term in classification for term in ("hospital", "health system")):
            hold(HOLD_RULES[1], "Child is classified as Hospital or Health System")
        if not direct:
            hold(HOLD_RULES[5], f"Selected parent is not the direct ParentId ({relationship_type})")
        for field in ("pm_system", "organization_type", "account_type"):
            if not child.get(field): missing.append(f"child.{field}")
        if not parent.get("account_type"): missing.append("parent.account_type")
        if missing:
            hold(HOLD_RULES[6], "Required classification information is missing")

        evidence: dict[str, list[dict]] = {}
        for object_name in ("Opportunity", "Case", "Quote"):
            try:
                evidence[object_name] = self.source.related(object_name, child_id)
            except (DataSourceError, OSError, KeyError) as error:
                evidence[object_name] = []
                missing.append(f"{object_name}: {error}")
                hold(HOLD_RULES[6], f"{object_name} records unavailable")
        opportunities = evidence["Opportunity"]
        active = [record for record in opportunities if record.get("stage") not in INACTIVE_OPPORTUNITY_STAGES]
        if child.get("account_type") == "Prospect" and not active and not any(value.startswith("Opportunity:") for value in missing):
            hold(HOLD_RULES[2], "Prospect child has no active Opportunity; Not Qualified does not count")
        relevant_cases = [record for record in evidence["Case"] if record.get("status") in OPEN_CASE_STATUSES]
        if relevant_cases:
            hold(HOLD_RULES[3], f"{len(relevant_cases)} relevant Case(s)", relevant_cases)
        if evidence["Quote"]:
            hold(HOLD_RULES[4], f"{len(evidence['Quote'])} Quote(s)", evidence["Quote"])

        status = "Excluded" if exclusions else "Hold - Review" if holds else "Eligible"
        merge = self.merge_engine.analyze(MergePair(parent_id, child_id)) if status == "Eligible" else None
        return {
            "parent_id": parent_id, "parent_name": parent.get("name", ""),
            "child_id": child_id, "child_name": child.get("name", ""),
            "relationship_type": relationship_type, "eligibility": status,
            "reasons": exclusions + holds, "missing_data": missing,
            "completeness": "Incomplete" if missing else "Complete",
            "opportunity_count": len(opportunities), "active_opportunity_count": len(active),
            "case_count": len(evidence["Case"]), "quote_count": len(evidence["Quote"]),
            "opportunities": opportunities, "cases": evidence["Case"], "quotes": evidence["Quote"],
            "parent": parent, "child": child, "merge_checklist": merge, "error": "",
        }

    @staticmethod
    def _unprocessed(parent_id: str, child_id: str, message: str) -> dict:
        return {"parent_id": parent_id, "parent_name": "", "child_id": child_id, "child_name": "",
                "relationship_type": "Unknown", "eligibility": "Not processed", "reasons": [],
                "missing_data": [], "completeness": "Incomplete", "opportunity_count": 0,
                "active_opportunity_count": 0, "case_count": 0, "quote_count": 0,
                "opportunities": [], "cases": [], "quotes": [], "parent": {}, "child": {},
                "merge_checklist": None, "error": message}

    def analyze_batch(self, parent_id: str, child_ids: list[str],
                      progress: Callable[[int, int, dict], None] | None = None,
                      should_stop: Callable[[], bool] | None = None) -> list[dict]:
        results = []
        stopped = False
        for index, child_id in enumerate(child_ids, 1):
            if should_stop and should_stop(): stopped = True
            result = (self._unprocessed(parent_id, child_id, "Stopped by user") if stopped
                      else self.analyze(parent_id, child_id))
            results.append(result)
            if progress: progress(index, len(child_ids), result)
        return results
