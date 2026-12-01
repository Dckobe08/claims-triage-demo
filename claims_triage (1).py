"""Synthetic claims triage demo. Run: python claims_triage.py --as-of 2026-12-01
Uses only the Python standard library. Writes JSON evidence and a Markdown briefing.
"""
import argparse
import json
from datetime import date
from pathlib import Path

CLAIMS = [
    dict(id="C101", asset="A1", damage="roof", loss="2026-11-16", due="2026-11-25",
         notes="Estimate requested. Photos received.", history_status="returned",
         evidence={"photos": "DOC-101"}, policy="P-10", perils=("wind",)),
    dict(id="C102", asset="A2", damage="kitchen", loss="2026-11-20", due="2026-12-04",
         notes="Estimate and photos indexed.", history_status="returned",
         evidence={"photos": "DOC-102A", "estimate": "DOC-102B"}, policy="P-20", perils=("water", "food_loss")),
    dict(id="C103", asset="A3", damage="roof", loss="2026-11-22", due="2026-11-30",
         notes="Waiting on inspection.", history_status="unavailable",
         evidence={}, policy="P-30", perils=("wind",)),
    dict(id="C104", asset="A4", damage="garage", loss="2026-11-22", due="2026-12-01",
         notes="Photos and estimate indexed.", history_status="returned",
         evidence={"photos": "DOC-104A", "estimate": "DOC-104B"}, policy="P-40", perils=("theft", "vandalism")),
]

# Synthetic inspection and emergency-service records for the current loss.
MITIGATION = {
    "C101": dict(required=True, action="Temporary tarp", date="2026-11-17",
                 proof_id=None, follow_up=None),
    "C102": dict(required=True, action="Water extraction and drying", date="2026-11-20",
                 proof_id="M401", follow_up=dict(id="M402", date="2026-11-24",
                                               further_damage=False)),
    "C103": dict(required=True, action="Temporary tarp", date="2026-11-23",
                 proof_id="M403", follow_up=dict(id="M404", date="2026-11-26",
                                               further_damage=True)),
    "C104": dict(required=False, assessment_id="M405"),
}


HISTORY = [
    dict(id="H201", carrier="Fictional Mutual", asset="A1", damage="roof",
         loss="2024-06-10", repair=None),
    dict(id="H202", carrier="Fictional Coastal", asset="A2", damage="kitchen",
         loss="2024-08-10", repair=dict(id="R501", completed="2024-09-15",
                                     scope="kitchen", kind="final inspection")),
    dict(id="H203", carrier="Fictional Coastal", asset="A4", damage="fence",
         loss="2025-04-18", repair=None),
]

POLICY_EVENTS = [
    dict(id="E301", policy="P-10", effective="2026-11-14",
         prior_holder="Person A", new_holder="Person B",
         relationship="spouse (documented)", source="synthetic endorsement"),
]


# Invented policy language for the demo. Each row has a document and section locator.
BASE_TERMS = (
    ("wind", "provision", "§1.1", "Wind damage to described property is addressed by this section."),
    ("wind", "exclusion", "§1.2", "Wear and deterioration are excluded by this section."),
    ("water", "provision", "§2.1", "This section addresses sudden and accidental discharge from interior plumbing."),
    ("water", "exclusion", "§2.2", "This section excludes surface flooding and long-term seepage."),
    ("food_loss", "provision", "§3.1", "Refrigerated food spoilage is addressed only by a policy endorsement."),
    ("theft", "provision", "§4.1", "This section addresses theft of covered personal property."),
    ("theft", "exclusion", "§4.2", "This section excludes intentional removal by an insured."),
    ("vandalism", "provision", "§5.1", "This section addresses malicious damage to described property."),
    ("vandalism", "exclusion", "§5.2", "This section excludes vandalism after more than 60 consecutive days of vacancy."),
)

POLICIES = {
    "P-10": [dict(start="2026-01-01", end="2027-01-01", declarations="DEC-10",
                  form="FORM-10", endorsements=[
                      ("wind", "ENDORSE-10W", "§A", "A separate wind deductible applies under this endorsement."),
                  ])],
    "P-20": [dict(start="2026-01-01", end="2027-01-01", declarations="DEC-20",
                  form="FORM-20", endorsements=[
                      ("food_loss", "ENDORSE-20F", "§A", "Refrigerated food spoilage after a qualifying outage is subject to a $500 limit."),
                      ("water", "ENDORSE-20W", "§B", "This endorsement adds limited coverage for drain backup subject to its own conditions."),
                  ])],
    "P-40": [dict(start="2026-01-01", end="2027-01-01", declarations="DEC-40",
                  form="FORM-40", endorsements=[])],
}


def policy_references(claim, policies):
    versions = [
        version for version in policies.get(claim["policy"], [])
        if version["start"] <= claim["loss"] < version["end"]
    ]
    if len(versions) != 1:
        return dict(status="missing_policy" if not versions else "ambiguous_policy",
                    policy=claim["policy"], loss_date=claim["loss"], perils={})

    version = versions[0]
    references = {}
    for peril in claim.get("perils", ()):
        terms = [
            dict(kind=kind, document=version["form"], section=section, excerpt=excerpt)
            for category, kind, section, excerpt in BASE_TERMS if category == peril
        ]
        terms.extend(
            dict(kind="endorsement", document=document, section=section, excerpt=excerpt)
            for category, document, section, excerpt in version["endorsements"]
            if category == peril
        )
        references[peril] = terms
    return dict(status="references_found" if references and all(references.values())
                else "classification_or_terms_missing",
                policy=claim["policy"], loss_date=claim["loss"],
                declarations=version["declarations"], effective_from=version["start"],
                effective_to=version["end"], perils=references)


def triage(claims, history, events, as_of, mitigation=None):
    mitigation = MITIGATION if mitigation is None else mitigation
    results = []
    for claim in claims:
        if date.fromisoformat(claim["loss"]) > as_of:
            continue
        row = dict(id=claim["id"], due=claim["due"], notes=claim["notes"],
                   evidence=claim["evidence"], prior_matches=[], flags=[])

        def flag(code, sources, action):
            row["flags"].append(dict(code=code, sources=sources, action=action))

        policy = policy_references(claim, POLICIES)
        row["policy_review"] = policy
        if policy["status"] in {"missing_policy", "ambiguous_policy"}:
            flag("policy_version_needs_review", [claim["id"], claim["policy"]],
                 "Retrieve and verify the declarations, form and endorsements in force on the loss date.")
        elif policy["status"] == "classification_or_terms_missing":
            flag("policy_terms_need_review", [claim["id"], policy["declarations"]],
                 "Confirm each reported loss type and locate the corresponding policy terms.")
        else:
            documents = sorted({
                ref["document"] for refs in policy["perils"].values() for ref in refs
            })
            flag("policy_references_ready", [claim["id"], policy["declarations"], *documents],
                 "Compare the verified loss facts with the cited terms and any endorsement changes.")

        if date.fromisoformat(claim["due"]) < as_of:
            flag("overdue", [claim["id"]], "Review the next-action deadline.")
        note_signals = {
            "estimate_pending": "estimate requested",
            "inspection_pending": "waiting on inspection",
        }
        row["note_findings"] = [
            {"code": code, "quote": phrase}
            for code, phrase in note_signals.items()
            if phrase in claim["notes"].lower()
        ]
        for finding in row["note_findings"]:
            if finding["code"] == "inspection_pending":
                flag("inspection_pending_in_note", [claim["id"]],
                     "Confirm inspection status. Note says: " + finding["quote"] + ".")
        for item in ("photos", "estimate"):
            if not claim["evidence"].get(item):
                flag("missing_" + item, [claim["id"]],
                     f"Check the file and obtain or index the {item}.")
        record = mitigation.get(claim["id"], {})
        row["mitigation"] = record
        proof_date = record.get("date")
        valid_proof = bool(record.get("proof_id") and proof_date and record.get("action")
                           and claim["loss"] <= proof_date <= as_of.isoformat())
        follow_up = record.get("follow_up") or {}
        follow_up_date = follow_up.get("date")
        valid_follow_up = bool(follow_up.get("id") and follow_up_date
                               and claim["loss"] <= follow_up_date <= as_of.isoformat())

        if record.get("required") is True:
            if not valid_proof:
                flag("mitigation_unverified", [claim["id"]],
                     "Confirm what temporary protection was done and obtain dated evidence.")
            if valid_follow_up and follow_up.get("further_damage") is True:
                flag("further_damage_observed", [claim["id"], follow_up["id"]],
                     "Inspect the reported progression and assess whether more protection is needed.")
            elif not (valid_proof and valid_follow_up and follow_up_date >= proof_date
                      and follow_up.get("further_damage") is False):
                flag("mitigation_follow_up_needed", [claim["id"]],
                     "Check whether damage progressed after the protective measures.")
        elif not (record.get("required") is False and record.get("assessment_id")):
            flag("mitigation_assessment_needed", [claim["id"]],
                 "Confirm whether emergency protective measures were needed.")

        if claim["history_status"] != "returned":
            flag("history_unavailable", [claim["id"]],
                 "Request an authorized history lookup and document the result.")

        for prior in history:
            if (prior["asset"] != claim["asset"] or
                    prior["damage"] != claim["damage"] or prior["loss"] >= claim["loss"]):
                continue
            repair = prior["repair"]
            documented = bool(
                repair and repair["id"] and repair["scope"] == claim["damage"]
                and prior["loss"] <= repair["completed"] < claim["loss"]
            )
            row["prior_matches"].append(dict(
                claim_id=prior["id"], carrier=prior["carrier"], loss=prior["loss"],
                damage=prior["damage"], repair=repair, repair_documented=documented,
            ))
            sources = [claim["id"], prior["id"]]
            if documented:
                sources.append(repair["id"])
                flag("possible_overlap_repair_documented", sources,
                     "Validate the repair evidence and distinguish new damage from prior damage.")
            else:
                flag("possible_overlap_repair_unverified", sources,
                     "Verify completion and scope of the prior repair before approval review.")

        for event in events:
            if event["policy"] == claim["policy"] and event["effective"] <= claim["loss"]:
                row.setdefault("policy_events", []).append(event)
                flag("named_insured_change", [claim["id"], event["id"]],
                     "Confirm the endorsement and policy terms on the loss date. "
                     "Use the change as context for review only.")

        row["status"] = "human_review" if row["flags"] else "no_exception_detected"
        results.append(row)
    return results


def briefing(rows, as_of):
    lines = [f"# Claims briefing for {as_of}", "", f"Open files reviewed: {len(rows)}",
             "", "| Metric | Count | Claim IDs |", "|---|---:|---|"]
    metrics = {
        "Files routed for review": lambda codes: bool(codes),
        "Overdue files": lambda codes: "overdue" in codes,
        "Files missing photos or estimate": lambda codes: bool(
            {"missing_photos", "missing_estimate"} & codes),
        "Possible overlap with unverified repairs": lambda codes:
            "possible_overlap_repair_unverified" in codes,
        "Possible overlap with repair evidence": lambda codes:
            "possible_overlap_repair_documented" in codes,
        "Mitigation needs verification or follow-up": lambda codes: bool(
            {"mitigation_unverified", "mitigation_follow_up_needed",
             "mitigation_assessment_needed"} & codes),
        "Further damage documented at follow-up": lambda codes:
            "further_damage_observed" in codes,
        "Files with policy references ready": lambda codes: "policy_references_ready" in codes,
        "Files missing verified policy version or terms": lambda codes: bool(
            {"policy_version_needs_review", "policy_terms_need_review"} & codes),
        "External history unavailable": lambda codes: "history_unavailable" in codes,
        "Named-insured changes to review": lambda codes: "named_insured_change" in codes,
    }
    for label, match in metrics.items():
        ids = [r["id"] for r in rows if match({f["code"] for f in r["flags"]})]
        lines.append(f"| {label} | {len(ids)} | {', '.join(ids) or 'None'} |")
    lines.extend(["", "Counts are per file. A file may appear in multiple rows.",
                  "", "## Review queue", ""])
    for row in rows:
        for item in row["flags"]:
            lines.append(f'- **{row["id"]}** — {item["action"]} '
                         f'Records: {", ".join(item["sources"])}.')
    lines.extend(["", "## Policy terms to review", "",
                  "Illustrative language from fictional policies."])
    for row in rows:
        for peril, refs in row["policy_review"]["perils"].items():
            lines.extend(["", f'### {row["id"]} — {peril.replace("_", " ").title()}', ""])
            for ref in refs:
                lines.append(f'- **{ref["kind"].title()}** ({ref["document"]}, '
                             f'{ref["section"]}) — {ref["excerpt"]}')
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 12, 1))
    parser.add_argument("--out", type=Path, default=Path("claims_report"))
    args = parser.parse_args()
    rows = triage(CLAIMS, HISTORY, POLICY_EVENTS, args.as_of)
    args.out.mkdir(parents=True, exist_ok=True)
    report = briefing(rows, args.as_of)
    (args.out / "briefing.md").write_text(report, encoding="utf-8")
    (args.out / "evidence.json").write_text(
        json.dumps(dict(as_of=str(args.as_of), claims=rows), indent=2) + "\n",
        encoding="utf-8",
    )
    print(report)


if __name__ == "__main__":
    main()
