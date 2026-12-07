# IHH Pricing Cockpit – illustrative prototype

This package contains a runnable Plotly Dash prototype, synthetic pricing data for 17 hospitals, SharePoint/Microsoft Graph integration code, and an Azure deployment pattern. All data are synthetic.

## Quick start
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export DEMO_MODE=true
python app.py
```
Open `http://localhost:8050`.

## Demo tabs
- Network overview
- Hospital benchmark
- Pricing opportunities
- Scenario analysis
- Approvals & audit

## SharePoint Lists
Create three lists using `sharepoint_list_schemas.json`: PricingRecords, PricingScenarios, PricingAuditLog. The app reads list items through Microsoft Graph and creates new scenario and audit items. Set `DEMO_MODE=false` and populate the environment variables in `.env.example`.

### Permission model
For a pilot, prefer a dedicated Entra application with site-scoped permissions where your tenant governance allows it. Admin consent and IHH security review are required. The sample supports managed identity through `DefaultAzureCredential` or client-secret authentication for local development. Store secrets in Azure Key Vault, not in source code.

## Azure hosting
1. Build the Docker image.
2. Push to Azure Container Registry.
3. Deploy to Azure App Service for Containers.
4. Enable system-assigned managed identity for ACR pull and Key Vault access.
5. Configure App Service environment variables.
6. Add Microsoft Entra authentication at the App Service layer.
7. Set the App Service container port to `8050`.

## Production controls
- Use ETags and `If-Match` on updates.
- Append an audit item for every submit, return, approve and publish action.
- Keep SharePoint version history enabled.
- Do not let the app auto-approve prices.
- Use role-based workflow and least-privilege Graph permissions.
- Add retry handling, telemetry, retention policy and non-production testing before live use.

## Data files
- `pricing_history.csv`: 17 hospitals × 20 procedures × 24 months
- `bill_components.csv`: latest-month component splits
- `pricing_scenarios.csv`: workflow scenarios
- `audit_log.csv`: timestamped synthetic activity
- `hospitals.csv` and `procedures.csv`: reference masters
