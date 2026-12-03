"""Ordered, stoppable exact lookups over the local training sources."""

from __future__ import annotations

from copy import deepcopy
from typing import Callable

from backend.data.schema import OBJECTS
from backend.data.sources import DataSourceError, Source, lookup_with_account_fields, validate_query


def validate_lookup_request(request: dict) -> dict:
    object_name = request["object"]
    lookup_field = request["lookupField"]
    fields = request["fields"]
    account_fields = request.get("accountFields", [])
    values = request["values"]
    if not isinstance(fields, list) or not fields or any(not isinstance(field, str) for field in fields):
        raise DataSourceError("Select at least one output field")
    if not isinstance(account_fields, list) or any(not isinstance(field, str) for field in account_fields):
        raise DataSourceError("Choose valid Account fields")
    if account_fields:
        if object_name not in OBJECTS or (object_name != "Account" and "account_id" not in OBJECTS[object_name][1]):
            raise DataSourceError(f"{object_name} has no related Account ID")
        if len(account_fields) != len(set(account_fields)):
            raise DataSourceError("Choose each Account field once")
        validate_query("Account", account_fields, "id")
    if not isinstance(values, list) or len(values) > 5000 or any(not isinstance(value, str) for value in values):
        raise DataSourceError("Provide up to 5,000 text lookup values")
    validate_query(object_name, fields, lookup_field)
    return {"object": object_name, "lookupField": lookup_field, "fields": fields,
            "accountFields": account_fields, "values": values}


def run_lookup_batch(source: Source, request: dict,
                     progress: Callable[[int, int], None] | None = None,
                     should_stop: Callable[[], bool] | None = None) -> dict:
    request = validate_lookup_request(request)
    object_name = request["object"]
    lookup_field = request["lookupField"]
    fields = request["fields"]
    account_fields = request["accountFields"]
    values = request["values"]
    results = []
    cached: dict[str, dict] = {}
    stopped = False
    for position, value in enumerate(values, 1):
        if should_stop and should_stop():
            stopped = True
        if stopped:
            item = {"position": position, "input": value, "status": "Not processed",
                    "matches": [], "accountMatches": [] if account_fields else None}
            if not account_fields:
                item.pop("accountMatches")
        else:
            if value not in cached:
                cached[value] = lookup_with_account_fields(source, object_name, lookup_field,
                                                           [value], fields, account_fields)[0]
            item = deepcopy(cached[value])
            item["position"] = position
        results.append(item)
        if progress and not stopped:
            progress(position, len(values))
    summary = {"inputs": len(results), "matched": sum(item["status"] == "Matched" for item in results),
               "unmatched": sum(item["status"] == "Unmatched" for item in results),
               "multiple": sum(len(item["matches"]) > 1 for item in results),
               "returnedRecords": sum(len(item["matches"]) for item in results),
               "notProcessed": sum(item["status"] == "Not processed" for item in results)}
    return {"summary": summary, "results": results, "object": object_name,
            "fields": fields, "accountFields": account_fields, "completed": not stopped}
