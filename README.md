# 🛡️ Drata Helper App

A Streamlit app for interacting with the [Drata Public API](https://developers.drata.com/).  
This tool provides a simple UI to manage Drata resources and export data.

---

## ✨ Features

- 📜 **Event Tracking (V2)**
  - Fetch from `/public/v2/events`
  - Filters: type, createdAt ranges
  - Expand options: `user`, `metadata`, `connection`, `issues`
  - Export results to CSV

- 🏢 **Vendors (V2)**
  - **Create Vendor** with:
    - Name, URL, category, risk, status, type, hasPII
    - Add **custom fields** by either `id` or `name` (V2 requires exactly one)
  - **List Vendors**:
    - Cursor-paginated from `/public/v2/vendors`
    - Search (name/URL contains)
    - Date filters (`createdAt` / `updatedAt`)
    - Custom fields expanded into their own columns
    - CSV export

- 📥 **Risks (V1)**
  - Bulk create via `/public/risk-management`
  - Upload CSV with required columns:
    - `title`, `description`, `impact`, `likelihood`, `score`, `treatmentPlan`
  - Optional columns:
    - `anticipatedCompletionDate`, `completionDate`
    - `residualImpact`, `residualLikelihood`, `residualScore`

- 🔎 **Monitoring Tests (V2)**
  - Fetch from `/public/v2/workspaces/{workspaceId}/monitoring-tests`
  - Requires workspace ID (`1` if Multiple Product Support is off)
  - Export results to CSV

---

## 🚀 Setup

### 1. Clone or copy this repo
```bash
git clone <your-repo-url>
cd drata-streamlit-app

# 2. Install dependencies

It’s recommended to use a virtual environment.

bash
python3 -m venv venv
source venv/bin/activate   # on Mac/Linux
venv\Scripts\activate      # on Windows PowerShell

pip install -r requirements.txt

# 3. Run the app
bash
python3 -m streamlit run app.py


# Configuration
	•	API Key
Create in Drata with scopes for:
	•	Events (read)
	•	Vendors (read/write)
	•	Risks (create)
	•	Monitoring (read)
	•	Region
Pick your tenant’s region base URL:
	•	https://public-api.drata.com
	•	https://public-api.eu.drata.com
	•	https://public-api.apac.drata.com
	•	Workspace ID
	•	If Multiple Product Support is off: use 1
	•	Otherwise: retrieve via the Workspaces API