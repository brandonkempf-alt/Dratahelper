import io
import json
import time
from typing import Dict, Any, List, Optional

import pandas as pd
import requests
import streamlit as st

st.set_page_config(
    page_title="Drata Helper - Events • Vendors • Risks • Monitoring Tests",
    page_icon="🛡️",
    layout="wide",
)

st.title("🛡️ Drata Helper")
st.caption("Export events & monitoring tests, create vendors, and bulk-upload risks (CSV).")

# ---------------------------
# Sidebar: Auth & Settings
# ---------------------------
st.sidebar.header("🔐 Authentication & Settings")

api_key = st.sidebar.text_input("API Key", type="password", help="Paste a Drata API key with the needed scopes.")
region = st.sidebar.selectbox(
    "Region Base URL",
    options=[
        "https://public-api.drata.com",
        "https://public-api.eu.drata.com",
        "https://public-api.apac.drata.com",
    ],
    help="Pick the region where your Drata tenant lives.",
)

# IMPORTANT: Drata requires /public and for v2, /public/v2
BASE_PUBLIC = region.rstrip("/") + "/public"
BASE_V2 = region.rstrip("/") + "/public/v2"

workspace_id = st.sidebar.text_input(
    "Workspace ID (for Monitoring Tests)",
    help="If Multiple Product Support is off, this is 1. Otherwise, use the Workspaces API to find it.",
)

def auth_headers() -> Dict[str, str]:
    if not api_key:
        return {}
    return {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }

def maybe_sleep(seconds: float = 0.0):
    if seconds > 0:
        time.sleep(seconds)

# ---------------------------
# Utils: HTTP + Pagination
# ---------------------------
def get_with_cursor(url: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Fetch all pages for a v2 cursor-paginated endpoint."""
    out: List[Dict[str, Any]] = []
    cursor = None
    params = dict(params or {})
    params.setdefault("size", 50)

    while True:
        if cursor:
            params["cursor"] = cursor
        resp = requests.get(url, headers=auth_headers(), params=params, timeout=60)
        if resp.status_code != 200:
            raise RuntimeError(f"GET {url} failed: {resp.status_code} {resp.text}")
        data = resp.json()
        items = data.get("data") or data.get("events") or []
        out.extend(items)
        cursor = (data.get("pagination") or {}).get("cursor")
        if not cursor:
            break
        maybe_sleep(0.05)
    return out

def get_paged_v1(url: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Fetch all pages for v1-style 'page/limit/total' endpoints (e.g., /public/events)."""
    out: List[Dict[str, Any]] = []
    page = 1
    params = dict(params or {})
    params.setdefault("limit", 50)
    while True:
        params["page"] = page
        resp = requests.get(url, headers=auth_headers(), params=params, timeout=60)
        if resp.status_code != 200:
            raise RuntimeError(f"GET {url} failed: {resp.status_code} {resp.text}")
        data = resp.json()
        items = data.get("data") or []
        out.extend(items)
        total = data.get("total", len(items))
        if page * params["limit"] >= total or not items:
            break
        page += 1
        maybe_sleep(0.05)
    return out

def post_json(url: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    resp = requests.post(url, headers=auth_headers(), json=payload, timeout=60)
    if resp.status_code not in (200, 201):
        raise RuntimeError(f"POST {url} failed: {resp.status_code} {resp.text}")
    return resp.json()

# ---------------------------
# Tabs
# ---------------------------
tab_events, tab_vendors, tab_risks, tab_monitoring = st.tabs(
    ["📜 Event Tracking (CSV)", "🏢 Create Vendor", "📥 Bulk Upload Risks", "🔎 Monitoring Tests (CSV)"]
)

# ---------------------------
# Tab: Events (v1 path under /public)
# ---------------------------
with tab_events:
    st.subheader("📜 Download Event Tracking")
    st.write("Exports Event Tracking. Endpoint: GET /public/events (paged with page/limit).")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        created_after = st.text_input("createdAt >= (ISO-8601)", placeholder="e.g., 2025-01-01T00:00:00Z")
    with col2:
        created_before = st.text_input("createdAt <= (ISO-8601)", placeholder="e.g., 2025-12-31T23:59:59Z")
    with col3:
        evt_type = st.text_input("type filter (optional)", placeholder="e.g., USER_LOGIN")
    with col4:
        sort_dir = st.selectbox("Sort Dir", ["DESC", "ASC"], index=0)

    if st.button("⬇️ Fetch & Download Events CSV", disabled=not api_key):
        try:
            params = {"sort": "CREATED", "sortDir": sort_dir}
            if created_after:
                params["createdAtGte"] = created_after
            if created_before:
                params["createdAtLte"] = created_before
            if evt_type:
                params["type"] = evt_type

            url = f"{BASE_PUBLIC}/events"
            events = get_paged_v1(url, params=params)

            def flat(e):
                user = (e.get("user") or {})
                return {
                    "id": e.get("id"),
                    "type": e.get("type"),
                    "category": e.get("category"),
                    "source": e.get("source"),
                    "description": e.get("description"),
                    "status": e.get("status"),
                    "createdAt": e.get("createdAt"),
                    "userId": e.get("userId"),
                    "userEmail": user.get("email"),
                    "userFirstName": user.get("firstName"),
                    "userLastName": user.get("lastName"),
                }

            df = pd.DataFrame([flat(e) for e in events])
            if df.empty:
                st.info("No events found for your filters.")
            else:
                csv_bytes = df.to_csv(index=False).encode("utf-8")
                st.success(f"Fetched {len(df):,} events.")
                st.download_button(
                    "Download Events CSV",
                    data=csv_bytes,
                    file_name="drata_events.csv",
                    mime="text/csv",
                )
        except Exception as e:
            st.error(str(e))

    st.caption("Uses **GET /public/events** with page/limit pagination. Requires Event Tracking: List Events.")

# ---------------------------
# Tab: Vendors (v2)
# ---------------------------
with tab_vendors:
    st.subheader("🏢 Create a Vendor")
    st.write("Endpoint: POST /public/v2/vendors")

    with st.form("create_vendor"):
        v_name = st.text_input("Name *", placeholder="Acme")
        v_url = st.text_input("URL", placeholder="https://acme.com")
        v_has_pii = st.checkbox("Has PII?", value=False)
        v_risk = st.selectbox("Risk", ["NONE", "LOW", "MODERATE", "HIGH"], index=0)
        v_status = st.selectbox(
            "Status",
            ["PROSPECTIVE", "ACTIVE", "ARCHIVED", "APPROVED", "REJECTED", "FLAGGED", "ON_HOLD", "OFFBOARDED", "UNDER_REVIEW", "NONE"],
            index=1,
        )
        v_type = st.selectbox("Type", ["VENDOR", "SUPPLIER", "CONTRACTOR", "PARTNER", "OTHER", "NONE"], index=0)
        v_category = st.selectbox(
            "Category",
            ["ENGINEERING","PRODUCT","MARKETING","CS","SALES","FINANCE","HR","ADMINISTRATIVE","SECURITY","LEGAL","INFORMATION_TECHNOLOGY","NONE"],
            index=0,
        )
        submitted = st.form_submit_button("➕ Create Vendor", disabled=not api_key)

    if submitted:
        try:
            if not v_name:
                st.warning("Vendor name is required.")
            else:
                payload = {
                    "name": v_name,
                    "url": v_url or None,
                    "hasPii": bool(v_has_pii),
                    "risk": v_risk,
                    "status": v_status,
                    "type": v_type,
                    "category": v_category,
                }
                url = f"{BASE_V2}/vendors"
                created = post_json(url, payload)
                st.success("Vendor created successfully!")
                st.json(created)
        except Exception as e:
            st.error(str(e))

    st.caption("Uses **POST /public/v2/vendors**. Ensure API key has Vendors: Create permission.")

# ---------------------------
# Tab: Risks (v1 under /public)
# ---------------------------
with tab_risks:
    st.subheader("📥 Bulk Upload Risks (CSV → multiple POSTs)")
    st.write("Endpoint per row: POST /public/risk-management (no bulk endpoint).")

    example = pd.DataFrame(
        [{
            "title": "Password Cracking",
            "description": "An attacker guesses credentials to gain access.",
            "impact": 5,
            "likelihood": 4,
            "score": 20,
            "treatmentPlan": "MITIGATE",
            "anticipatedCompletionDate": "2025-12-31T23:59:59Z",
            "completionDate": "",
            "residualImpact": 3,
            "residualLikelihood": 2,
            "residualScore": 6,
        }]
    )
    with st.expander("CSV Template Preview"):
        st.dataframe(example)

    risk_csv = st.file_uploader("Upload Risks CSV", type=["csv"])
    run_bulk = st.button("🚀 Create Risks from CSV", disabled=not (api_key and risk_csv))

    if run_bulk and risk_csv:
        try:
            df = pd.read_csv(risk_csv).fillna("")
            required = ["title", "description", "impact", "likelihood", "score", "treatmentPlan"]
            for col in required:
                if col not in df.columns:
                    raise RuntimeError(f"Missing required column: {col}")

            created_count = 0
            errors: List[str] = []

            for i, row in df.iterrows():
                payload = {
                    "title": str(row["title"]).strip(),
                    "description": str(row["description"]).strip(),
                    "impact": int(row["impact"]),
                    "likelihood": int(row["likelihood"]),
                    "score": int(row["score"]),
                    "treatmentPlan": str(row["treatmentPlan"]).strip(),
                }
                def maybe_int(name):
                    v = row.get(name, "")
                    if str(v).strip() != "":
                        payload[name] = int(v)
                def maybe_str(name):
                    v = row.get(name, "")
                    if str(v).strip() != "":
                        payload[name] = str(v).strip()

                maybe_str("anticipatedCompletionDate")
                maybe_str("completionDate")
                maybe_int("residualImpact")
                maybe_int("residualLikelihood")
                maybe_int("residualScore")

                try:
                    url = f"{BASE_PUBLIC}/risk-management"
                    _ = post_json(url, payload)
                    created_count += 1
                    maybe_sleep(0.05)
                except Exception as e:
                    errors.append(f"Row {i+1}: {e}")

            st.success(f"Created {created_count} risks.")
            if errors:
                st.warning("Some rows failed. Details below:")
                for err in errors[:50]:
                    st.code(err)
        except Exception as e:
            st.error(str(e))

    st.caption("Requires Risk Management Pro & Create Risk permission.")

# ---------------------------
# Tab: Monitoring Tests (v2)
# ---------------------------
with tab_monitoring:
    st.subheader("🔎 Download All Monitoring Tests (CSV)")
    st.write("Endpoint: GET /public/v2/workspaces/{workspaceId}/monitoring-tests")
    if st.button("⬇️ Fetch & Download Monitoring Tests CSV", disabled=not (api_key and workspace_id)):
        try:
            url = f"{BASE_V2}/workspaces/{int(workspace_id)}/monitoring-tests"
            tests = get_with_cursor(url, params={"sort": "updatedAt", "sortDir": "DESC"})

            def flat(t):
                return {
                    "id": t.get("id"),
                    "testId": t.get("testId"),
                    "name": t.get("name"),
                    "description": t.get("description"),
                    "checkResultStatus": t.get("checkResultStatus"),
                    "createdAt": t.get("createdAt"),
                    "updatedAt": t.get("updatedAt"),
                }

            df = pd.DataFrame([flat(t) for t in tests])
            if df.empty:
                st.info("No monitoring tests found.")
            else:
                csv_bytes = df.to_csv(index=False).encode("utf-8")
                st.success(f"Fetched {len(df):,} monitoring tests.")
                st.download_button(
                    "Download Monitoring Tests CSV",
                    data=csv_bytes,
                    file_name="drata_monitoring_tests.csv",
                    mime="text/csv",
                )
        except Exception as e:
            st.error(str(e))

    st.caption("Requires Monitoring: List Monitors and correct Workspace ID (often 1 if single workspace).")

st.markdown("---")
st.caption("If you see 401 Unauthorized, confirm: correct region, using /public or /public/v2 paths, and API key scopes.")