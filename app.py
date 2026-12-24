"""AccessPass prototype (version 4): Inform, with early sketches of Identify and Improve.

Run with:  streamlit run app.py

Everything here is a prototype for an interview business case, not a UEFA product.
- Inform (the main demo) uses real, historical UEFA Women's EURO 2025 accessibility information.
- Identify and Improve are simple sketches of later stages. They use FICTIONAL data, labelled on screen.
"""

import json
import os
from collections import Counter
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

from accesspass import BARRIER_TYPES, PREFERENCES, ask, load_sources, resolve_venue, suggest_category

st.set_page_config(page_title="AccessPass prototype", page_icon=None, layout="centered")

HERE = Path(__file__).parent
data, chunks = load_sources()
VENUES = sorted({c.venue for c in chunks if c.venue != "All venues"})
ROUTES = json.loads((HERE / "data" / "routes.json").read_text(encoding="utf-8"))
DEMO = json.loads((HERE / "data" / "demo_reports.json").read_text(encoding="utf-8"))
SCENARIO = json.loads((HERE / "data" / "scenario.json").read_text(encoding="utf-8"))
URLS = {c.id: c.url for c in chunks}

# Colours chosen for contrast on white; every colour also has a text label.
COLOURS = {"recommended": "#0A6B4B", "walk": "#2B4FA8", "avoid": "#A8380C"}
LABELS = {"recommended": "Accessible option", "walk": "Walk", "avoid": "Avoid"}
POINT_COLOURS = {"start": "#0B1A3A", "stop": "#0A6B4B", "stadium": "#7A9A00", "info": "#5A6475"}
MAP_STYLE = os.environ.get("ACCESSPASS_MAP_STYLE", "carto-positron")

st.markdown(
    """
    <style>
    html, body, [class*="css"] { font-size: 18px; }
    .src { padding: 14px 18px; margin: 10px 0; background: #F1F4F8; color: #0B1A3A; border-radius: 10px; }
    .src small { color: #3D4757; }
    .src a { color: #1F4BB5; text-decoration: underline; }
    .tag { display: inline-block; background: #D6F25C; color: #0B1A3A; font-weight: 700; font-size: 14px;
           padding: 2px 10px; border-radius: 999px; margin-bottom: 6px; }
    .hist { background: #FFF4D6; color: #3B2E00; border: 2px solid #8A6A00; padding: 10px 14px; border-radius: 8px; }
    .fict { background: #FDE8E8; color: #5C1010; border: 2px solid #9B1C1C; padding: 10px 14px; border-radius: 8px;
            font-weight: 700; margin-bottom: 8px; }
    a:focus-visible, button:focus-visible { outline: 3px solid #1F4BB5 !important; outline-offset: 2px; }
    </style>
    """,
    unsafe_allow_html=True,
)


def ai_limits_box() -> None:
    with st.expander("What the AI does, and what it never does"):
        st.markdown(
            "**It does:** read your question in your language, find the matching official guidance, "
            "and summarise it with a link to the source.\n\n"
            "**It never:** plans a route, says a lift or tram is working right now, decides whether a route is safe, "
            "or decides which works should be done. If there is no source, it says so and points you to a person.\n\n"
            "**In this prototype:** the search step has been tested. The AI answer step is built but has not been "
            "tested yet, so it is switched off by default."
        )


def human_help() -> None:
    st.markdown("#### Talk to a person")
    st.markdown(
        "- **Accessibility volunteers** wear bibs with an accessibility icon, near the entrances and inside the stadium "
        "([UEFA source](%s)).\n"
        "- **SBB Accessibility Contact Center** (trains and station help): 0800 007 102 from Switzerland, "
        "+41 800 007 102 from abroad ([UEFA source](%s)).\n"
        "- **The home club's Disability Access Officer** would be listed here in a real service. "
        "This prototype has no verified contact, so none is shown."
        % (URLS["CH-ONSITE"], URLS["CH-SBB"])
    )
    st.caption(f"From {data['event']}. Historical: check before you travel.")


def show_route_map(venue_name: str) -> None:
    """Demo map of the accessible way in, drawn from UEFA's guidance (not live navigation)."""
    v = ROUTES["venues"].get(venue_name)
    if not v:
        return
    st.markdown(f"#### Getting there: {venue_name}")
    fig = go.Figure()
    for leg in v["legs"]:
        lon, lat = zip(*leg["path"])
        fig.add_trace(go.Scattermap(
            lon=lon, lat=lat, mode="lines", hoverinfo="text", text=leg["label"], showlegend=False,
            line=dict(width=7 if leg["status"] != "walk" else 4, color=COLOURS[leg["status"]]),
        ))
    pts = v["points"]
    fig.add_trace(go.Scattermap(
        lon=[p["lonlat"][0] for p in pts], lat=[p["lonlat"][1] for p in pts], mode="markers+text",
        marker=dict(size=[18 if p["kind"] == "stadium" else 12 for p in pts],
                    color=[POINT_COLOURS[p["kind"]] for p in pts]),
        text=[p["name"] for p in pts], textposition="top right", hoverinfo="text", showlegend=False,
        textfont=dict(size=13, color="#0B1A3A"),
    ))
    fig.update_layout(map=dict(style=MAP_STYLE, center=dict(lon=v["center"][0], lat=v["center"][1]), zoom=v["zoom"]),
                      margin=dict(l=0, r=0, t=0, b=0), height=380)
    st.plotly_chart(fig, use_container_width=True)
    for leg in v["legs"]:
        st.markdown(
            f"<span style='color:{COLOURS[leg['status']]};font-weight:700'>■ {LABELS[leg['status']]}:</span> "
            f"{leg['label']} <small>(<a href='{URLS.get(leg['source'], '#')}' target='_blank'>UEFA source</a>)</small>",
            unsafe_allow_html=True,
        )
    st.caption(ROUTES["note"])


# ---------------------------------------------------------------------------------------------
st.title("AccessPass")
st.write("**Inform. Identify. Improve.** Accessibility help for football supporters, in your own language.")
st.markdown(
    f"<div class='hist'><b>Historical data.</b> Answers come from UEFA's accessibility pages for "
    f"{data['event']}, checked on {data['accessed']}. They are not live and may be out of date. "
    "This is an interview prototype, not a UEFA service.</div>",
    unsafe_allow_html=True,
)

qp = st.query_params
tabs = st.tabs(["1. Inform: ask a question", "2. Identify: report a barrier", "3. Improve: barrier dashboard (demo)"])

# ---------------------------------------------------------------- 1. INFORM (main demo)
with tabs[0]:
    default_prefs = [p for p in qp.get("prefs", "").split("|") if p in PREFERENCES]
    with st.expander("My accessibility needs (optional)", expanded=bool(default_prefs)):
        st.caption("Used only to rank the information for you. Nothing is saved.")
        prefs = st.multiselect("Accessibility needs", list(PREFERENCES), default=default_prefs)

    examples = [
        "I use a wheelchair. Can I take the shuttle train to St. Jakob-Park?",
        "Voy con mi hijo autista a Berna. ¿Hay algo para ayudarle con el ruido?",
        "Je suis aveugle. Y a-t-il un commentaire audio à Sion ?",
        "Is there step-free access from Bern station to the Fan Zone?",
    ]
    choice = st.selectbox("Try an example question", ["(type your own)"] + examples)
    default_q = qp.get("q", "") if choice == "(type your own)" else choice
    question = st.text_area("Your question", value=default_q, height=90)
    col1, col2 = st.columns([2, 1])
    venue_opts = ["Any"] + VENUES
    qv = qp.get("venue", "Any")
    venue = col1.selectbox("Venue", venue_opts, index=venue_opts.index(qv) if qv in venue_opts else 0)
    use_ai = col2.toggle("AI answer", value=qp.get("ai", "0") == "1",
                         help="Off: show only the matching official passages. On: a short AI summary "
                              "(needs an API key; not yet tested).")
    disruption = st.toggle("Simulate a disruption (made-up example)", value=qp.get("sim", "0") == "1")

    if st.button("Ask AccessPass", type="primary") or "q" in qp:
        st.session_state["asked"] = True
    if st.session_state.get("asked") and question.strip():
        check = resolve_venue(question, venue)
        if check.status in ("conflict", "ambiguous"):
            picks = check.mentioned + ([venue] if venue != "Any" and venue not in check.mentioned else [])
            picked = st.session_state.get("picked")
            if picked not in picks:
                st.warning(check.message + " Nothing is shown until this is clear, so you don't get "
                           "guidance for the wrong stadium.")
                for p in picks:
                    if st.button(f"I mean {p}", key=f"pick-{p}"):
                        st.session_state["picked"] = p
                        st.rerun()
                st.stop()
            check = resolve_venue(picked, "Any")
        if check.status == "unknown":
            st.info(check.message)
            human_help()
            st.stop()
        use_venue = check.venue
        if check.mentioned and venue == "Any":
            st.caption(f"Showing information for **{use_venue}**, the stadium named in your question.")

        if disruption and use_venue == SCENARIO["venue"]:
            st.markdown(f"<div class='fict'>SIMULATED, NOT REAL: {SCENARIO['title']}.</div>", unsafe_allow_html=True)
            st.write(SCENARIO["detail"] + " " + SCENARIO["what_accesspass_does"])
            st.error("The usual accessible route below may not work today. AccessPass has no verified "
                     "alternative, so it won't guess one. Please talk to a person before you travel.")
            human_help()

        try:
            with st.spinner("Checking UEFA's accessibility information..."):
                result = ask(question, venue=use_venue, use_ai=use_ai, preferences=prefs)
        except Exception as exc:  # no credentials or no network: show the official passages instead
            msg = str(exc).lower()
            if "authentication" in msg or "api_key" in msg or "api key" in msg:
                st.info("No API key found, so the AI answer is off. Showing the official UEFA information instead.")
            else:
                st.warning("The AI answer is unavailable. Showing the official UEFA information instead.")
            result = ask(question, venue=use_venue, use_ai=False, preferences=prefs)

        if result.mode == "ai" and result.answer:
            st.subheader("Answer")
            st.markdown(result.answer)
            st.caption("Written by AI from the sources below. Not live information.")

        if use_venue != "Any":
            show_route_map(use_venue)

        st.subheader("Sources used" if result.mode == "ai" else "Matching official information")
        if not result.passages:
            st.info("No verified information found for this question.")
        for c in result.passages:
            st.markdown(
                f"<div class='src'><span class='tag'>{c.venue}</span><br><b>{c.topic}</b><br>{c.text}<br>"
                f"<small>Source: <a href='{c.url}' target='_blank'>UEFA accessibility page</a> · "
                f"{data['event']} · checked {data['accessed']}</small></div>",
                unsafe_allow_html=True,
            )
        human_help()
    ai_limits_box()

# ---------------------------------------------------------------- 2. IDENTIFY (sketch)
if "reports" not in st.session_state:
    st.session_state["reports"] = []

with tabs[1]:
    st.subheader("Report an accessibility barrier")
    st.write("Tell us about something that made your journey to the match harder. "
             "A person checks every report before anything is done with it.")
    st.caption("Demo: reports stay in this browser session only. Please don't include names, faces or health details.")
    with st.form("report"):
        r_venue = st.selectbox("Which stadium?", VENUES)
        r_where = st.text_input("Where was it? (for example: crossing outside the tram stop)")
        r_text = st.text_area("What was the problem? Any language is fine.")
        r_type = st.selectbox("Type of barrier", ["Not sure: suggest one"] + list(BARRIER_TYPES) + ["Something else"])
        r_photo = st.file_uploader("Photo (optional)", type=["jpg", "jpeg", "png"], help="In this demo the photo is not saved.")
        sent = st.form_submit_button("Send report")
    if sent:
        if not r_where.strip() or not r_text.strip():
            st.error("Please say where the barrier was and what the problem was.")
        else:
            cat, note = r_type, ""
            if r_type.startswith("Not sure"):
                cat = suggest_category(r_text + " " + r_where) or "Something else"
                note = (f" Suggested type: **{cat}**. In this demo the suggestion uses simple keyword rules; "
                        "a person would always confirm it.")
            st.session_state["reports"].append({"venue": r_venue, "area": r_where.strip(), "type": cat, "status": "Reported"})
            st.success("Thank you. Your report has been added to the demo dashboard as 'Reported'." + note)

# ---------------------------------------------------------------- 3. IMPROVE (sketch)
with tabs[2]:
    st.subheader("Barrier dashboard")
    st.markdown(f"<div class='fict'>{DEMO['note']}</div>", unsafe_allow_html=True)
    reports = DEMO["reports"] + st.session_state["reports"]
    dv = st.selectbox("Stadium", sorted({r["venue"] for r in reports}), key="dash_v")
    rs = [r for r in reports if r["venue"] == dv]
    counts = Counter(r["status"] for r in rs)
    for col, s in zip(st.columns(4), DEMO["statuses"]):
        col.metric(s, counts.get(s, 0))
    with st.expander("What the statuses mean"):
        for s, meaning in DEMO["statuses"].items():
            st.markdown(f"- **{s}:** {meaning}")

    st.markdown("#### Where barriers keep coming up (fictional)")
    by_area = Counter(r["area"] for r in rs)
    areas = [a for a, _ in by_area.most_common()][::-1]
    fig = go.Figure(go.Bar(x=[by_area[a] for a in areas], y=areas, orientation="h", marker_color="#0B1A3A",
                           text=[by_area[a] for a in areas], textposition="outside"))
    fig.update_layout(height=60 + 42 * len(areas), margin=dict(l=10, r=30, t=10, b=10),
                      xaxis_title="Reports (fictional)", plot_bgcolor="white")
    st.plotly_chart(fig, use_container_width=True)
    by_type = Counter(r["type"] for r in rs)
    st.table([{"Barrier type": t, "Reports": n,
               "Checked on site": sum(1 for r in rs if r["type"] == t and r["status"] != "Reported")}
              for t, n in by_type.most_common()])
    st.write("Only grouped information is shown. Validated findings would go to the club, the city and the "
             "transport operator, who own the streets and stops and decide what, if anything, to fix.")
