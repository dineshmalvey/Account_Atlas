"""Conservative, explainable duplicate matching for local training Accounts."""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from typing import Callable
from urllib.parse import urlparse

from rapidfuzz.fuzz import ratio


MATCH_FIELDS = ["id", "name", "billing_street", "billing_city", "billing_state",
                "billing_zip", "website", "phone", "email", "reported_npi"]
DEFAULT_FIELDS = ["name", "billing_street", "billing_city", "billing_state", "billing_zip", "website"]
GENERIC_WORDS = {"health", "healthcare", "medical", "center", "centre", "care", "clinic",
                 "practice", "group", "the", "of", "and", "example", "training",
                 "cardiology", "dermatology", "pediatrics", "orthopedics", "neurology"}
STREET_TYPES = {"st": "street", "street": "street", "rd": "road", "road": "road",
                "ave": "avenue", "avenue": "avenue", "blvd": "boulevard", "boulevard": "boulevard",
                "wy": "way", "way": "way", "dr": "drive", "drive": "drive", "ln": "lane", "lane": "lane"}
STATE_NAMES = {"california": "ca", "new york": "ny", "texas": "tx", "washington": "wa", "florida": "fl"}


def _plain(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).casefold()
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", text).strip()


def normalize_name(value: object) -> str:
    text = _plain(value).replace("&", " and ")
    text = re.sub(r"\b(formerly known as|fka|old|new)\b", " ", text)
    text = re.split(r"\b(?:aka|also known as)\b", text)[0]
    text = re.sub(r"\bvendor\s*\d+\b", " ", text)
    text = re.sub(r"\b(?:m\.?d\.?|d\.?o\.?|dpm|dds|dmd|pa-c|pa)\b", " ", text)
    text = text.replace("ob/gyn", "obgyn")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def name_acronym(value: object) -> str:
    return "".join(token if token.isdigit() else token[0] for token in normalize_name(value).split())


def distinctive_tokens(value: object) -> set[str]:
    return {token for token in normalize_name(value).split() if token not in GENERIC_WORDS and len(token) > 1}


def normalize_street(value: object) -> tuple[str, str, str]:
    text = _plain(value)
    text = re.sub(r"[.,#]", " ", text)
    suite = ""
    suite_match = re.search(r"\b(?:suite|ste|unit|apt|floor|fl)\s*([a-z0-9-]+)", text)
    if suite_match:
        suite = suite_match.group(1)
        text = text[:suite_match.start()].strip()
    tokens = [STREET_TYPES.get(token, token) for token in text.split()]
    number = tokens[0] if tokens and tokens[0].isdigit() else ""
    street = " ".join(tokens[1:] if number else tokens)
    return number, street, suite


def normalize_zip(value: object) -> str:
    match = re.search(r"\b\d{5}\b", str(value or ""))
    return match.group(0) if match else ""


def normalize_state(value: object) -> str:
    text = _plain(value).replace(".", "")
    return STATE_NAMES.get(text, text)


def root_domain(value: object) -> str:
    text = _plain(value)
    if not text:
        return ""
    host = urlparse(text if "://" in text else "https://" + text).hostname or ""
    host = host.removeprefix("www.")
    labels = host.split(".")
    return ".".join(labels[-2:]) if len(labels) >= 2 else host


def email_domain(value: object) -> str:
    text = _plain(value)
    return root_domain(text.split("@", 1)[1]) if "@" in text else ""


def normalize_phone(value: object) -> str:
    return re.sub(r"\D", "", str(value or ""))[-10:]


def _similarity(left: str, right: str) -> int | None:
    return round(ratio(left, right)) if left and right else None


def _agreement(left: str, right: str) -> int | None:
    return (100 if left == right else 0) if left and right else None


@dataclass
class CandidateIndex:
    records: list[dict]

    def __post_init__(self) -> None:
        self.keys: dict[tuple[str, str], set[int]] = defaultdict(set)
        for index, record in enumerate(self.records):
            for kind, value in self._keys(record):
                self.keys[(kind, value)].add(index)

    @staticmethod
    def _keys(record: dict) -> list[tuple[str, str]]:
        name = normalize_name(record.get("name"))
        number, street, _ = normalize_street(record.get("billing_street"))
        values = [("name", token) for token in distinctive_tokens(name)]
        values.append(("acronym", name_acronym(name)))
        if name and " " not in name: values.append(("acronym", name))
        values.append(("domain", root_domain(record.get("website"))))
        values.append(("email", email_domain(record.get("email"))))
        values.append(("zip", normalize_zip(record.get("billing_zip"))))
        values.append(("city", _plain(record.get("billing_city"))))
        values.append(("state", normalize_state(record.get("billing_state"))))
        values.append(("street", f"{number} {street}".strip()))
        values.append(("phone", normalize_phone(record.get("phone"))))
        return [(kind, value) for kind, value in values if value]

    def candidates(self, record: dict, self_index: int | None = None) -> list[int]:
        weights = {"name": 7, "acronym": 6, "street": 6, "domain": 5,
                   "email": 3, "zip": 2, "city": 1, "state": 1, "phone": 1}
        score: dict[int, int] = defaultdict(int)
        keys = self._keys(record)
        primary = [(kind, value) for kind, value in keys if kind not in {"city", "state"}]
        for kind, value in primary:
            for index in self.keys.get((kind, value), ()):
                if index == self_index:
                    continue
                if record.get("id") and record.get("id") == self.records[index].get("id"):
                    continue
                score[index] += weights[kind]
        if not score:
            for kind, value in keys:
                if kind not in {"city", "state"}: continue
                for index in self.keys.get((kind, value), ()):
                    if index == self_index: continue
                    if record.get("id") and record.get("id") == self.records[index].get("id"): continue
                    score[index] += weights[kind]
        return sorted(score, key=lambda index: (-score[index], index))


def compare_pair(left: dict, right: dict, selected_fields: list[str] | None = None,
                 mode: str = "detailed") -> dict:
    """Apply hard conflicts before any score, path, or optional learned adjustment."""
    selected_fields = selected_fields or DEFAULT_FIELDS
    left_name, right_name = normalize_name(left.get("name")), normalize_name(right.get("name"))
    acronym_match = bool(left_name and right_name and
                         (name_acronym(left_name) == right_name.replace(" ", "") or
                          name_acronym(right_name) == left_name.replace(" ", "")))
    name_score = _similarity(left_name, right_name)
    if acronym_match: name_score = max(name_score or 0, 75)
    left_number, left_street, left_suite = normalize_street(left.get("billing_street"))
    right_number, right_street, right_suite = normalize_street(right.get("billing_street"))
    street_score = _similarity(left_street, right_street)
    if left_number and right_number and left_number != right_number: street_score = 0
    city_left, city_right = _plain(left.get("billing_city")), _plain(right.get("billing_city"))
    state_left, state_right = normalize_state(left.get("billing_state")), normalize_state(right.get("billing_state"))
    zip_left, zip_right = normalize_zip(left.get("billing_zip")), normalize_zip(right.get("billing_zip"))
    domain_left, domain_right = root_domain(left.get("website")), root_domain(right.get("website"))
    email_left, email_right = email_domain(left.get("email")), email_domain(right.get("email"))
    phone_left, phone_right = normalize_phone(left.get("phone")), normalize_phone(right.get("phone"))
    conflicts = []
    for label, first, second in (("State", state_left, state_right), ("City", city_left, city_right),
                                 ("Five-digit ZIP", zip_left, zip_right),
                                 ("Website root domain", domain_left, domain_right)):
        if first and second and first != second: conflicts.append(f"{label} conflicts: {first} vs {second}")
    if left_number and right_number and left_number != right_number:
        conflicts.append(f"Street/building number conflicts: {left_number} vs {right_number}")
    if left_street and right_street and (street_score or 0) < 75:
        conflicts.append(f"Physical street conflicts: {left_street} vs {right_street}")
    suite_conflict = bool(left_suite and right_suite and left_suite != right_suite)
    specialty_conflict = bool(left.get("primary_specialty") and right.get("primary_specialty") and
                              _plain(left["primary_specialty"]) != _plain(right["primary_specialty"]))
    components = {"street": (street_score, 50), "city": (_similarity(city_left, city_right), 20),
                  "zip": (_agreement(zip_left, zip_right), 20), "state": (_agreement(state_left, state_right), 10)}
    present = [(score, weight) for score, weight in components.values() if score is not None]
    address_score = round(sum(score * weight for score, weight in present) / sum(weight for _, weight in present)) if present else None
    scores = {
        "name": name_score, "street": street_score, "city": _similarity(city_left, city_right),
        "state": _agreement(state_left, state_right), "zip": _agreement(zip_left, zip_right),
        "website": _agreement(domain_left, domain_right), "email_domain": _agreement(email_left, email_right),
        "phone": _agreement(phone_left, phone_right), "address": address_score,
    }
    active = set(selected_fields)
    use_name = "name" in active
    use_location = {"billing_street", "billing_zip", "billing_state"} <= active
    use_website = "website" in active
    use_email = "email" in active
    use_phone = "phone" in active
    path_name_score = name_score if use_name else None
    path_address_score = address_score if use_location else None
    same_location = bool(use_location and left_number and right_number and left_number == right_number and
                         street_score is not None and street_score >= 90 and
                         zip_left and zip_left == zip_right and state_left and state_left == state_right)
    strong_name = (path_name_score or 0) >= 82
    paths = []
    if strong_name and same_location: paths.append("Near-identical name and same location")
    if same_location and (path_name_score or 0) >= 55: paths.append("Exact street/city/ZIP with name support")
    if (path_name_score or 0) >= 90 and zip_left and zip_left == zip_right and (path_address_score or 0) >= 70:
        paths.append("Near-exact name and ZIP with address support")
    if strong_name and (path_address_score or 0) >= 70: paths.append("Name plus address")
    if (path_address_score or 0) >= 85 and use_website and domain_left and domain_left == domain_right: paths.append("Address plus website")
    if strong_name and use_website and domain_left and domain_left == domain_right: paths.append("Name plus website")
    if strong_name and use_website and use_phone and domain_left and domain_left == domain_right and phone_left and phone_left == phone_right:
        paths.append("Name plus domain plus phone")
    if strong_name and use_email and email_left and email_left == email_right: paths.append("Name plus contact evidence")
    if strong_name and use_phone and phone_left and phone_left == phone_right and same_location:
        paths.append("Name plus phone with strong location support")
    if (path_name_score or 0) >= 93 and not same_location and not any((left_number, right_number)):
        paths.append("Conservative name-only matching")
    if same_location: paths.append("Location perfect-address matching")
    if same_location and use_phone and phone_left and phone_left == phone_right: paths.append("Location address-plus-phone matching")
    if use_phone and phone_left and phone_left == phone_right and (path_address_score or 0) >= 80:
        paths.append("Location phone-plus-address matching")
    if use_website and domain_left and domain_left == domain_right and (path_address_score or 0) >= 80:
        paths.append("Location address-plus-website matching")
    scores["matching_path"] = min(100, 45 + len(paths) * 7) if paths else 0

    basic_mismatch = []
    basic_missing = []
    if mode == "basic":
        for field in selected_fields:
            if field not in MATCH_FIELDS:
                continue
            normalizer = (normalize_name if field == "name" else
                          lambda value: " ".join(normalize_street(value)[:2]) if field == "billing_street" else
                          normalize_zip if field == "billing_zip" else
                          normalize_state if field == "billing_state" else
                          root_domain if field == "website" else
                          normalize_phone if field == "phone" else
                          email_domain if field == "email" else _plain)
            first, second = normalizer(left.get(field)), normalizer(right.get(field))
            if not first or not second: basic_missing.append(field)
            if first and second and first != second: basic_mismatch.append(field)

    if conflicts:
        confidence = "No Match"
        explanation = "Hard contradiction: " + "; ".join(conflicts)
    elif basic_mismatch:
        confidence = "No Match"
        explanation = "Selected exact fields differ: " + ", ".join(basic_mismatch)
    elif basic_missing:
        confidence = "No Match"
        explanation = "Selected exact fields lack comparable values: " + ", ".join(basic_missing)
    elif (same_location and strong_name and not (suite_conflict or specialty_conflict or acronym_match)
          and city_left and city_right and use_website and domain_left and domain_right):
        confidence = "High"
        explanation = "Distinctive name and physical location agree with complete supporting evidence."
    elif paths and ((path_name_score or 0) >= 70 or same_location):
        confidence = "Medium / Review needed"
        explanation = "Plausible identity evidence needs human review."
    else:
        confidence = "No Match"
        explanation = "Evidence is too weak or incomplete to support a duplicate."
    if suite_conflict and confidence != "No Match":
        confidence = "Medium / Review needed"
        explanation = "Same building but different suites require review."
    if specialty_conflict and confidence != "No Match":
        confidence = "Medium / Review needed"
        explanation = "Primary specialties conflict and require review."
    if acronym_match and confidence != "No Match":
        confidence = "Medium / Review needed"
        explanation = "Acronym match requires identity confirmation."
    weighted = []
    if use_name and name_score is not None: weighted.append((name_score, 45))
    if use_location and address_score is not None: weighted.append((address_score, 40))
    if use_website and scores["website"] is not None: weighted.append((scores["website"], 10))
    if use_phone and scores["phone"] is not None: weighted.append((scores["phone"], 5))
    overall = round(sum(score * weight for score, weight in weighted) / sum(weight for _, weight in weighted)) if weighted else 0
    return {"confidence": confidence, "score": overall, "scores": scores,
            "hard_conflicts": conflicts, "matching_paths": paths, "matching_path": paths[0] if paths else "",
            "explanation": explanation, "suite_conflict": suite_conflict,
            "specialty_conflict": specialty_conflict, "acronym_match": acronym_match}


class MatcherEngine:
    def __init__(self, reference_records: list[dict]):
        self.reference_records = reference_records
        self.index = CandidateIndex(reference_records)

    def match(self, incoming_records: list[dict], mode: str = "detailed",
              selected_fields: list[str] | None = None, within_same_file: bool = False,
              progress: Callable[[int, int, dict], None] | None = None,
              should_stop: Callable[[], bool] | None = None) -> list[dict]:
        if mode not in {"basic", "detailed"}:
            raise ValueError("Matching mode must be basic or detailed")
        if not incoming_records:
            return []
        results = []
        stopped = False
        for position, record in enumerate(incoming_records, 1):
            if should_stop and should_stop(): stopped = True
            if stopped:
                result = {"position": position, "incoming": record, "confidence": "Not processed",
                          "best_match": None, "top3_candidates": [], "rejected_candidates": [],
                          "error": "Stopped by user"}
            else:
                candidate_indices = self.index.candidates(record, position - 1 if within_same_file else None)
                viable, rejected = [], []
                for index in candidate_indices:
                    candidate = self.reference_records[index]
                    assessment = compare_pair(record, candidate, selected_fields, mode)
                    item = {"account": candidate, **assessment}
                    if assessment["confidence"] == "No Match":
                        if assessment["hard_conflicts"]: rejected.append(item)
                    else:
                        viable.append(item)
                priority = {"High": 2, "Medium / Review needed": 1}
                viable.sort(key=lambda item: (-priority[item["confidence"]], -item["score"], item["account"].get("id", "")))
                rejected.sort(key=lambda item: (-item["score"], item["account"].get("id", "")))
                best = viable[0] if viable else None
                result = {"position": position, "incoming": record,
                          "confidence": best["confidence"] if best else "No Match",
                          "best_match": best, "top3_candidates": viable[:3],
                          "rejected_candidates": rejected[:3], "error": ""}
            results.append(result)
            if progress: progress(position, len(incoming_records), result)
        return results
