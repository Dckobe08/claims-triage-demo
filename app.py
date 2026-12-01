
import streamlit as st
import pandas as pd
import json
from datetime import date

from claims_triage import (
    CLAIMS,
    HISTORY,
    POLICY_EVENTS,
    triage,
    briefing,
)

st.set_page_config(
    page_title="ClaimsIQ",
    page_icon="🛡️",
    layout="wide"
)

st.title("🛡️ ClaimsIQ")
st.subheader("Claims Intelligence & Risk Analysis")

st.caption(
    "Python-powered insurance claims automation "
    "and human-in-the-loop decision support."
)

st.sidebar.header("Dashboard Settings")

as_of = st.sidebar.date_input(
    "Review Date",
    value=date(2026, 12, 1)
)

rows = triage(
    CLAIMS,
    HISTORY,
    POLICY_EVENTS,
    as_of
)

def count_flags(*codes):
    return sum(
        any(f["code"] in codes for f in row["flags"])
        for row in rows
    )

overdue = count_flags("overdue")

missing = count_flags(
    "missing_photos",
    "missing_estimate"
)

prior = sum(
    bool(row["prior_matches"])
    for row in rows
)

c1, c2, c3, c4 = st.columns(4)

c1.metric("Total Claims", len(rows))
c2.metric("Overdue Claims", overdue)
c3.metric("Missing Documents", missing)
c4.metric("Prior Loss Matches", prior)

st.divider()

st.subheader("Claims Exception Analysis")

chart_data = pd.DataFrame({
    "Category": [
        "Overdue",
        "Missing Documents",
        "Prior Loss Matches",
        "Mitigation Gaps",
        "Further Damage"
    ],
    "Claims": [
        overdue,
        missing,
        prior,
        count_flags(
            "mitigation_unverified",
            "mitigation_follow_up_needed",
            "mitigation_assessment_needed"
        ),
        count_flags("further_damage_observed")
    ]
})

st.bar_chart(
    chart_data.set_index("Category")
)

st.subheader("Claims Review Queue")

table = []

for row in rows:
    exceptions = [
        f for f in row["flags"]
        if f["code"] != "policy_references_ready"
    ]

    table.append({
        "Claim ID": row["id"],
        "Due Date": row["due"],
        "Exceptions": len(exceptions),
        "Status": (
            "Human Review"
            if exceptions
            else "No Exception Detected"
        )
    })

st.dataframe(
    pd.DataFrame(table),
    use_container_width=True,
    hide_index=True
)

st.subheader("Individual Claim Analysis")

if rows:
    selected = st.selectbox(
        "Select a claim",
        [row["id"] for row in rows]
    )

    claim = next(
        row for row in rows
        if row["id"] == selected
    )

    st.write("**Claim Notes:**", claim["notes"])
    st.write("**Due Date:**", claim["due"])

    for flag in claim["flags"]:
        if flag["code"] == "policy_references_ready":
            st.info(flag["action"])
        else:
            st.warning(flag["action"])

        st.caption(
            "Evidence: " + ", ".join(flag["sources"])
        )

    with st.expander("Policy References"):
        st.json(claim["policy_review"])

    with st.expander("Prior Claims History"):
        st.json(claim["prior_matches"])

    with st.expander("Mitigation Records"):
        st.json(claim["mitigation"])

st.divider()

st.subheader("Download Reports")

st.download_button(
    "Download JSON Evidence",
    data=json.dumps(
        {
            "as_of": str(as_of),
            "claims": rows
        },
        indent=2
    ),
    file_name="claims_evidence.json",
    mime="application/json"
)

st.download_button(
    "Download Management Briefing",
    data=briefing(rows, as_of),
    file_name="claims_briefing.md",
    mime="text/markdown"
)

st.caption(
    "Demonstration only. Uses synthetic claims "
    "and fictional policies. All coverage "
    "decisions require qualified human review."
)
