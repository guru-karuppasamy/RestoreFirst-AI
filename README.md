# RestoreFirst AI 4.0 — Hackday 2.0 / DIS04

A self-contained infrastructure dependency and resource-constrained recovery simulator. Register your own exercise assets, create QR inspection links, analyze cascading outages, compare repair strategies, and record completed work.

**Simulation only.** No real-world emergency guidance. Use fictional or authorized non-sensitive inputs.

## Get the project

```bash
git clone https://github.com/guru-karuppasamy/RestoreFirst-AI.git
cd RestoreFirst-AI
python download_dataset.py
```

The original historical CSV is not committed. The download helper verifies the published source MD5. If the provider is unavailable, copy your original `India_Flood_Inventory_v3.csv` into `data/historical/` from the original V4 ZIP or download it manually from the [Zenodo record](https://zenodo.org/records/11275211).

## Start on Windows

1. Open the cloned repository or extracted ZIP folder.
2. Double-click **run.bat**. Leave the terminal open. First-time dependency installation and the dataset download (if not present) require internet.
3. Open **http://127.0.0.1:8003**.
4. Click **Load demo flood** (confirm replacing the exercise).

Python 3.11–3.13 recommended; tested on Python 3.12. No Node.js, paid API, external database, or frontend build needed. HTML, CSS and JavaScript are embedded to prevent the old stylesheet loading issue.

Manual PowerShell alternative:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe download_dataset.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8003
```

Linux/macOS: `./run.sh`. Use port 8003 instead of the earlier versions' ports.

## Three-step evaluator workflow

1. **Report damage**: Load the demonstration, see the seven fictional assets, and open a QR inspection. Physical damage is distinct from service disruption. For a custom exercise, click **New exercise** (clears inventory, reports and repair history), then **Add asset**. Register providers before assets that depend on them. Set repair access separately, along with illustrative weight, cost, duration and crews. Create up to 20 assets. Each receives a stable ID, unique QR link and initial unknown report.
2. **View network**: NetworkX generates a directed dependency graph from the registered functional edges. Solid arrows = service dependencies; dashed arrows = repair access. Toggle access links to declutter the graph. The status table explains each outage.
3. **Recovery plan**: Use total budget ₹200,000, 2 teams, 12 hours. Click Generate recovery plan. Compare strategies, move the timeline slider, and export JSON or print the report.

### Default demonstration results (before marking work completed)

| Strategy | Weighted available service-hours | Available by hour 12 | Repair cost |
|---|---:|---:|---:|
| Dependency-aware search | 216 | 6/7 | ₹160,000 |
| Lowest cost first | 80 | 1/7 | ₹110,000 |
| Shortest repair first | 216 | 6/7 | ₹160,000 |
| No repairs | 60 | 0/7 | ₹0 |

These metrics are deterministic for the fictional inputs. Weighted service-hours = sum over the planning horizon of each available asset's illustrative criticality weight. It is **not** literal people served or lives saved. Strategies use the same scheduler and constraints. The optimized result can tie conventional methods; the UI says so honestly.

The plan clears the road in hours 0–2 (₹40,000), then repairs power in hours 2–5 (₹120,000). Water, telecom, hospital and shelter regain normal operation when prerequisites work; drainage stays damaged. Telecom backup expires at hour 4 in the first simulation. Increase budget to ₹230,000 to schedule all three repairs and reach 7/7.

### Live exercise repair tracking

- In the generated plan, click **Mark completed** on the road clearing task, then confirm. The exercise records ₹40,000 as completed cost, updates the current graph and automatically replans against the remaining ₹160,000.
- The power repair completion becomes available after access is cleared. Mark it completed. The graph shows 6/7 available, total completed costs ₹160,000, and no additional affordable work at the original budget.
- Increase total budget to ₹230,000 and rerun. The drainage task can now be planned, then marked completed.
- SQLite stores the completion history, report changes and inventory. A revision guard prevents stale plan completion, repeat completion without a new damage report, and completion beyond current access or total exercise budget constraints.
- Each replan starts from a **fresh simulated hour zero** and a user-selected remaining horizon. Backup duration is the latest reported remaining hours, not a live clock; update inspections if backup has been consumed. The completion action records simulated physical repair and the graph models dependent service recovery; it is not field verification.

### QR reporting on a phone

1. Connect phone and laptop to the same trusted private Wi-Fi or hotspot.
2. Run `ipconfig` in Windows Command Prompt. Find the active Wi-Fi IPv4 address.
3. Click QR code for any asset and enter `http://YOUR_LAPTOP_IPV4:8003` (not localhost), then Update QR.
4. Scan the QR with your phone camera. Open the report, edit observed conditions, and save. Refresh or wait up to 8 seconds on the dashboard.
5. If LAN is unavailable, click **Open report here** to use the identical mobile form on the laptop. If Windows asks, allow the Python server only on the trusted private network. Do not disable the firewall or expose this demo to the internet.

## Architecture

```mermaid
flowchart TD
 A[Register assets and dependencies] --> B[SQLite inventory]
 B --> C[Generate QR codes]
 C --> D[Inspection report]
 D --> E[Latest conditions and history]
 E --> F[NetworkX functional graph]
 F --> G[Simulated availability and cascading failures]
 E --> H[Resource and access constraints]
 G --> I[Dependency-aware search and baseline strategies]
 H --> I
 I --> J[Plan + comparison + timeline]
 J --> K[Confirm simulated repair completion]
 K --> E
 K --> L[Completion ledger and remaining budget]
 L --> I
 M[Historical IFI flood CSV] --> N[Trained duration estimator]
 N --> J
```

- **FastAPI** validates inputs, produces mobile QR links and serves UI.
- **SQLite** persists registered assets, inspections, completion ledger and revision.
- **NetworkX** builds an acyclic directed service graph; access prerequisites are separate. The layered layout is calculated automatically.
- **Planner** enumerates earliest-feasible priority schedules and ordered subsets for up to seven damaged/blocked tasks. For larger cases it uses a bounded deterministic search (including the two baseline orders). It maximizes weighted available service-hours, then final weighted availability, then lower cost; no global optimality claim for larger cases or all possible schedules.
- **Gradient boosting regression** is trained in memory from the original downloaded historical flood dataset on first use. It estimates historical event-duration context, not repair duration, cost, damage or live conditions. Temporal holdout MAE was 1.60 days; the median baseline was comparable. See docs/DATA.md.
- **UI** uses embedded HTML/CSS/JS with responsive graph, QR form, timeline and comparison table.

## Test and inspect

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe train_model.py
```

See docs/test_results.txt and docs/browser_verification.txt. Reproduce the five synthetic strategy comparisons with `python evaluation/evaluate.py --project .`. See [evaluation/strategy_results.csv](evaluation/strategy_results.csv) and [evaluation/experiment_details.json](evaluation/experiment_details.json). Actual phone-to-Windows LAN connectivity still needs local testing.

## Limits

This is a single trusted-network exercise, not a production disaster command system. It has no authenticated officer accounts, geospatial routing, real asset verification, offline reporting, or live sensor/forecast feeds. Anyone on the local network can access/change the demo. Max 20 assets; existing graph edges are not edited in place, so register providers first and start a new exercise to change the network structure. No deletion of individual assets; resetting clears the entire exercise. Repairs use shared crews and assumed integer-hour durations. Backup covers modeled prerequisites in this simplification. The historical dataset is for private educational use; verify license/attribution before public redistribution.

## Render deployment (evaluation only)

Use the repository's `render.yaml` as a Render Blueprint, or create a free Python web service from its main branch:
- Build: `pip install -r requirements.txt`
- Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health check: `/health`
- Environment: `PYTHON_VERSION=3.12.12`, `RESTOREFIRST_REQUIRE_AUTH=1`, and a strong random `RESTOREFIRST_DEMO_PASSWORD` set privately in Render (generated by the Blueprint).

Open the HTTPS service URL, sign in as `judge` with the demo password, and load the demo flood. Share the login with authorized evaluators privately. Phone QR links use the hosted HTTPS origin and require the same login. Never enter real or sensitive infrastructure data. This is one shared fictional exercise; concurrent evaluators can change each other's state. Render's free instances may sleep and the local SQLite inventory is ephemeral on redeploy/restart. Export JSON to retain results.

The hosted app uses the exported, rounded predictions of the original trained regression model when the raw training CSV is absent. All 2,952 combinations of known state, cause and month are precomputed by `python export_model.py`; the original dataset is not required on the server or shipped to browsers. The historical model is unchanged.
