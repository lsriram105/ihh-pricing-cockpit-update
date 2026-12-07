# Solution architecture

```mermaid
flowchart LR
  U[Pricing and finance users] -->|Microsoft Entra sign-in| APP[Dash pricing cockpit
Azure App Service]
  APP -->|Managed identity / app registration| GRAPH[Microsoft Graph v1.0]
  GRAPH --> PR[SharePoint List
Pricing records]
  GRAPH --> SC[SharePoint List
Pricing scenarios]
  GRAPH --> AU[SharePoint List
Audit log]
  APP --> KV[Azure Key Vault
Secrets / configuration]
  ACR[Azure Container Registry] -->|Managed identity pull| APP
  DEV[GitHub / Azure DevOps] -->|Build and deploy| ACR
  PR --> APP
  SC --> APP
  APP -->|Create / update with timestamp| SC
  APP -->|Append-only event| AU
```

## Transaction pattern
1. Read pricing and scenario list items through Microsoft Graph.
2. Render benchmark, heatmap, scenario and approval views in Dash.
3. On submission, create the scenario record with UTC timestamp and role owner.
4. Append a separate audit-log item for every material action.
5. For updates, send `If-Match` with the list item ETag to prevent silent overwrites.
6. Use SharePoint version history as a second control layer; treat the dedicated audit list as the application activity record.
