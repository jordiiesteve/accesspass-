"""Interface tests for the AccessPass prototype (no AI, no network needed).

    python -m pytest test_app.py -q
"""
from streamlit.testing.v1 import AppTest

BASEL_Q = "I use a wheelchair. Can I take the shuttle train to St. Jakob-Park?"


def run(q=None, venue=None, sim=False):
    at = AppTest.from_file("app.py", default_timeout=60)
    at.run()
    if q:
        at.text_area[0].set_value(q)
    if venue:
        sel = [s for s in at.selectbox if s.label == "Venue"][0]
        sel.set_value(venue)
    if sim:
        [t for t in at.toggle if t.label.startswith("Simulate")][0].set_value(True)
    at.run()
    [b for b in at.button if b.label == "Ask AccessPass"][0].click()
    at.run()
    return at


def texts(at):
    return " ".join([m.value for m in at.markdown] + [w.value for w in at.warning] + [c.value for c in at.caption]
                    + [e.value for e in at.error] + [i.value for i in at.info])


def test_wrong_venue_is_never_shown_silently():
    at = run(BASEL_Q, "Sion, Stade de Tourbillon")
    assert at.warning and "Which one do you mean" in at.warning[0].value
    t = texts(at)
    assert "Getting there" not in t and "Tourbillon is" not in t
    assert not any("Inside Stade de Tourbillon" in m.value for m in at.markdown)
    # choosing Basel shows Basel guidance only
    [b for b in at.button if b.label == "I mean Basel, St. Jakob-Park"][0].click()
    at.run()
    t = texts(at)
    assert "Getting there: Basel, St. Jakob-Park" in t
    assert "Stade de Tourbillon</span>" not in t


def test_venue_detected_from_question():
    at = run(BASEL_Q)
    t = texts(at)
    assert "Getting there: Basel, St. Jakob-Park" in t
    assert "NOT wheelchair accessible" in t
    assert "historical" in t.lower() or "Historical" in t


def test_simulated_disruption_is_labelled_and_points_to_people():
    at = run(BASEL_Q, sim=True)
    t = texts(at)
    assert "SIMULATED, NOT REAL" in t
    assert "Talk to a person" in t


def test_unknown_city_goes_to_a_person():
    at = run("Is there a quiet room in Zurich?")
    t = texts(at)
    assert "only has information for Basel, Bern and Sion" in t and "Talk to a person" in t


def test_report_and_dashboard():
    at = AppTest.from_file("app.py", default_timeout=60)
    at.run()
    at.text_input[0].set_value("Crossing outside the tram stop")
    [a for a in at.text_area if a.label.startswith("What was the problem")][0].set_value("The kerb has no ramp")
    [b for b in at.button if b.label == "Send report"][0].click()
    at.run()
    assert at.success and "Missing dropped kerb" in at.success[0].value
    assert any("FICTIONAL" in m.value for m in at.markdown)
