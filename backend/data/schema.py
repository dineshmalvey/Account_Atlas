"""Canonical training object schemas shared by SQLite and workbook export."""

from __future__ import annotations

from collections import OrderedDict


# Each object has a stable Salesforce-style name, local sheet name and ordered fields.
# All values are stored as text so synthetic IDs, phone values and leading-zero ZIPs
# survive SQLite and Excel round trips unchanged.
OBJECTS = OrderedDict({
    "User": ("Users", ["id", "name", "email", "role"]),
    "RecordType": ("Record Types", ["id", "name"]),
    "Account": ("Accounts", ["id", "name", "billing_street", "billing_city", "billing_state",
                          "billing_zip", "website", "phone", "email", "reported_npi", "owner_id",
                          "created_by_id", "record_type_id", "parent_id", "account_type", "pm_system",
                          "organization_type", "organization_subtype", "ownership_classification",
                          "all_specialties", "primary_specialty", "specialty_segment", "created_date",
                          "practice_id", "go_live_date", "affiliation_safe_id", "ccpn", "data_hosting",
                          "corporate_owner", "buying_power"]),
    "Opportunity": ("Opportunities", ["id", "account_id", "name", "stage", "amount"]),
    "Contact": ("Contacts", ["id", "account_id", "name", "email"]),
    "Case": ("Cases", ["id", "account_id", "subject", "status"]),
    "Location": ("Locations", ["id", "account_id", "name", "street", "city", "state", "zip", "phone"]),
    "Quote": ("Quotes", ["id", "account_id", "name", "status"]),
    "Contract": ("Contracts", ["id", "account_id", "name", "status", "start_date", "end_date"]),
    "Archive": ("Archives", ["id", "account_id", "name", "status", "parent_account_id"]),
    "KeyFeature": ("Key Features", ["id", "account_id", "name", "status"]),
    "AccountProduct": ("Account Products", ["id", "account_id", "product", "status"]),
    "ProductUsage": ("Product Usage", ["id", "account_id", "product", "month", "usage_count"]),
    "License": ("Licenses", ["id", "account_id", "name", "status", "go_live_date"]),
})

RELATIONSHIPS = {
    "Account": {"owner_id": "User", "created_by_id": "User", "record_type_id": "RecordType", "parent_id": "Account"},
    "Opportunity": {"account_id": "Account"},
    "Contact": {"account_id": "Account"},
    "Case": {"account_id": "Account"},
    "Location": {"account_id": "Account"},
    "Quote": {"account_id": "Account"},
    "Contract": {"account_id": "Account"},
    "Archive": {"account_id": "Account", "parent_account_id": "Account"},
    "KeyFeature": {"account_id": "Account"},
    "AccountProduct": {"account_id": "Account"},
    "ProductUsage": {"account_id": "Account"},
    "License": {"account_id": "Account"},
}

CODES = {
    "User": "USR", "RecordType": "REC", "Account": "ACC", "Opportunity": "OPP",
    "Contact": "CON", "Case": "CAS", "Location": "LOC", "Quote": "QUO",
    "Contract": "CTR", "Archive": "ARC", "KeyFeature": "KEY",
    "AccountProduct": "APR", "ProductUsage": "USG", "License": "LIC",
}

SCHEMA_VERSION = 1


def synthetic_id(object_name: str, number: int, extended: bool = False) -> str:
    base = f"{CODES[object_name]}{number:012d}"
    return base + "TNG" if extended else base

