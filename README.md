# AccessPass prototype (v4): Inform. Identify. Improve.

A small working prototype of AccessPass from the *Football Has No Limits* business case
(UEFA × Ottobock proposal). **It is an interview prototype, not a UEFA product.** It uses
public information from UEFA's Women's EURO 2025 accessibility pages for Bern, Basel and
Sion (a past tournament, July 2025, checked 20 December 2026), paraphrased into 14 short
passages in `data/sources.json`, each with its UEFA link.

AccessPass is meant to build on what UEFA already does (event accessibility guides,
disability access officers, audio description, AccessibAll, work with cities). It is not a
rival navigation app.

## What's in it

**1. Inform: ask a question**
- Type an accessibility question in your own words; optional accessibility needs
  (wheelchair user, limited walking, blind or partially sighted, Deaf, autistic or sensory
  needs, assistance dog) help rank the information. Nothing is saved.
- Venue check: if the question names a different stadium from the one selected (for example
  a Basel question with Sion selected), the app stops and asks which you mean. It never
  shows guidance for the wrong stadium. Unknown cities go straight to "talk to a person".
- Each answer card shows its source, the tournament and the date it was checked. A banner
  says the data is historical.
- "Simulate a disruption" shows a made-up scenario, clearly labelled SIMULATED, NOT REAL,
  where the app admits it has no verified alternative and points to a person.
- A demo route map (simplified lines, not navigation).
- Optional AI answer (off by default): Claude `claude-opus-5-5`, answers only from the
  passages, with server-side fallbacks enabled.

**2. Identify: report a barrier**
- A short form: stadium, where, what the problem was (any language), type of barrier
  (the app suggests one from keywords; a person confirms), optional photo.
- Demo only: reports stay in the browser session; photos are not saved.

**3. Improve: barrier dashboard (demo)**
- **Fictional demonstration data** (`data/demo_reports.json`), labelled as such on screen.
- Counts by status (reported, validated, priority, improved), where barriers keep coming up,
  and types. Only grouped information is shown. Cities, clubs and transport operators decide
  what to fix.

## Run it

```bash
pip install -r requirements.txt
streamlit run app.py
```

It runs without any AI credentials (the AI answer toggle is off by default). To try the AI
answer step:

```bash
ant auth login        # or set ANTHROPIC_API_KEY
```

If Claude Code warns that its own `/login` is expiring or has ended, run `/login` there first.

Useful links for a demo (add to the local address):
`?q=I use a wheelchair. Can I take the shuttle train to St. Jakob-Park?` and `&sim=1` for the
simulated disruption.

## Tests

```bash
python evaluate.py          # retrieval: 14 questions
python evaluate.py --v4     # venue safety (9) and barrier categories (5)
python -m pytest test_app.py  # 5 interface tests
```

## Testing summary

**Tested (December 2026)**
- Retrieval: 14 of 14 questions find the right passage in the top four.
- Venue safety: 9 of 9 (wrong-venue questions are stopped, aliases such as "Bâle" and
  "Wankdorf" work, unknown cities go to a person).
- Barrier categories: 5 of 5 keyword suggestions correct.
- Interface: 5 of 5 automated tests pass (wrong venue never shown silently; venue detected;
  simulated disruption labelled; unknown city goes to a person; report reaches the
  dashboard, which is labelled fictional).
- Accessibility: automated axe-core WCAG 2 A/AA check found 0 violations on the answer page
  and the dashboard; keyboard Tab order reaches every control; text contrast adjusted.

**Not tested**
- The AI answer step (no API key in the build environment). Run `python evaluate.py --ai`
  before showing it.
- Non-English questions without the AI step retrieve poorly (keyword search).
- No testing with disabled users or screen reader users yet.
- Route map positions are approximate.

**Future (only in a real pilot)**
- Current, verified data from UEFA, clubs and transport operators, with owners and update dates.
- Testing with disabled supporters who are paid for their time, and an independent
  accessibility audit.
- Real report storage with consent, minimal data, photo blurring and a data protection
  impact assessment.
- Any routing only with verified data and operator confirmation.

## Limits to say out loud

- Data is historical and may be out of date.
- Saying "I use a wheelchair" is health data under GDPR. The prototype stores nothing.
- Users must be told they are using AI (EU AI Act), and a person must always be one tap away.
- The AI never plans routes, judges safety, says a lift is working, or decides what gets fixed.
