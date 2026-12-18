# Argus AI

Argus is a single-user financial investigation dashboard for fictional INR payments. Import a CSV, inspect the reasons behind a risk score, trace account connections and save related payments in a case.

![Transaction review showing a ₹2,48,500 payment, risk score and connected accounts](docs/images/transaction-review.png)

The React dashboard talks to a FastAPI backend. PostgreSQL stores transactions, analyst notes and report snapshots. XGBoost scores payments, TreeSHAP explains individual predictions and NetworkX finds connections between accounts.

The model learns from simulated labels. Scores help prioritize review. A high score or an account loop alone cannot establish fraud.

## Run with Docker

Start Docker Desktop, then clone the repository and run both services.

```powershell
git clone https://github.com/iravindrasinh/project-argus.git
cd project-argus
docker compose up --build -d
```

Open [Argus](http://127.0.0.1:8020/). The first start creates a PostgreSQL database and loads 713 sample payments. `docker compose down` stops both services and keeps the database in a named volume.

## Run directly on Windows

If this folder already contains the virtual environment and frontend build, double-click `start.cmd`. For a new checkout, use Python 3.10 or 3.11 and Node.js 24.

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\start.cmd
```

Open [the local dashboard](http://127.0.0.1:8020/) and keep the terminal open. Press Ctrl+C to stop FastAPI. Rebuild with `npm.cmd --prefix frontend run build` after editing the React code.

For the direct Windows setup, `DATABASE_URL` in a local `.env` file selects an existing PostgreSQL database. Use a URL like `postgresql+psycopg://user:password@127.0.0.1:5432/argus`. With the variable unset, a new checkout uses SQLite in `argus.db`. A local installation with a project-specific cluster in `.local/postgres` starts that cluster on port 55432 through `start.cmd`. Docker and Windows each keep their own data. Run one on port 8020 at a time.

## Walk through a payment

1. In **Transactions**, search for `TX-87713`. The sender transferred ₹2,48,500 after four payments to four recipients in the preceding hour.
2. Compare **Signals** with **Model explanation**. The rules check fixed conditions such as an amount over the limit. SHAP shows how each input moved the model's estimate. The sender's earlier payment to this receiver can lower the estimate even when the amount raises it.
3. Open **View network**. Follow the links from AC-4821 to AC-1094, then AC-7360 and back. Check the individual payment times. A connection can come from an earlier transfer, so this path alone cannot show that the same money returned.
4. Click **Add to case**, give it a title and save an observation. Attach more payments from the transaction list. **Generate report** captures the evidence at that point. The TXT download is for reading, and the JSON includes exact inputs, scores, connections and notes. Use **Update report** after edits.
5. Try **Import CSV → Download sample CSV**. Upload the downloaded example, or change one amount to `oops` before uploading. The importer identifies rejected rows by number. Valid rows go to **My imports**, which has its own history and network. IDs must be unique across both datasets.

![Network view showing the return path from AC-4821 through AC-1094 and AC-7360, alongside individual transfers](docs/images/account-network.png)

A file accepts up to 5,000 rows and 2 MB. The imported ledger holds up to 10,000 payments. Use the six headers in the sample, positive amounts with up to two decimal places, and ISO timestamps. Missing offsets mean UTC. The UI shows India time. Reimporting an existing ID skips it. A backdated payment can change later scores, so the importer recalculates the history.

## How the model works

`backend/training.py` generates 40 days of fictional activity. Both models train on the first 32 days. The last eight days measure how well each model handles later payments. XGBoost supplies the dashboard score, and scikit-learn's logistic regression provides a comparison. Training runs on demand, with one model pair cached per server process.

`backend/features.py` calculates the amount, prior payment count, distinct recipients in the last hour, first-time receiver, time of day and ratio to the sender's previous average. Payments with the same timestamp cannot see one another. `backend/scoring.py` uses XGBoost's native TreeSHAP calculation, represents the result as a SHAP explanation and returns each signed contribution in log-odds. The rules run separately. `backend/relationships.py` uses NetworkX to find repeated payments and directed return paths of up to four transfers.

On the **Model** page, precision asks how many alerts matched the simulated review label. Recall asks how many labelled payments the system found. The dashboard flags scores from 50 and highlights scores from 70 as high risk. The thresholds are demo choices.

### Evaluation on simulated payments

The v1.0 run used 5,726 payments for training and 1,349 for testing. Of the test payments, 218 carried the review label.

| Model | Precision | Recall | F1 | ROC AUC |
| --- | ---: | ---: | ---: | ---: |
| XGBoost | 87.27% | 44.04% | 0.585 | 0.941 |
| Logistic regression | 89.72% | 44.04% | 0.591 | 0.924 |

XGBoost ranked the examples better across thresholds. At the chosen threshold both models flagged 96 of the 218 labelled payments, leaving 122 undetected.

## Optional local AI

With Ollama running on the host, fetch the small model once.

```powershell
ollama pull qwen2.5:0.5b
```

Select **Use local AI** in a case. Ollama receives numbered facts and possible follow-up checks. The backend validates the selected references and writes the report using the underlying evidence. Analyst notes and account identifiers stay out of the model prompt. If the model is unavailable, Argus marks the standard summary as a fallback.

## Verify the backend

```powershell
.\.venv\Scripts\python.exe -m pip install pytest==8.4.2
.\.venv\Scripts\python.exe -m pytest -q
```

The API tests use an in-memory database. The remaining tests check CSV validation, time windows, SHAP arithmetic, graph paths and report generation.
