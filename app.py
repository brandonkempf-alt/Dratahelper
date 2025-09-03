import json
import time
from typing import Dict, Any, List, Optional

import pandas as pd
import requests
import streamlit as st

# ---------------------------
# Streamlit Page Setup
# ---------------------------
st.set_page_config(
    page_title="Drata Helper - Events • Vendors • Risks • Monitoring Tests",
    page_icon="🛡️",
    layout="wide",
)

st.title("🛡️ Drata Helper")
st.caption(
    "Export events & monitoring tests, create vendors (with custom fields), list vendors with filters/CSV, and bulk-upload risks."
)

# ---------------------------
# Sidebar: Auth & Settings
# ---------------------------
st.sidebar.header("🔐 Authentication & Settings")

api_key = st.sidebar.text_input(
    "API Key",
    type="password",
    help="Paste a Drata API key with the needed scopes.",
    key="sb_api_key",
)
region = st.sidebar.selectbox(
    "Region Base URL",
    options=[
        "https://public-api.drata.com",
        "https://public-api.eu.drata.com",
        "https://public-api.apac.drata.com",
    ],
    help="Pick the region where your Drata tenant lives.",
    key="sb_region",
)

# IMPORTANT: Drata requires /public and for v2, /public/v2
BASE_PUBLIC = region.rstrip("/") + "/public"      # v1-style endpoints (e.g., risk-management)
BASE_V2     = region.rstrip("/") + "/public/v2"   # v2 endpoints (events, vendors, monitoring-tests)

workspace_id = st.sidebar.text_input(
    "Workspace ID (for Monitoring Tests)",
    help="If Multiple Product Support is off, this is often 1. Otherwise, use the Workspaces API to find it.",
    key="sb_workspace_id",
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
    """
    Fetch all pages for a v2 cursor-paginated endpoint (e.g., /public/v2/events, /public/v2/vendors, monitoring tests).
    """
    out: List[Dict[str, Any]] = []
    cursor = None
    params = dict(params or {})
    params.setdefault("size", 50)

    while True:
        local_params = dict(params)
        if cursor:
            local_params["cursor"] = cursor

        resp = requests.get(url, headers=auth_headers(), params=local_params, timeout=60)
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

def post_json(url: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    resp = requests.post(url, headers=auth_headers(), json=payload, timeout=60)
    if resp.status_code not in (200, 201):
        raise RuntimeError(f"POST {url} failed: {resp.status_code} {resp.text}")
    return resp.json()

# ---------------------------
# Tabs
# ---------------------------
tab_events, tab_vendors, tab_risks, tab_monitoring = st.tabs(
    ["📜 Event Tracking (CSV)", "🏢 Vendors (Create + List/CSV)", "📥 Bulk Upload Risks", "🔎 Monitoring Tests (CSV)"]
)

# ---------------------------
# Tab: Events (V2)
# ---------------------------
with tab_events:
    st.subheader("📜 Download Event Tracking (V2)")
    st.write("Endpoint: **GET /public/v2/events** with cursor pagination and optional `expand[]`.")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        events_created_after = st.text_input(
            "createdAt >= (ISO-8601)",
            placeholder="2025-01-01T00:00:00Z",
            key="events_created_after",
        )
    with col2:
        events_created_before = st.text_input(
            "createdAt <= (ISO-8601)",
            placeholder="2025-12-31T23:59:59Z",
            key="events_created_before",
        )
    with col3:
        evt_type = st.text_input(
            "type filter (optional)",
            placeholder="e.g., USER_LOGIN",
            key="events_type_filter",
        )
    with col4:
        evt_sort_dir = st.selectbox(
            "Sort Dir",
            ["DESC", "ASC"],
            index=0,
            key="events_sort_dir",
        )

    exp_user = st.checkbox("Expand user", value=True, key="events_expand_user")
    exp_meta = st.checkbox("Expand metadata", value=False, key="events_expand_metadata")
    exp_conn = st.checkbox("Expand connection", value=False, key="events_expand_connection")
    exp_issues = st.checkbox("Expand issues", value=False, key="events_expand_issues")

    if st.button("⬇️ Fetch & Download Events CSV (V2)", disabled=not api_key, key="events_fetch_button"):
        try:
            params = {"size": 50, "sort": "createdAt", "sortDir": evt_sort_dir}
            expands: List[str] = []
            if exp_user: expands.append("user")
            if exp_meta: expands.append("metadata")
            if exp_conn: expands.append("connection")
            if exp_issues: expands.append("issues")
            if expands:
                params["expand[]"] = expands
            if evt_type:
                params["type"] = evt_type
            if events_created_after:
                params["createdAtGte"] = events_created_after
            if events_created_before:
                params["createdAtLte"] = events_created_before

            url = f"{BASE_V2}/events"
            events = get_with_cursor(url, params=params)

            def flat(e):
                user = e.get("user") or {}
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
                st.success(f"Fetched {len(df):,} events.")
                st.download_button(
                    "Download Events CSV",
                    data=df.to_csv(index=False).encode("utf-8"),
                    file_name="drata_events.csv",
                    mime="text/csv",
                    key="events_download_csv",
                )
        except Exception as e:
            st.error(str(e))

    st.caption("Uses **GET /public/v2/events** with cursor pagination and optional `expand[]` and filters.")

# ---------------------------
# Tab: Vendors (Create + List with CSV)
# ---------------------------
with tab_vendors:
    st.subheader("🏢 Create a Vendor")
    st.write("Endpoint: **POST /public/v2/vendors**")

    # --- Custom Fields builder (V2: exactly one of 'id' or 'name' per field) ---
    if "vendor_custom_fields" not in st.session_state:
        st.session_state.vendor_custom_fields = []  # each item: {"id": int, "value": str} OR {"name": str, "value": str}

    st.markdown("**Custom Fields (optional)**")
    st.caption("Each row must include exactly one of `id` (number) or `name` (string), plus `value`.")

    cf_mode = st.radio(
        "Reference by…",
        options=["ID", "Name"],
        horizontal=True,
        key="vendor_cf_mode",
    )

    cf_cols = st.columns([1.2, 2, 1])
    with cf_cols[0]:
        if cf_mode == "ID":
            cf_id_input = st.text_input("id", placeholder="e.g., 101", key="vendor_cf_id_input")
            cf_name_input = None
        else:
            cf_name_input = st.text_input("name", placeholder="e.g., SOC2 Tier", key="vendor_cf_name_input")
            cf_id_input = None

    with cf_cols[1]:
        cf_val_input = st.text_input("value", placeholder="e.g., Enterprise", key="vendor_cf_value_input")
    with cf_cols[2]:
        add_clicked = st.button("Add field", type="secondary", key="vendor_cf_add_button")

    if add_clicked:
        try:
            if cf_mode == "ID":
                if not cf_id_input or str(cf_id_input).strip() == "":
                    st.warning("Provide a numeric `id` for the custom field.")
                elif str(cf_val_input).strip() == "":
                    st.warning("Provide a `value` for the custom field.")
                else:
                    new_row = {"id": int(str(cf_id_input).strip()), "value": str(cf_val_input).strip()}
                    # Replace existing by id, else append
                    replaced = False
                    for i, r in enumerate(st.session_state.vendor_custom_fields):
                        if "id" in r and r["id"] == new_row["id"]:
                            st.session_state.vendor_custom_fields[i] = new_row
                            replaced = True
                            break
                    if not replaced:
                        st.session_state.vendor_custom_fields.append(new_row)
            else:
                if not cf_name_input or str(cf_name_input).strip() == "":
                    st.warning("Provide a `name` for the custom field.")
                elif str(cf_val_input).strip() == "":
                    st.warning("Provide a `value` for the custom field.")
                else:
                    new_row = {"name": str(cf_name_input).strip(), "value": str(cf_val_input).strip()}
                    # Replace existing by name (case-insensitive), else append
                    replaced = False
                    for i, r in enumerate(st.session_state.vendor_custom_fields):
                        if "name" in r and r["name"].lower() == new_row["name"].lower():
                            st.session_state.vendor_custom_fields[i] = new_row
                            replaced = True
                            break
                    if not replaced:
                        st.session_state.vendor_custom_fields.append(new_row)
        except ValueError:
            st.error("`id` must be a number when referencing by ID.")

    # Show current custom fields
    if st.session_state.vendor_custom_fields:
        st.write("Current custom fields:")
        for i, row in enumerate(st.session_state.vendor_custom_fields):
            rcol1, rcol2, rcol3 = st.columns([2, 2, 1])
            with rcol1:
                if "id" in row:
                    st.text(f"id: {row['id']}")
                else:
                    st.text(f"name: {row['name']}")
            with rcol2:
                st.text(f"value: {row['value']}")
            with rcol3:
                if st.button("Remove", key=f"rm_cf_{i}"):
                    st.session_state.vendor_custom_fields.pop(i)
                    st.experimental_rerun()

        if st.button("Clear all custom fields", type="secondary", key="vendor_cf_clear_all"):
            st.session_state.vendor_custom_fields = []
            st.experimental_rerun()
    else:
        st.info("No custom fields added yet.")

    # --------------- Main vendor form ---------------
    with st.form("create_vendor", clear_on_submit=False):
        v_name = st.text_input("Name *", placeholder="Acme", key="vendor_name")
        v_url = st.text_input("URL", placeholder="https://acme.com", key="vendor_url")
        v_has_pii = st.checkbox("Has PII?", value=False, key="vendor_has_pii")
        v_risk = st.selectbox("Risk", ["NONE", "LOW", "MODERATE", "HIGH"], index=0, key="vendor_risk")
        v_status = st.selectbox(
            "Status",
            [
                "PROSPECTIVE", "ACTIVE", "ARCHIVED", "APPROVED", "REJECTED", "FLAGGED",
                "ON_HOLD", "OFFBOARDED", "UNDER_REVIEW", "NONE"
            ],
            index=1,
            key="vendor_status",
        )
        v_type = st.selectbox("Type", ["VENDOR", "SUPPLIER", "CONTRACTOR", "PARTNER", "OTHER", "NONE"], index=0, key="vendor_type")
        v_category = st.selectbox(
            "Category",
            [
                "ENGINEERING","PRODUCT","MARKETING","CS","SALES","FINANCE","HR",
                "ADMINISTRATIVE","SECURITY","LEGAL","INFORMATION_TECHNOLOGY","NONE"
            ],
            index=0,
            key="vendor_category",
        )

        submitted = st.form_submit_button(
            "➕ Create Vendor",
            disabled=not api_key,
            type="primary",
            use_container_width=False,
        )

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
                if st.session_state.vendor_custom_fields:
                    # V2 expects items as {"id": <int>, "value": "..."} OR {"name": "<str>", "value": "..."}
                    payload["customFields"] = st.session_state.vendor_custom_fields

                url = f"{BASE_V2}/vendors"
                created = post_json(url, payload)
                st.success("Vendor created successfully!")
                st.json(created, expanded=False)
        except Exception as e:
            st.error(str(e))

    # ---------------------------
    # Vendor Listing + CSV Export (V2)
    # ---------------------------
    st.markdown("---")
    st.subheader("📋 List Vendors & Download CSV (V2)")

    list_col1, list_col2, list_col3, list_col4 = st.columns([1.2, 1.2, 1.5, 1.5])
    with list_col1:
        include_custom_fields = st.checkbox(
            "Expand custom fields",
            value=True,
            help="Adds expand[]=customFields so we can flatten them into columns.",
            key="vendor_list_expand_cf",
        )
    with list_col2:
        page_size = st.number_input(
            "Page size",
            min_value=20, max_value=50, value=50, step=5,
            help="V2 allows up to 50 per page; we auto-page with cursor.",
            key="vendor_list_page_size",
        )
    with list_col3:
        search_text = st.text_input("Search (name/URL contains)", placeholder="e.g., acme", key="vendor_list_search")
    with list_col4:
        v_sort_dir = st.selectbox("Sort direction", ["DESC", "ASC"], index=0, key="vendor_list_sort_dir")

    # Date filters (client-side)
    dcol1, dcol2 = st.columns(2)
    with dcol1:
        created_after = st.text_input(
            "createdAt >= (ISO-8601)",
            placeholder="2025-01-01T00:00:00Z",
            key="vendor_list_created_after",
        )
    with dcol2:
        created_before = st.text_input(
            "createdAt <= (ISO-8601)",
            placeholder="2025-12-31T23:59:59Z",
            key="vendor_list_created_before",
        )

    d2col1, d2col2 = st.columns(2)
    with d2col1:
        updated_after = st.text_input(
            "updatedAt >= (ISO-8601)",
            placeholder="2025-01-01T00:00:00Z",
            key="vendor_list_updated_after",
        )
    with d2col2:
        updated_before = st.text_input(
            "updatedAt <= (ISO-8601)",
            placeholder="2025-12-31T23:59:59Z",
            key="vendor_list_updated_before",
        )

    fetch_vendors = st.button("🔄 Fetch Vendors (V2)", disabled=not api_key, key="vendor_list_fetch")

    def _parse_iso(s: str):
        try:
            return pd.to_datetime(s, utc=True)
        except Exception:
            return None

    if fetch_vendors:
        try:
            params: Dict[str, Any] = {"size": int(page_size), "sort": "updatedAt", "sortDir": v_sort_dir}
            if include_custom_fields:
                params["expand[]"] = "customFields"

            url = f"{BASE_V2}/vendors"
            vendors = get_with_cursor(url, params=params)  # V2 cursor paging

            # --- Client-side filtering: search + date ranges ---
            def matches_search(v: Dict[str, Any], q: str) -> bool:
                if not q:
                    return True
                q = q.lower()
                return (q in (v.get("name") or "").lower()) or (q in (v.get("url") or "").lower())

            ca = _parse_iso(created_after) if created_after.strip() else None
            cb = _parse_iso(created_before) if created_before.strip() else None
            ua = _parse_iso(updated_after) if updated_after.strip() else None
            ub = _parse_iso(updated_before) if updated_before.strip() else None

            filtered = []
            for v in vendors:
                if not matches_search(v, search_text):
                    continue
                v_created = _parse_iso(v.get("createdAt") or "")
                v_updated = _parse_iso(v.get("updatedAt") or "")
                if ca and (not v_created or v_created < ca):   # createdAt too early
                    continue
                if cb and (not v_created or v_created > cb):   # createdAt too late
                    continue
                if ua and (not v_updated or v_updated < ua):   # updatedAt too early
                    continue
                if ub and (not v_updated or v_updated > ub):   # updatedAt too late
                    continue
                filtered.append(v)

            # --- Flatten: explode customFields into columns ---
            def flatten_vendor(v: Dict[str, Any]) -> Dict[str, Any]:
                base = {
                    "id": v.get("id"),
                    "name": v.get("name"),
                    "url": v.get("url"),
                    "status": v.get("status"),
                    "risk": v.get("risk"),
                    "type": v.get("type"),
                    "category": v.get("category"),
                    "hasPii": v.get("hasPii"),
                    "createdAt": v.get("createdAt"),
                    "updatedAt": v.get("updatedAt"),
                }
                cfs = v.get("customFields") or []
                for cf in cfs:
                    # prefer human-friendly name; fallback to CF:<id>
                    cf_name = (cf.get("name") or "").strip()
                    cf_id = cf.get("id")
                    col = cf_name if cf_name else (f"CF:{cf_id}" if cf_id is not None else "CF:unknown")
                    base[col] = cf.get("value")
                return base

            rows = [flatten_vendor(v) for v in filtered]
            df_vendors = pd.DataFrame(rows)

            if df_vendors.empty:
                st.info("No vendors matched your filters.")
            else:
                st.success(f"Fetched {len(df_vendors):,} vendors after filters.")
                st.dataframe(df_vendors, use_container_width=True, hide_index=True)
                st.download_button(
                    "⬇️ Download Vendors CSV",
                    data=df_vendors.to_csv(index=False).encode("utf-8"),
                    file_name="drata_vendors.csv",
                    mime="text/csv",
                    key="vendor_list_download_csv",
                )

        except Exception as e:
            st.error(str(e))

    st.caption(
        "Lists Vendors via **GET /public/v2/vendors** (cursor). "
        "Uses client-side search (name/URL) and date filters, and explodes `customFields` into one column per field."
    )

# ---------------------------
# Tab: Risks (v1 under /public)
# ---------------------------
with tab_risks:
    st.subheader("📥 Bulk Upload Risks (CSV → multiple POSTs)")
    st.write("Endpoint per row: **POST /public/risk-management** (no v2 bulk create endpoint).")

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
    with st.expander("CSV Template Preview", expanded=False):
        st.dataframe(example, use_container_width=True)

    risk_csv = st.file_uploader("Upload Risks CSV", type=["csv"], key="risks_file_uploader")
    run_bulk = st.button("🚀 Create Risks from CSV", disabled=not (api_key and risk_csv), key="risks_run_bulk")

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
# Tab: Monitoring Tests (V2)
# ---------------------------
with tab_monitoring:
    st.subheader("🔎 Download All Monitoring Tests (CSV)")
    st.write("Endpoint: **GET /public/v2/workspaces/{workspaceId}/monitoring-tests**")
    if st.button(
        "⬇️ Fetch & Download Monitoring Tests CSV",
        disabled=not (api_key and workspace_id),
        key="monitoring_fetch_button",
    ):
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
                st.success(f"Fetched {len(df):,} monitoring tests.")
                st.download_button(
                    "Download Monitoring Tests CSV",
                    data=df.to_csv(index=False).encode("utf-8"),
                    file_name="drata_monitoring_tests.csv",
                    mime="text/csv",
                    key="monitoring_download_csv",
                )
        except Exception as e:
            st.error(str(e))

    st.caption("Requires Monitoring: List Monitors and correct Workspace ID (often 1 if single workspace).")

# ---------------------------
# Footer
# ---------------------------
st.markdown("---")
st.caption("If you see 401/403 errors, double-check: region, /public or /public/v2 paths, API key scopes, and any IP allowlist on the key.")