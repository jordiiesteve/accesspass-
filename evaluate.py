"""Checks whether AccessPass finds the right official passage for real-style questions.

    python evaluate.py          # retrieval only, no AI, no credentials needed
    python evaluate.py --ai     # full pipeline: also prints the AI answers to read and judge

A question passes when the expected passage is among the top 4 retrieved.
"""

import sys

from accesspass import BM25, ask, load_sources

TESTS = [
    ("I use a wheelchair. Can I take the shuttle train to St. Jakob-Park?", "BASEL-ARRIVE"),
    ("Which entrance is accessible at St. Jakob-Park?", "BASEL-STADIUM"),
    ("Which lifts are the accessible entrances at Wankdorf?", "BERN-STADIUM"),
    ("Accessible bus from Bern station to Wankdorf stadium", "BERN-ARRIVE"),
    ("Is there step-free access from Bern station to the Fan Zone?", "BERN-FANZONE"),
    ("My son is autistic and noise is hard for him. Is there anything to help?", "CH-ONSITE"),
    ("Can I bring my guide dog?", "CH-MEDICAL"),
    ("Can my carer come with me for free?", "CH-TICKETS"),
    ("I need to bring medical equipment into the stadium", "CH-MEDICAL"),
    ("Is there audio description in Sion?", "SION-STADIUM"),
    ("How far is the bus stop from Stade de Tourbillon?", "SION-ARRIVE"),
    ("Who do I call to book assistance at the train station?", "CH-SBB"),
    ("Where can a taxi drop me at St. Jakob-Park?", "BASEL-ARRIVE"),
    ("What surface is the Barfüsserplatz fan zone?", "BASEL-FANZONE"),
]

# Questions in other languages: keyword search alone can't match these against
# English sources. The AI step translates them first, so run them with --ai.
MULTILINGUAL = [
    ("Voy con mi hijo autista a Berna. ¿Hay algo para ayudarle con el ruido?", "CH-ONSITE"),
    ("Je suis aveugle. Y a-t-il un commentaire audio à Sion ?", "SION-STADIUM"),
    ("Ich sitze im Rollstuhl. Kann ich den Shuttlezug zum St. Jakob-Park nehmen?", "BASEL-ARRIVE"),
]


def main(use_ai: bool) -> None:
    _, chunks = load_sources()
    index = BM25(chunks)
    passed = 0
    for q, expected in TESTS:
        ids = [c.id for c, _ in index.search(q, k=4)]
        ok = expected in ids
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'}  {q}\n      expected {expected}, got {ids}")
    print(f"\nRetrieval (English, no AI): {passed}/{len(TESTS)} found the right passage in the top 4.")

    if use_ai:
        print("\n--- Full pipeline, including other languages ---")
        for q, expected in TESTS[:3] + MULTILINGUAL:
            r = ask(q)
            ids = [c.id for c in r.passages]
            print(f"\nQ: {q}\nRetrieved: {ids} ({'PASS' if expected in ids else 'FAIL'}, expected {expected})")
            print(r.answer)


if __name__ == "__main__":
    main("--ai" in sys.argv)


# --------------------------------------------------------------------------
# Version 4 checks: venue safety, preferences and barrier categories (no AI needed)
# --------------------------------------------------------------------------
from accesspass import resolve_venue, suggest_category  # noqa: E402

VENUE_TESTS = [
    # (question, venue selected, expected status, expected venue)
    ("Can I take the shuttle train to St. Jakob-Park?", "Sion, Stade de Tourbillon", "conflict", "Any"),
    ("Can I take the shuttle train to St. Jakob-Park?", "Any", "ok", "Basel, St. Jakob-Park"),
    ("Can I take the shuttle train to St. Jakob-Park?", "Basel, St. Jakob-Park", "ok", "Basel, St. Jakob-Park"),
    ("Is there audio description in Sion?", "Bern, Stadion Wankdorf", "conflict", "Any"),
    ("Bus from Berne station to Wankdorf?", "Any", "ok", "Bern, Stadion Wankdorf"),
    ("Is Basel or Bern better for a wheelchair?", "Any", "ambiguous", "Any"),
    ("Is there a quiet room in Zurich?", "Any", "unknown", "Any"),
    ("Can I bring my guide dog?", "Any", "ok", "Any"),
    ("Can I bring my guide dog?", "Sion, Stade de Tourbillon", "ok", "Sion, Stade de Tourbillon"),
]

CATEGORY_TESTS = [
    ("The kerb at the crossing has no ramp", "Missing dropped kerb"),
    ("El ascensor de la estación no funcionaba", "Broken or missing lift"),
    ("Le trottoir est très abîmé, pavé cassé", "Uneven or broken pavement"),
    ("Path blocked by a fence and e-scooters", "Temporary obstruction"),
    ("Keine Schilder zum barrierefreien Eingang", "Missing or unclear signage"),
]


def v4_checks() -> None:
    ok = 0
    for q, sel, status, venue in VENUE_TESTS:
        r = resolve_venue(q, sel)
        good = r.status == status and r.venue == venue
        ok += good
        print(f"{'PASS' if good else 'FAIL'}  venue check: '{q}' with '{sel}' -> {r.status}, {r.venue}")
    print(f"Venue safety: {ok}/{len(VENUE_TESTS)}\n")
    ok = 0
    for text, cat in CATEGORY_TESTS:
        got = suggest_category(text)
        ok += got == cat
        print(f"{'PASS' if got == cat else 'FAIL'}  category: '{text}' -> {got}")
    print(f"Barrier categories (keyword rules): {ok}/{len(CATEGORY_TESTS)}")


if __name__ == "__main__" and "--v4" in sys.argv:
    v4_checks()
