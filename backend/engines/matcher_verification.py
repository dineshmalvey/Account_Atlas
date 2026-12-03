"""Optional, local-only evidence checks for fictional Matcher candidates."""

from __future__ import annotations

import json
from pathlib import Path

from backend.engines.matcher import normalize_name, root_domain


def verify_candidate(incoming: dict, candidate: dict, registry_path: Path) -> dict:
    account = candidate["account"]
    incoming_npi = str(incoming.get("reported_npi") or "").strip()
    candidate_npi = str(account.get("reported_npi") or "").strip()
    npi_status = "Not verified"
    npi_evidence = "Both records need the same simulated NPI."
    if incoming_npi and candidate_npi and incoming_npi == candidate_npi and candidate_npi.startswith("SIM-NPI-"):
        try:
            registry = json.loads(Path(registry_path).read_text(encoding="utf-8"))
            entry = registry.get(candidate_npi)
            if (entry and account.get("id") and entry.get("account_id") == account["id"]
                    and normalize_name(entry.get("name")) == normalize_name(account.get("name"))):
                npi_status = "Simulated match"
                npi_evidence = f"{candidate_npi} agrees with the local fictional registry for this candidate."
            else:
                npi_evidence = "The simulated NPI has no matching candidate entry in the local fictional registry."
        except (OSError, ValueError, TypeError):
            npi_evidence = "The local fictional NPI registry is unavailable."

    incoming_domain = root_domain(incoming.get("website"))
    candidate_domain = root_domain(account.get("website"))
    website_status = "Not verified"
    website_evidence = "Both records need the same fictional .invalid website domain."
    if incoming_domain.endswith(".invalid") and candidate_domain.endswith(".invalid"):
        if incoming_domain == candidate_domain:
            website_status = "Simulated match"
            website_evidence = f"Both records use {candidate_domain}; shared domains alone do not prove a duplicate."
        else:
            website_evidence = f"Fictional domains differ: {incoming_domain} versus {candidate_domain}."

    conflicts = candidate.get("hard_conflicts") or []
    path = candidate.get("matching_path") or "no supported matching path"
    if conflicts:
        decision = "Hard conflicts require rejection or reviewer follow-up."
    elif candidate.get("confidence") == "High":
        decision = "Strong local identity and location evidence supports a reviewable candidate."
    elif candidate.get("confidence") == "Medium / Review needed":
        decision = "The available evidence needs a reviewer decision."
    else:
        decision = "The available evidence does not support a duplicate."
    explanation = (f"Rule-based training explanation: {decision} Matching path: {path}. "
                   f"Simulated NPI: {npi_status}. Simulated website: {website_status}. "
                   "These checks do not change the match confidence.")
    return {"npi": {"status": npi_status, "evidence": npi_evidence},
            "website": {"status": website_status, "evidence": website_evidence},
            "explanation": explanation}
