# AuthOps

**Prior-authorization operations, end to end: read the documents, catch denials before they happen, submit through any channel, and keep rules and playbooks current on their own.**

[![Live app](https://img.shields.io/badge/live%20app-open-28543E?style=for-the-badge)](https://akilan-silna-pa-agent.streamlit.app)
![tests](https://img.shields.io/badge/tests-155%20passing-28543E?style=for-the-badge)
![UI checks](https://img.shields.io/badge/UI%20checks-96%2F96-28543E?style=for-the-badge)
![data](https://img.shields.io/badge/data-synthetic%20only-9A9A9A?style=for-the-badge)

![AuthOps demo](docs/media/demo.gif)

**Accounts and roles:** sign in, choose patient, clinic or AI operations, and work on one shared workspace where every action shows up on every page, with "Next up" suggestions.

**Use it on a real document:** on *Try it on your document*, a patient or family can upload an insurance letter and get the
decision, dates, appeal deadline and next steps in plain English; a clinic can upload a treatment plan and see what to fix
before it goes to the payor. Claude reads the page; deterministic checks (NPI checksum, ICD-10 and CPT shape, dates,
signature) run alongside it, and every quote the AI returns is checked against the page. Nothing is stored.

**Reviewed by two engineers:** 26 findings across the agents, the X12 and FHIR channels, sessions and the document reader. Each one is fixed with a regression test, or listed as open: [docs/REVIEW_RESPONSE.md](docs/REVIEW_RESPONSE.md).

**Tried on real clinic paperwork:** a Brooklyn physical therapy clinic shared one patient file, de-identified before use. It exposed four real gaps: phone-photo OCR lost the referral reason, history codes were taken as the request's diagnosis, a referral was graded like a plan, and three insurances had no routing. All four are fixed and tested. See [docs/FIELD_FEEDBACK.md](docs/FIELD_FEEDBACK.md).

> Independent portfolio project by Akilan Manivannan. Not affiliated with or endorsed by Silna Health. The demos use synthetic patients, providers and payors.

## How a request moves

```mermaid
flowchart LR
    A[Fax / scan / PDF] -->|OCR + extraction| B(Structured request)
    B --> C{Payor rules}
    C -->|gap found| X[Fix before sending]
    C -->|ready| D[Approval outlook<br/>recommended units]
    D --> E{Channel}
    E -->|FHIR API| F[Payor]
    E -->|Browser agent| F
    E -->|Phone agent| F
    F -->|approved| G[Coverage monitor<br/>reauth timing]
    F -->|denied| H[Appeal packet<br/>or corrective fix]
    F -.->|decision stream| I[Policy drift monitor]
    I -.->|proposed rule| C
    J[Portal canary] -.->|self-healed playbook| E
```

## What it does

| | |
|---|---|
| 📄 **Reads documents** | OCR + field extraction with confidence; abstains when unsure. Long charts (12-150 pages) checked by a background agent that cites every page |
| 🛡️ **Prevents denials** | Payor rules block gaps before submission; an approval model recommends how many units to request |
| 🤖 **Submits anywhere** | Browser agent on four sandbox portals (pop-ups, iframes, MFA, lockouts), FHIR prior-auth API (R4 bundle validated in tests, Da Vinci PAS shape), HIPAA X12 278 request and response with clearinghouse envelope checks, phone IVR |
| 📡 **Stays current** | Detects unannounced payor rule changes from the decision stream; heals playbooks when a portal is redesigned |
| ⚖️ **Handles denials** | Triage: appeal with verified citations, corrective resubmission, or specialist review |
| 📈 **Earns autonomy** | Human QA share drops only while results hold; prompt changes pass a regression gate |
| 🧮 **Measures real use** | Every visit, tool used and "Was this right?" rating is stored; eight plain SQL reports (funnel, use by role, AI answers rated right, what people said was wrong, review-queue field errors) run on SQLite or Postgres and show on the AI Ops desk |

<p>
<img src="docs/media/signin.png" width="49%" alt="Sign-in page with the preview for patients, clinics and operations"/>
<img src="docs/media/today.png" width="49%" alt="A clinic's day: next steps and what needs attention"/>
<img src="docs/media/board.png" width="49%" alt="Every request on one board, from new document to clear for care"/>
<img src="docs/media/readiness.png" width="49%" alt="Readiness check with the approval outlook"/>
<img src="docs/media/runway.png" width="49%" alt="Authorizations by days of care left, with payor rule changes"/>
<img src="docs/media/letter.png" width="49%" alt="An insurance letter explained for a patient"/>
<img src="docs/media/x12.png" width="49%" alt="The same request as an X12 278, checked and answered by the test payor"/>
<img src="docs/media/usage.png" width="49%" alt="Usage and quality: SQL reports over real use and ratings of AI answers"/>
</p>

## Results

| | |
|---|---|
| **0 vs 5** | false passes, background document agent vs a single model call, on 30 charts up to 150 pages |
| **86.7%** | requests approved in full on first pass with the unit recommendation (37.9% asking for the clinical need) |
| **100%** | unit caps and new payor requirements detected, median 0 weeks after the change |
| **3 / 3** | submissions on a portal nobody configured by hand (auto-drafted playbook) |
| **96.0%** | fields read correctly from 160 faxes and scans, 0.5% wrong without a human check (91.8% and 1.3% before checksum and format-guided OCR repair) |
| **4 → 0** | wrong-data submissions with the turn validator when 25% of typed values are corrupted (0 false blocks in 40 clean runs) |
| **99.4%** | benefits-call fields correct with read-back (83.2% without) |
| **17 / 17** | appeal letters with every citation verified against the chart |
| **105 → 0** | wrong values shown as fact by the letter and plan reader, on 56 documents with real payor wording ("sixty (60) days", partial approvals, ranges next to a birth date), after two outside code reviews; 220 of 222 fields right, 2 left blank rather than guessed |

All numbers come from synthetic data and are reproducible. Methods, every table and the limits: **[docs/RESULTS.md](docs/RESULTS.md)** · design: **[docs/DESIGN.md](docs/DESIGN.md)** · operating it (new payor, new portal, error triage, review ramp, incidents, metric definitions): **[docs/RUNBOOK.md](docs/RUNBOOK.md)**.

## Run it

```bash
pip install -r requirements.txt && python -m playwright install chromium
python scripts/run_all.py          # full pipeline, writes reports/
streamlit run streamlit_app.py     # the app
```

`pytest -q` runs 155 tests, including real-browser runs on every sandbox portal.

```bash
python -m authops.analytics.reports            # the usage and AI-quality reports, from authops/analytics/queries/*.sql
```

## Reusable evaluation gate: authops-eval

The evaluation that gates AuthOps is packaged as a GitHub Action and command-line tool that any repo can use. It scores model predictions against a labelled gold set (accuracy, precision, coverage, silent error) and fails the job when quality drops or regresses against the last run:

```yaml
- uses: AkilanManivannanak/AuthOps@v1
  with:
    gold: eval/gold.jsonl
    predictions: eval/predictions.jsonl
    min-accuracy: "0.95"
    max-unsupported: "0"
```

No dependencies, an exit code for CI, and a per-field report on the run's summary page. Details: [evalgate/README.md](evalgate/README.md).

## Testing

Tested at three levels, from code up to the full user journey:

| Level | What is checked | Result |
|---|---|---|
| Code | `ruff` lint and `pytest`: extraction, payor rules, approval model, workspace actions, document reader, sessions and accounts, agent guard rails, X12 278 against a hand-written outside file, FHIR R4 schema, SQL reports, portal agents in a real browser | 161 / 161 pass |
| Pages | Every page and every tool on it, for each role (patient, clinic, operations): loads without errors, plain professional wording, load time | 35 / 35 views clean, slowest 4.1 s |
| Journeys | Recorded browser runs of real use, with each check shown on screen as it runs | 96 / 96 checks pass |

The recorded journeys:

1. **Accounts:** two people create separate accounts, sign out and back in, keep their own work, never see each other's; a wrong password is refused.
2. **Patient or family:** read an insurance letter, get the decision, deadline and next steps; the letter is kept and the next suggestion changes.
3. **Clinic team:** fix a request from the board, apply the recommended amount, send it; start a reauthorization; approve a payor rule. Every action shows up on the other pages (for example "need you today" 8 → 7, "waiting on a payor" 3 → 4).
4. **Operations:** the review queue first, then every AI Ops desk tab and every prior-authorization tool.
5. **Phone (390 px):** sign-in, the dashboard and the menu, with no sideways scrolling.
6. **Standards and quality:** a request goes out as an X12 278 that passes the envelope check; approvals and denials come back and are read correctly; a person marks a letter reading wrong, and the rating appears in the SQL reports on the AI Ops desk.
7. **Real clinic paperwork (de-identified, not in the repo):** a doctor's referral is recognised as a referral, the reason is found among the history codes, the request is routed to the primary plan for a dual-eligible patient, and a visit log's columns map to billing codes.
8. **Review fixes:** switching modes starts empty instead of reusing the last document; the unsigned sample plan is flagged; letter answers show the line they came from, with insurance terms in plain words; an account and all its data can be deleted.
9. **Tester steps:** the exact steps sent to testers, run first: three different sample letters, three ratings, each stored against its own document.

![Recorded UI test run, 8x speed](docs/media/ui_test_run.gif)

The run above (journeys 1 to 5) is played at 8x speed. Full-length video: [docs/media/ui_test_run.mp4](docs/media/ui_test_run.mp4) (6 min 25 s, download to watch).

Run the journeys yourself against a running app (each one records a video into `tests_ui/runs/`):

```bash
streamlit run streamlit_app.py --server.port 8611      # terminal 1
python tests_ui/run_all.py                              # terminal 2
AUTHOPS_URL=https://akilan-silna-pa-agent.streamlit.app python tests_ui/run_all.py   # or against the live app
```
