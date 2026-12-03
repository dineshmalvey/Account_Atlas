"""Guided exercises with answer-key separation and local progress."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from backend.persistence import LocalStore

DECISIONS = {
    "Account Matcher": ["High", "Medium / Review needed", "No Match"],
    "Location Analyzer": ["Eligible", "Hold - Review", "Excluded"],
    "Account Merge Checklist": ["Ready to Merge", "Manual Review", "Escalate"],
    "Salesforce Data Lookup": ["Matched", "Unmatched"],
    "Health Check": ["Pass", "Flagged", "Not checked"],
}
TOOL_ROUTES = {
    "Account Matcher": "matcher", "Location Analyzer": "location",
    "Account Merge Checklist": "merge", "Salesforce Data Lookup": "lookup",
    "Health Check": "health",
}


def _task(scenario: dict) -> str:
    ids = scenario["input_ids"]
    tool = scenario["tool"]
    if tool == "Account Matcher":
        return f"Compare incoming Account {ids[0]} with the training reference universe. Review viable and rejected candidates, then decide its match confidence."
    if tool == "Location Analyzer":
        return f"Analyze parent {ids[0]} and child {ids[1]} in manual mode. Review relationship evidence and decide the child's eligibility."
    if tool == "Account Merge Checklist":
        return f"Run a checklist for retained Account {ids[0]} and dissolving Account {ids[1]}. Decide the merge-readiness verdict."
    if tool == "Salesforce Data Lookup":
        object_name = scenario.get("evidence", {}).get("object", "Account")
        return f"Look up {object_name} by ID using the supplied value(s), preserving duplicates and unmatched inputs: {', '.join(ids)}. Decide whether the target record is matched."
    if tool == "Health Check":
        return f"Run a custom Health Check from 2026-01-01 to 2026-11-25 with an exact Account ID filter for {ids[0]}. Inspect all 14 checks, then decide Pass or Flagged."
    raise ValueError("Unknown training tool")


def _public(scenario: dict) -> dict:
    family = scenario["family"].replace("_", " ")
    result = {key: scenario[key] for key in ("id", "tool", "difficulty", "family", "input_ids")}
    result.update(route=TOOL_ROUTES[scenario["tool"]], objective=f"Recognize {family} evidence",
                  task=_task(scenario), decisions=DECISIONS[scenario["tool"]])
    if scenario["tool"] == "Salesforce Data Lookup":
        result["object_name"] = scenario.get("evidence", {}).get("object", "Account")
        result["lookup_field"] = scenario.get("evidence", {}).get("lookup_field", "id")
    return result


class TrainingCenter:
    def __init__(self, store: LocalStore, scenarios_path: Path, answers_path: Path):
        self.store = store
        self.scenarios_path = Path(scenarios_path)
        self.answers_path = Path(answers_path)

    def _scenarios(self) -> list[dict]:
        scenarios = json.loads(self.scenarios_path.read_text(encoding="utf-8"))
        if not isinstance(scenarios, list) or len(scenarios) < 150:
            raise ValueError("Training scenario catalog is unavailable")
        return scenarios

    def _scenario(self, scenario_id: str) -> dict:
        scenario = next((item for item in self._scenarios() if item.get("id") == scenario_id), None)
        if not scenario:
            raise ValueError("Training scenario not found")
        return scenario

    def _answers(self) -> dict:
        answers = json.loads(self.answers_path.read_text(encoding="utf-8"))
        if not isinstance(answers, dict):
            raise ValueError("Training answer keys are unavailable")
        return answers

    def catalog(self) -> list[dict]:
        return [_public(item) for item in self._scenarios()]

    def progress(self) -> dict:
        attempts = self.store.training_attempts(limit=1000000)
        by_scenario: dict[str, dict] = {}
        for item in reversed(attempts):
            status = by_scenario.setdefault(item["scenario_id"],
                                            {"attempts": 0, "completed": False, "last_correct": False,
                                             "last_attempt_at": ""})
            status["attempts"] += 1
            status["completed"] = status["completed"] or item["correct"]
            status["last_correct"] = item["correct"]
            status["last_attempt_at"] = item["created_at"]
        totals = Counter(item["tool"] for item in self._scenarios())
        completed = Counter(item["tool"] for item in self._scenarios()
                            if by_scenario.get(item["id"], {}).get("completed"))
        return {"by_scenario": by_scenario, "attempts": len(attempts),
                "completed": sum(completed.values()),
                "by_tool": {tool: {"total": totals[tool], "completed": completed[tool]}
                            for tool in DECISIONS},
                "history": attempts, "revealed": sorted(self.store.training_reveals())}

    def submit(self, scenario_id: str, decision: str, evidence_notes: str = "") -> dict:
        scenario = self._scenario(scenario_id)
        decision = decision.strip()
        if decision not in DECISIONS[scenario["tool"]]:
            raise ValueError("Select a valid outcome for this tool")
        if not isinstance(evidence_notes, str) or len(evidence_notes) > 3000:
            raise ValueError("Evidence notes must be 3,000 characters or fewer")
        answer = self._answers().get(scenario_id)
        if not answer:
            raise ValueError("Training answer key unavailable")
        attempt = self.store.add_training_attempt(scenario_id, scenario["tool"], decision,
                                                  evidence_notes, decision == answer["expected_result"])
        self.store.log_event("training_attempt_submitted", {"scenario_id": scenario_id,
                                                              "correct": attempt["correct"]})
        return attempt

    def reveal(self, scenario_id: str) -> dict:
        if not self.store.has_training_attempt(scenario_id):
            raise ValueError("Submit an exercise before revealing its answer key")
        scenario = self._scenario(scenario_id)
        answer = self._answers().get(scenario_id)
        if not answer:
            raise ValueError("Training answer key unavailable")
        attempts = [item for item in self.store.training_attempts(limit=1000000)
                    if item["scenario_id"] == scenario_id]
        latest = attempts[0]
        rules = scenario.get("applicable_rules", [])
        notes = latest["evidence_notes"].casefold().replace("_", " ")
        missed = [rule for rule in rules if rule.replace("_", " ").casefold() not in notes]
        self.store.mark_training_revealed(scenario_id)
        return {"scenario_id": scenario_id, "expected_result": answer["expected_result"],
                "relevant_evidence": scenario.get("evidence", {}),
                "explanation": scenario.get("explanation", ""),
                "applied_rules": rules,
                "incorrect_alternatives": answer.get("incorrect_alternatives") or
                                          [choice for choice in DECISIONS[scenario["tool"]]
                                           if choice != answer["expected_result"]],
                "why_review": self._why_review(scenario, answer),
                "experienced_reviewer_note": answer.get("reviewer_note", ""),
                "missed_evidence": missed, "your_decision": latest["decision"],
                "your_evidence_notes": latest["evidence_notes"]}

    @staticmethod
    def _why_review(scenario: dict, answer: dict) -> str:
        outcome = answer["expected_result"]
        if outcome in {"Medium / Review needed", "Hold - Review", "Manual Review", "Escalate", "Excluded", "Flagged"}:
            return f"{outcome} is appropriate because {scenario['explanation']} Check the {answer.get('decisive_evidence', scenario['family']).replace('_', ' ')} evidence before taking action."
        return f"The evidence supports {outcome}. {scenario['explanation']} Additional escalation is not indicated by this scenario."

    def trainer_view(self) -> dict:
        scenarios = self._scenarios()
        answers = self._answers()
        progress = self.progress()
        coverage = defaultdict(set)
        for item in scenarios:
            coverage[item["tool"]].update(item.get("applicable_rules", []))
        return {"counts": dict(Counter(item["tool"] for item in scenarios)),
                "rule_coverage": {tool: sorted(rules) for tool, rules in coverage.items()},
                "scenarios": [{**_public(item), "expected_result": answers[item["id"]]["expected_result"],
                               "applied_rules": item.get("applicable_rules", [])} for item in scenarios],
                "progress": progress}
