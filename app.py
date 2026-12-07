import os
from datetime import datetime, timezone
import pandas as pd
import plotly.graph_objects as go
from dash import Dash, dcc, html, Input, Output, State, dash_table, no_update
import dash_bootstrap_components as dbc
from sharepoint_client import SharePointClient

DATA_DIR = os.getenv("DATA_DIR", "data")
DEMO_MODE = os.getenv("DEMO_MODE", "true").lower() == "true"
sp = SharePointClient(demo_mode=DEMO_MODE, data_dir=DATA_DIR)
NAVY, BLUE, CYAN, YELLOW = "#005B8E", "#00A7D8", "#DDF5FB", "#FBC02D"
GREEN, RED, INK, MUTED = "#18864B", "#C94444", "#17324A", "#607284"
CARD, GRID = "#FFFFFF", "#E8EEF3"


def load_data():
    p = sp.read_pricing_records().copy()
    s = sp.read_scenarios().copy()
    a = sp.read_audit_log().copy()
    required = ["Month", "HospitalName", "HospitalID", "ProcedureName", "ProcedureID",
                "Region", "ListPriceRM", "NetworkBenchmarkRM", "GapPct", "MonthlyVolume", "DataQualityStatus"]
    missing = [c for c in required if c not in p.columns]
    if missing:
        raise ValueError(f"Pricing data missing columns: {', '.join(missing)}")
    p["Month"] = pd.to_datetime(p["Month"], errors="coerce")
    for col in ["ListPriceRM", "NetworkBenchmarkRM", "GapPct", "MonthlyVolume"]:
        p[col] = pd.to_numeric(p[col], errors="coerce")
    return p, s, a


def latest_frame(pricing):
    if pricing.empty or pricing["Month"].isna().all():
        return pricing.iloc[0:0].copy()
    return pricing.loc[pricing["Month"].eq(pricing["Month"].max())].copy()


def money(value):
    if pd.isna(value):
        return "N/A"
    return f"RM{value/1000:,.1f}k" if abs(value) >= 1000 else f"RM{value:,.0f}"


def card(title, value, foot="", icon="●", accent=BLUE):
    return dbc.Card(dbc.CardBody([
        html.Div([html.Span(icon, style={"color": accent}), html.Span(title, className="metric-label")],
                 className="d-flex gap-2 align-items-center"),
        html.Div(value, className="metric-value"), html.Div(foot, className="metric-foot")
    ]), className="metric-card h-100")


def pill(text, tone="blue"):
    bg, fg = {"blue": (CYAN, NAVY), "green": ("#E2F4E9", GREEN),
              "yellow": ("#FFF4CC", "#885F00"), "grey": ("#EDF1F4", MUTED)}[tone]
    return html.Span(text, style={"background": bg, "color": fg, "borderRadius": "999px",
                                  "padding": "5px 10px", "fontSize": "12px", "fontWeight": 700})


def base_layout(fig, title, subtitle=None, height=365):
    fig.update_layout(height=height, margin=dict(l=20, r=24, t=70, b=35),
                      paper_bgcolor=CARD, plot_bgcolor=CARD,
                      font=dict(family="Segoe UI, Arial", color=INK, size=12),
                      title=dict(text=title, x=.02, xanchor="left", font=dict(size=17, color=INK)),
                      hoverlabel=dict(bgcolor="white", font_size=12), showlegend=False)
    if subtitle:
        fig.add_annotation(x=.02, y=1.08, xref="paper", yref="paper", text=subtitle,
                           showarrow=False, font=dict(size=11, color=MUTED), xanchor="left")
    return fig


def benchmark_figure(df, procedure, selected_hospital=None):
    d = df.loc[df["ProcedureName"].eq(procedure)].dropna(subset=["ListPriceRM"]).sort_values("ListPriceRM")
    if d.empty:
        return base_layout(go.Figure(), "Hospital price benchmark", "No data for selection")
    fig = go.Figure(go.Scatter(x=d["ListPriceRM"], y=d["HospitalName"], mode="markers+text",
                               text=[money(x) for x in d["ListPriceRM"]], textposition="middle right",
                               marker=dict(size=12, color=[YELLOW if h == selected_hospital else NAVY for h in d["HospitalName"]],
                                           line=dict(color="white", width=1.5)),
                               hovertemplate="%{y}<br>Price: RM%{x:,.0f}<extra></extra>"))
    benchmarks = d["NetworkBenchmarkRM"].dropna()
    if not benchmarks.empty:
        bench = float(benchmarks.median())
        fig.add_vline(x=bench, line_color=BLUE, line_width=2, line_dash="dash")
        fig.add_annotation(x=bench, y=1.03, xref="x", yref="paper",
                           text=f"Network benchmark {money(bench)}", showarrow=False,
                           font=dict(size=11, color=BLUE), yanchor="bottom")
    lo, hi = float(d["ListPriceRM"].min()), float(d["ListPriceRM"].max())
    spread = max((hi - lo) * .15, max(abs(hi), 1) * .08)
    fig.update_xaxes(range=[lo - spread, hi + spread * 2], tickprefix="RM", tickformat=",.0f",
                     gridcolor=GRID, zeroline=False, title=None)
    fig.update_yaxes(gridcolor="rgba(0,0,0,0)", title=None, automargin=True)
    return base_layout(fig, "Hospital price benchmark", f"{procedure} • latest period", 380)


def heatmap_figure(df):
    preferred = ["Knee replacement", "Coronary stent", "MRI scan", "Normal delivery", "Cataract surgery"]
    procedures = [x for x in preferred if x in df["ProcedureName"].values]
    if not procedures:
        procedures = sorted(df["ProcedureName"].dropna().unique().tolist())[:5]
    regions = [x for x in ["Central", "North", "South", "East"] if x in df["Region"].values]
    if not regions:
        regions = sorted(df["Region"].dropna().unique().tolist())
    if not procedures or not regions:
        return base_layout(go.Figure(), "Regional price-position heatmap", "No data available", 380)
    pivot = df.pivot_table(index="ProcedureName", columns="Region", values="GapPct", aggfunc="median")
    pivot = pivot.reindex(index=procedures, columns=regions)
    txt = [["–" if pd.isna(v) else f"{v:+.0f}%" for v in row] for row in pivot.values]
    fig = go.Figure(go.Heatmap(z=pivot.values, x=regions, y=procedures, text=txt,
                               texttemplate="%{text}", zmin=-12, zmax=12, zmid=0,
                               colorscale=[[0, "#56B5D8"], [.42, "#DDE7ED"], [.58, "#F2EEE1"], [1, YELLOW]],
                               showscale=False, xgap=5, ygap=5,
                               hovertemplate="%{y}<br>%{x}: %{text}<extra></extra>"))
    fig.update_xaxes(side="top", tickfont=dict(size=11, color=MUTED), title=None)
    fig.update_yaxes(tickfont=dict(size=11), title=None, automargin=True, autorange="reversed")
    return base_layout(fig, "Regional price-position heatmap", "Median gap vs network benchmark", 380)


def trend_figure(pricing, hospital, procedure):
    d = pricing.loc[pricing["HospitalName"].eq(hospital) & pricing["ProcedureName"].eq(procedure)].sort_values("Month")
    fig = go.Figure()
    if not d.empty:
        fig.add_trace(go.Scatter(x=d["Month"], y=d["ListPriceRM"], mode="lines",
                                 line=dict(color=NAVY, width=3), name="Hospital"))
        fig.add_trace(go.Scatter(x=d["Month"], y=d["NetworkBenchmarkRM"], mode="lines",
                                 line=dict(color=BLUE, width=2, dash="dash"), name="Network"))
    fig.update_xaxes(gridcolor=GRID, title=None)
    fig.update_yaxes(gridcolor=GRID, tickprefix="RM", tickformat=",.0f", title=None)
    fig = base_layout(fig, "Price evolution", f"{hospital or 'Select hospital'} • {procedure or 'Select procedure'}", 330)
    fig.update_layout(showlegend=True, legend=dict(orientation="h", y=1.10, x=1, xanchor="right"))
    return fig


def side_nav():
    links = [("▦", "Network overview", "/"), ("↔", "Hospital benchmark", "/benchmark"),
             ("◇", "Pricing opportunities", "/opportunities"), ("◫", "Scenario analysis", "/scenario")]
    return html.Div([
        html.Div([html.Div("IHH", className="brand-mark"),
                  html.Div([html.Div("Pricing"), html.Div("Management Cockpit")], className="brand-text")],
                 className="brand-row"),
        html.Div("PRICING INTELLIGENCE", className="nav-section"),
        dbc.Nav([dbc.NavLink([html.Span(icon, className="nav-icon"), title], href=url, active="exact")
                 for icon, title, url in links], vertical=True, pills=True),
        html.Div("GOVERNANCE", className="nav-section mt-4"),
        dbc.Nav([dbc.NavLink([html.Span("✓", className="nav-icon"), "Approvals & audit"],
                             href="/approvals", active="exact")], vertical=True, pills=True),
        html.Div([html.Div("DATA SOURCE", className="nav-mini"),
                  html.Div("Demo dataset" if DEMO_MODE else "SharePoint Lists", className="text-white small fw-semibold"),
                  html.Div("Synthetic data" if DEMO_MODE else "Microsoft Graph", className="nav-caption")],
                 className="nav-footer")
    ], className="sidebar")


def filters():
    return dbc.Card(dbc.CardBody(dbc.Row([
        dbc.Col([html.Label("Region", className="filter-label"),
                 dcc.Dropdown(id="region-filter", clearable=False, className="pro-dropdown")], md=3),
        dbc.Col([html.Label("Hospital", className="filter-label"),
                 dcc.Dropdown(id="hospital-filter", clearable=False, className="pro-dropdown")], md=3),
        dbc.Col([html.Label("Procedure", className="filter-label"),
                 dcc.Dropdown(id="procedure-filter", clearable=False, className="pro-dropdown")], md=4),
        dbc.Col([html.Label(" ", className="filter-label d-block"),
                 dbc.Button("↻ Refresh data", id="refresh-btn", color="primary", className="w-100 refresh-btn")], md=2)
    ], className="g-3")), className="filter-card mb-4")


def header(title, subtitle):
    return html.Div([
        html.Div([html.H2(title, id="page-title", className="page-title"), html.Div(subtitle, id="page-subtitle", className="page-subtitle")]),
        html.Div([pill("Illustrative"), html.Span(id="last-refresh", className="refresh-text")],
                 className="d-flex gap-2 align-items-center")
    ], className="page-header d-flex justify-content-between align-items-start")


def graph(graph_id):
    return dbc.Card(dcc.Graph(id=graph_id, config={"displayModeBar": False, "responsive": True}), className="chart-card")


def overview_page():
    return html.Div([
        html.Div(id="overview-kpis", className="mb-4"),
        dbc.Row([dbc.Col(graph("overview-benchmark"), lg=7), dbc.Col(graph("overview-heatmap"), lg=5)], className="g-4"),
        dbc.Row([dbc.Col(dbc.Card(dbc.CardBody([html.Div("Selected opportunity", className="section-label"),
                                               html.Div(id="selected-position")]), className="insight-card h-100"), lg=5),
                 dbc.Col(graph("overview-trend"), lg=7)], className="g-4 mt-1")
    ], id="page-overview")


def simple_page(kind):
    return html.Div(dbc.Row([
        dbc.Col(graph(f"{kind}-main"), lg=8),
        dbc.Col(dbc.Card(dbc.CardBody([html.Div("Decision support", className="section-label"),
                                       html.Div(id=f"{kind}-detail")]), className="insight-card h-100"), lg=4)
    ], className="g-4"), id=f"page-{kind}", style={"display": "none"})


def scenario_page():
    return html.Div([
        html.Div(id="scenario-hero", className="mb-4"),
        dbc.Row([
            dbc.Col([
                dbc.Card(dbc.CardBody([
                    html.Div([html.Div("SCENARIO CONTROL", className="section-label"), pill("Directional")],
                             className="d-flex justify-content-between"),
                    html.Div("Proposed price adjustment", className="scenario-heading mt-3"),
                    html.Div("Move the slider to test a pricing scenario", className="insight-subtitle mb-3"),
                    dcc.Slider(-10, 15, 1, value=3, id="scenario-adjustment",
                               marks={-10: "-10%", 0: "0%", 5: "+5%", 10: "+10%", 15: "+15%"},
                               tooltip={"placement": "bottom", "always_visible": True}),
                    html.Div(id="scenario-summary", className="mt-4")
                ]), className="scenario-card mb-4"),
                dbc.Card(dbc.CardBody([html.Div("RECOMMENDATION", className="section-label"),
                                       html.Div(id="scenario-recommendation", className="mt-3")]), className="scenario-card")
            ], lg=5),
            dbc.Col([
                html.Div(graph("scenario-trend"), className="mb-4"),
                dbc.Card(dbc.CardBody([
                    html.Div("SUBMIT FOR CONTROLLED REVIEW", className="section-label"),
                    html.Label("Business rationale", className="filter-label mt-3"),
                    dbc.Textarea(id="scenario-rationale", placeholder="Summarize the business rationale...", rows=3),
                    html.Div([dbc.Button("Submit for review", id="submit-scenario", color="primary",
                                         className="scenario-submit"),
                              html.Div(id="submit-message", className="flex-grow-1")],
                             className="d-flex gap-3 align-items-center mt-3")
                ]), className="scenario-card")
            ], lg=7)
        ], className="g-4")
    ], id="page-scenario", style={"display": "none"})


def approvals_page():
    return html.Div([
        html.Div(id="approval-kpis", className="mb-4"),
        dbc.Card(dbc.CardBody([html.Div("Scenario queue", className="section-label mb-3"),
                               html.Div(id="scenario-table")]), className="table-card mb-4"),
        dbc.Card(dbc.CardBody([html.Div("Recent activity", className="section-label mb-3"),
                               html.Div(id="audit-table")]), className="table-card")
    ], id="page-approvals", style={"display": "none"})


app = Dash(__name__, external_stylesheets=[dbc.themes.BOOTSTRAP], suppress_callback_exceptions=False)
server = app.server
app.layout = dbc.Container(fluid=True, className="app-shell", children=[
    dcc.Location(id="url"), dcc.Store(id="refresh-token", data=0),
    dbc.Row([
        dbc.Col(side_nav(), width=2, className="p-0 sidebar-col"),
        dbc.Col(html.Div([
            header("Network overview", "Cross-hospital pricing performance and opportunity monitoring"),
            filters(), html.Div(id="data-error"),
            overview_page(), simple_page("benchmark"), simple_page("opportunities"),
            scenario_page(), approvals_page()
        ], className="content-area"), width=10, className="p-0")
    ], className="g-0")
])

PAGES = ["overview", "benchmark", "opportunities", "scenario", "approvals"]
PAGE_TITLES = {
    "overview": ("Network overview", "Cross-hospital pricing performance and opportunity monitoring"),
    "benchmark": ("Hospital benchmark", "Compare procedure prices across hospitals and the network reference"),
    "opportunities": ("Pricing opportunities", "Prioritize material gaps for review"),
    "scenario": ("Scenario simulator", "Test a pricing change, quantify the impact and prepare a governed recommendation"),
    "approvals": ("Approvals & audit", "Controlled pricing decisions with timestamped activity history")
}

# All page components stay mounted. Only their visibility changes.
@app.callback(
    Output("page-overview", "style"), Output("page-benchmark", "style"),
    Output("page-opportunities", "style"), Output("page-scenario", "style"),
    Output("page-approvals", "style"),
    Output("last-refresh", "children"),
    Input("url", "pathname"), Input("refresh-token", "data")
)
def show_page(path, _):
    page = {"/": "overview", "/benchmark": "benchmark", "/opportunities": "opportunities",
            "/scenario": "scenario", "/approvals": "approvals"}.get(path, "overview")
    return (*({} if p == page else {"display": "none"} for p in PAGES),
            f"Updated {datetime.now().strftime('%H:%M')}")

# Header is fixed in layout; update its text via a separate callback.
@app.callback(Output("page-title", "children"), Output("page-subtitle", "children"), Input("url", "pathname"))
def update_heading(path):
    page = {"/": "overview", "/benchmark": "benchmark", "/opportunities": "opportunities",
            "/scenario": "scenario", "/approvals": "approvals"}.get(path, "overview")
    return PAGE_TITLES[page]

@app.callback(Output("refresh-token", "data"), Input("refresh-btn", "n_clicks"),
              State("refresh-token", "data"), prevent_initial_call=True)
def refresh_data(_, token):
    return (token or 0) + 1

@app.callback(Output("region-filter", "options"), Output("region-filter", "value"),
              Output("procedure-filter", "options"), Output("procedure-filter", "value"),
              Output("data-error", "children"), Input("refresh-token", "data"),
              State("region-filter", "value"), State("procedure-filter", "value"))
def populate_filters(_, current_region, current_procedure):
    try:
        latest = latest_frame(load_data()[0])
        rs = sorted(latest["Region"].dropna().unique().tolist())
        ps = sorted(latest["ProcedureName"].dropna().unique().tolist())
        if not rs or not ps:
            return [], None, [], None, dbc.Alert("No pricing records found in the latest period.", color="warning")
        region = current_region if current_region in rs else rs[0]
        proc = current_procedure if current_procedure in ps else ("Knee replacement" if "Knee replacement" in ps else ps[0])
        return rs, region, ps, proc, ""
    except Exception as exc:
        return [], None, [], None, dbc.Alert(f"Unable to load demo data: {exc}", color="danger")

@app.callback(Output("hospital-filter", "options"), Output("hospital-filter", "value"),
              Input("region-filter", "value"), Input("refresh-token", "data"),
              State("hospital-filter", "value"))
def populate_hospitals(region, _, current_hospital):
    if not region:
        return [], None
    try:
        latest = latest_frame(load_data()[0])
        hospitals = sorted(latest.loc[latest["Region"].eq(region), "HospitalName"].dropna().unique().tolist())
        return hospitals, current_hospital if current_hospital in hospitals else (hospitals[0] if hospitals else None)
    except Exception:
        return [], None


def selection_detail(latest, hospital, procedure, heading="Selected opportunity"):
    row = latest.loc[latest["HospitalName"].eq(hospital) & latest["ProcedureName"].eq(procedure)]
    if row.empty:
        return html.Div("Select a hospital and procedure.")
    r = row.iloc[0]
    gap = r["GapPct"]
    gap_text = f"{gap:+.1f}%" if pd.notna(gap) else "N/A"
    action = "Review potential headroom" if pd.notna(gap) and gap < -5 else (
        "Review market premium" if pd.notna(gap) and gap > 5 else "Maintain / monitor")
    tone = "yellow" if pd.notna(gap) and abs(gap) > 5 else "grey"
    return html.Div([
        html.Div(heading, className="section-label"),
        html.Div(procedure, className="insight-title mt-3"),
        html.Div(hospital, className="insight-subtitle"),
        html.Div([html.Div([html.Span("Current price", className="insight-label"),
                            html.Strong(money(r["ListPriceRM"]))]),
                  html.Div([html.Span("Gap vs network", className="insight-label"),
                            html.Strong(gap_text)])], className="d-flex justify-content-between my-3"),
        pill(action, tone),
        html.Div("Directional signal only • management validation required", className="insight-note mt-3")
    ])

@app.callback(
    Output("overview-kpis", "children"), Output("overview-benchmark", "figure"),
    Output("overview-heatmap", "figure"), Output("overview-trend", "figure"),
    Output("selected-position", "children"), Output("benchmark-main", "figure"),
    Output("benchmark-detail", "children"), Output("opportunities-main", "figure"),
    Output("opportunities-detail", "children"),
    Input("hospital-filter", "value"), Input("procedure-filter", "value"),
    Input("refresh-token", "data")
)
def update_dashboard(hospital, procedure, _):
    blank = go.Figure()
    if not hospital or not procedure:
        return "", blank, blank, blank, "", blank, "", blank, ""
    pricing, _, _ = load_data()
    latest = latest_frame(pricing)
    completeness = latest["DataQualityStatus"].eq("Validated").mean() * 100 if len(latest) else 0
    opp = int(latest["GapPct"].lt(-5).sum())
    kpis = dbc.Row([
        dbc.Col(card("Hospitals covered", str(latest["HospitalID"].nunique()), "Network facilities", "◆"), md=3),
        dbc.Col(card("Procedures monitored", str(latest["ProcedureID"].nunique()), "Across specialties"), md=3),
        dbc.Col(card("Validated records", f"{completeness:.0f}%", "Latest period", "✓", GREEN), md=3),
        dbc.Col(card("Opportunities for review", str(opp), "Below benchmark threshold", "▲", YELLOW), md=3)
    ], className="g-3")
    benchmark = benchmark_figure(latest, procedure, hospital)
    heatmap = heatmap_figure(latest)
    trend = trend_figure(pricing, hospital, procedure)
    detail = selection_detail(latest, hospital, procedure)
    return kpis, benchmark, heatmap, trend, detail, benchmark, detail, heatmap, detail

@app.callback(
    Output("scenario-hero", "children"), Output("scenario-summary", "children"),
    Output("scenario-recommendation", "children"), Output("scenario-trend", "figure"),
    Input("scenario-adjustment", "value"), Input("hospital-filter", "value"),
    Input("procedure-filter", "value"), Input("refresh-token", "data")
)
def scenario_calc(adj, hospital, procedure, _):
    if adj is None or not hospital or not procedure:
        return "", "", "", go.Figure()
    pricing, _, _ = load_data()
    latest = latest_frame(pricing)
    row = latest.loc[latest["HospitalName"].eq(hospital) & latest["ProcedureName"].eq(procedure)]
    if row.empty:
        return "", "", "", go.Figure()
    r = row.iloc[0]
    current, bench, volume = float(r["ListPriceRM"]), float(r["NetworkBenchmarkRM"]), float(r["MonthlyVolume"])
    new = current * (1 + adj / 100)
    impact = (new - current) * volume * 12
    new_gap = (new / bench - 1) * 100 if bench > 0 else float("nan")
    gap_text = f"{new_gap:+.1f}%" if pd.notna(new_gap) else "N/A"
    original_gap = f"{r['GapPct']:+.1f}%" if pd.notna(r["GapPct"]) else "N/A"
    hero = dbc.Row([
        dbc.Col(card("Current price", money(current), f"{original_gap} vs network", "●", NAVY), md=3),
        dbc.Col(card("Scenario price", money(new), f"{gap_text} vs network", "◆", BLUE), md=3),
        dbc.Col(card("Network benchmark", money(bench), "Reference point", "│", BLUE), md=3),
        dbc.Col(card("Illustrative annual impact", money(impact), "Price delta × monthly volume × 12",
                     "▲", GREEN if impact >= 0 else RED), md=3)
    ], className="g-3")
    direction = "Increase" if adj > 0 else "Decrease" if adj < 0 else "No change"
    summary = html.Div([
        html.Div([html.Div("Adjustment", className="insight-label"), html.Div(f"{adj:+.0f}%", className="scenario-big")]),
        html.Div([html.Div("Resulting gap", className="insight-label"), html.Div(gap_text, className="scenario-big")]),
        html.Div([html.Div("Direction", className="insight-label"), html.Div(direction, className="scenario-big")])
    ], className="scenario-summary-grid")
    if pd.notna(new_gap) and abs(new_gap) <= 5:
        title, rec, tone = "Moves into benchmark corridor", "Scenario is broadly in line with the benchmark. Validate local market context before approval.", "green"
    elif pd.notna(new_gap) and new_gap < -5:
        title, rec, tone = "Further headroom may remain", "Scenario remains below benchmark. Validate market context and patient sensitivity.", "yellow"
    else:
        title, rec, tone = "Premium position requires review", "Confirm differentiation and supporting evidence before approval.", "yellow"
    recommendation = html.Div([pill(title, tone), html.P(rec, className="recommendation-copy mt-3 mb-0"),
                               html.Div("Illustrative decision support • not an automated pricing recommendation",
                                        className="insight-note mt-3")])
    return hero, summary, recommendation, trend_figure(pricing, hospital, procedure)

@app.callback(Output("submit-message", "children"), Input("submit-scenario", "n_clicks"),
              State("scenario-adjustment", "value"), State("hospital-filter", "value"),
              State("procedure-filter", "value"), State("scenario-rationale", "value"),
              prevent_initial_call=True)
def submit(_, adj, hospital, procedure, rationale):
    if not rationale or not rationale.strip():
        return dbc.Alert("Add a rationale before submission.", color="warning")
    if hospital is None or procedure is None or adj is None:
        return dbc.Alert("Select a hospital, procedure and adjustment.", color="warning")
    now = datetime.now(timezone.utc).isoformat()
    try:
        sid = sp.create_scenario({"Title": f"{hospital} | {procedure}", "HospitalName": hospital,
                                  "ProcedureName": procedure, "ProposedAdjustmentPct": adj,
                                  "Rationale": rationale, "Status": "Under review", "Version": "v1.0",
                                  "SubmittedByRole": "Hospital pricing owner",
                                  "CurrentOwnerRole": "Hospital finance lead", "LastUpdatedUTC": now})
        sp.write_audit({"Title": f"{sid} submitted", "ScenarioID": sid, "Action": "Submitted",
                        "ChangedField": "Status", "OldValue": "Draft", "NewValue": "Under review",
                        "ChangedByRole": "Hospital pricing owner", "TimestampUTC": now, "Comment": rationale})
        return dbc.Alert(f"{sid} submitted for review and timestamped. Refresh to see it in approvals.", color="success")
    except Exception as exc:
        return dbc.Alert(f"Submission failed: {exc}", color="danger")


def make_table(df, columns, sort_col):
    for col in columns:
        if col not in df.columns:
            df[col] = None
    if sort_col in df.columns:
        df = df.sort_values(sort_col, ascending=False, na_position="last")
    return dash_table.DataTable(
        data=df[columns].head(12).fillna("").to_dict("records"),
        columns=[{"name": c, "id": c} for c in columns], page_size=8,
        style_table={"overflowX": "auto"},
        style_header={"backgroundColor": "#F4F7FA", "color": INK, "fontWeight": "600", "border": "0"},
        style_cell={"fontFamily": "Segoe UI", "fontSize": "12px", "padding": "10px",
                    "border": "0", "borderBottom": "1px solid #EEF2F5", "textAlign": "left"})

@app.callback(Output("approval-kpis", "children"), Output("scenario-table", "children"),
              Output("audit-table", "children"), Input("refresh-token", "data"))
def approval_update(_):
    _, s, a = load_data()
    statuses = s["Status"] if "Status" in s.columns else pd.Series(dtype=str)
    kpis = dbc.Row([
        dbc.Col(card("Draft", str(statuses.eq("Draft").sum())), md=3),
        dbc.Col(card("Under review", str(statuses.eq("Under review").sum()), accent=BLUE), md=3),
        dbc.Col(card("Approved", str(statuses.eq("Approved").sum()), accent=GREEN), md=3),
        dbc.Col(card("Published", str(statuses.eq("Published").sum()), accent=GREEN), md=3)
    ], className="g-3")
    st = make_table(s, ["ScenarioID", "HospitalName", "ProcedureName", "ProposedAdjustmentPct",
                        "Status", "Version", "LastUpdatedUTC"], "LastUpdatedUTC")
    at = make_table(a, ["AuditID", "ScenarioID", "Action", "ChangedField",
                        "ChangedByRole", "TimestampUTC"], "TimestampUTC")
    return kpis, st, at

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8050")),
            debug=os.getenv("DEBUG", "false").lower() == "true")
