import React, { useEffect, useRef, useState } from "react";
import { Download, FileText, FileUp, FolderOpen, X } from "lucide-react";
import { request, download, money, dateTime } from "./api";

function Dialog({ title, close, busy, children, className }) {
  const dialog = useRef(null);
  useEffect(() => {
    const element = dialog.current;
    element.showModal();
    return () => element.close();
  }, []);
  return (
    <dialog ref={dialog} className={className} onCancel={event => { event.preventDefault(); if (!busy) close(); }} aria-label={title}>
      <div className="spread">
        <h2>{title}</h2>
        <button aria-label="Close" className="icon-btn" disabled={busy} onClick={close}><X size={20} /></button>
      </div>
      {children}
    </dialog>
  );
}

const columns = ["id", "timestamp", "sender", "receiver", "amount", "channel"];
const examples = [
  ["IN-001", "2026-12-17T09:30:00+05:30", "AC-101", "AC-202", "4500", "UPI"],
  ["IN-002", "2026-12-17T09:38:00+05:30", "AC-202", "AC-303", "4150", "IMPS"],
];

function CsvFormat() {
  return (
    <section className="csv-format">
      <div className="spread">
        <h3>Required CSV format</h3>
        <a href="/api/sample.csv" download><Download size={15} />Download sample CSV</a>
      </div>
      <p>Use these six column names exactly, in any order. Fill in every field.</p>
      <div className="csv-example" tabIndex={0} role="region" aria-label="Example CSV rows">
        <table>
          <thead><tr>{columns.map(name => <th key={name} scope="col">{name}</th>)}</tr></thead>
          <tbody>
            {examples.map(row => (
              <tr key={row[0]}>{row.map((value, i) => <td key={columns[i]}>{value}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul>
        <li>Give each payment a unique ID. Sender and receiver must be different accounts.</li>
        <li>Enter a positive INR amount like <b>1250.50</b>, with up to two decimals. Omit ₹ and commas.</li>
        <li>Use <b>+05:30</b> for India time. Timestamps without a time zone are read as UTC.</li>
      </ul>
    </section>
  );
}

async function checkFile(file) {
  if (file.size > 2 * 1024 * 1024) return "Choose a CSV up to 2 MB.";
  const text = await file.text();
  if (!text.trim()) return "This file is empty. Add the header and at least one payment.";

  // Only check the six simple header names here. Python parses the payment rows.
  const [header] = text.split(/[\r\n]/, 1);
  const names = header.split(",").map(name => name.replace(/^"([^"]*)"$/, "$1").trim());
  const missing = columns.filter(name => !names.includes(name));
  if (missing.length) return "Missing columns: " + missing.join(", ") + ". Check the spelling and use commas between columns.";
  if (names.length !== columns.length) return "Remove extra or duplicate columns. Each of the six headers should appear once.";
  if (text.trimEnd() === header.trimEnd()) return "Add at least one payment below the header.";
  return "";
}

export function ImportCSV({ close, show }) {
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function chooseFile(event) {
    const input = event.currentTarget;
    const selected = input.files[0];
    setFile(null);
    setError("");
    if (!selected) return;
    const message = await checkFile(selected).catch(() => "Couldn’t read this file. Choose it again.");
    if (input.files[0] !== selected) return;
    if (message) setError(message);
    else setFile(selected);
  }

  async function upload(event) {
    event.preventDefault();
    if (!file || busy) return;
    const data = new FormData();
    data.append("file", file);
    setBusy(true);
    setError("");
    try {
      setResult(await request("/import", "POST", data));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function finish() {
    if (result && (result.imported || result.duplicates)) show(result.first_id || "");
    close();
  }

  return (
    <Dialog title={result ? "Import results" : "Import transactions"} className={result ? "" : "import-dialog"} close={finish} busy={busy}>
      {result ? (
        <div className="stack">
          <p role="status">{result.imported} imported · {result.duplicates} existing IDs skipped · {result.errors.length} invalid rows</p>
          {result.errors.length > 0 && <div className="errors">
            {result.errors.map(item => <p key={item.row}><b>Row {item.row}</b> — {item.reason}</p>)}
          </div>}
          <button className="primary" onClick={finish}>{result.imported || result.duplicates ? "View imports" : "Close"}</button>
        </div>
      ) : (
        <form className="stack" onSubmit={upload}>
          <CsvFormat />
          <label className="file-area">
            <FileUp size={24} />
            <span>{file ? file.name : "Choose a CSV file"}</span>
            <small>Fictional payments · UTF-8 · Up to 2 MB and 5,000 rows</small>
            <input type="file" accept=".csv,text/csv" aria-label="CSV file" disabled={busy}
              onChange={chooseFile} required />
          </label>
          {error && <p className="error" role="alert">{error}</p>}
          <div className="spread import-actions">
            <small>New payments go to My imports. Existing IDs are skipped.</small>
            <button className="primary" disabled={!file || busy}>{busy ? "Analysing…" : "Import and score"}</button>
          </div>
        </form>
      )}
    </Dialog>
  );
}

export function AddToCase({ tx, cases, close, done }) {
  const [title, setTitle] = useState("");
  const [id, setId] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    try {
      const data = { transaction_id: tx.id };
      const result = id
        ? await request("/cases/" + id, "PATCH", data)
        : await request("/cases", "POST", { ...data, title: title.trim() });
      done(result);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }
  return (
    <Dialog title="Add to case" close={close} busy={busy}>
      <form className="stack" onSubmit={submit}>
        <p>{tx.id} · {tx.sender} → {tx.receiver} · {money(tx.amount)}</p>
        {cases.length > 0 && <label>Investigation
          <select value={id} onChange={event => setId(event.target.value)}>
            <option value="">Create a new case</option>
            {cases.map(item => (
              <option key={item.id} value={item.id} disabled={item.transaction_ids.includes(tx.id)}>
                {item.title}{item.transaction_ids.includes(tx.id) ? " (already added)" : ""}
              </option>
            ))}
          </select>
        </label>}
        {!id && <label>Case title
          <input autoFocus placeholder="e.g. Repeated transfers from AC-4821" value={title}
            maxLength={200} onChange={e => setTitle(e.target.value)} required />
        </label>}
        {error && <p role="alert" className="error">{error}</p>}
        <button className="primary" disabled={busy || (!id && !title.trim())}>
          {id ? "Attach transaction" : "Create case"}
        </button>
      </form>
    </Dialog>
  );
}

function CaseDetail({ item, rows, inspect, save }) {
  const [note, setNote] = useState("");
  const [llm, setLlm] = useState(false);
  const [working, setWorking] = useState("");
  const [error, setError] = useState("");
  const report = item.report;
  const path = "/cases/" + item.id;

  async function edit(data) {
    setWorking("edit");
    setError("");
    try {
      save(await request(path, "PATCH", data));
      if (data.note) setNote("");
    } catch (err) {
      setError(err.message);
    } finally {
      setWorking("");
    }
  }

  async function generate() {
    setWorking("report");
    setError("");
    try {
      const next = await request(path + "/report", "POST", { use_llm: llm });
      save({ ...item, report: next });
    } catch (err) {
      setError(err.message);
    } finally {
      setWorking("");
    }
  }

  return (
    <section className="panel case-detail">
      <div className="spread">
        <div><code>{item.id}</code><h2>{item.title}</h2></div>
        <select aria-label="Case status" disabled={!!working} value={item.status} onChange={e => edit({ status: e.target.value })}>
          <option>Open</option><option>In review</option><option>Closed</option>
        </select>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="case-section">
        <h3>Transaction evidence ({item.transaction_ids.length})</h3>
        {item.transaction_ids.map(id => {
          const tx = rows.find(row => row.id === id);
          return tx && <button key={id} className="evidence" onClick={() => inspect(id)}>
            <code>{id}</code><span>{tx.sender} → {tx.receiver}</span>
            <b>{money(tx.amount)}</b><span>Score {tx.score.toFixed(1)}</span>
          </button>;
        })}
        <a href="#transactions">Review more transactions</a>
      </div>
      <div className="case-section">
        <h3>Analyst notes</h3>
        {item.notes.map((entry, i) => <div key={i} className="note">
          <small>{dateTime(entry.created_at)}</small><p>{entry.text}</p>
        </div>)}
        <form className="add-note" onSubmit={e => { e.preventDefault(); edit({ note: note.trim() }); }}>
          <textarea aria-label="Analyst note" placeholder="Record an observation or a follow-up question…" rows={2}
            value={note} onChange={e => setNote(e.target.value)} maxLength={2000} />
          <button disabled={!!working || !note.trim()}>Save note</button>
        </form>
      </div>
      <div className="case-section">
        <h3>Investigation report</h3>
        <p>Save a snapshot of the current payments, account paths, rules, SHAP values and notes.</p>
        <label className="check"><input type="checkbox" checked={llm} disabled={!!working} onChange={e => setLlm(e.target.checked)} />
          Use local AI to select key facts and a follow-up check</label>
        <button className="primary" disabled={!!working} onClick={generate}>
          <FileText size={16} />{working === "report" ? "Generating…" : report ? "Update report" : "Generate report"}
        </button>
        {report && <div className="report">
          <small>Snapshot · {dateTime(report.captured_at)} · {report.mode === "ollama" ? "AI-assisted" : "Standard"}</small>
          {report.warning && <p className="hint">{report.warning}</p>}
          <pre>{report.text}</pre>
          <div className="actions">
            <button onClick={() => download(item.id + ".txt", report.text, "text/plain;charset=utf-8")}><Download size={15} />Report (.txt)</button>
            <button onClick={() => download(item.id + ".json", JSON.stringify(report, null, 2), "application/json")}><Download size={15} />Evidence (.json)</button>
          </div>
        </div>}
      </div>
    </section>
  );
}

export function Cases({ cases, selected, choose, ...props }) {
  const current = cases.find(c => c.id === selected) || cases[0];
  if (!current) return (
    <section className="panel empty">
      <FolderOpen size={36} /><h2>Start an investigation</h2>
      <p>Select a transaction, then use Add to case to collect evidence.</p>
      <a className="primary" href="#transactions">Review transactions</a>
    </section>
  );
  return (
    <div className="cases-grid">
      <aside className="panel case-list">
        {cases.map(c => (
          <button key={c.id} className={c.id === current.id ? "active" : ""} onClick={() => choose(c.id)}>
            <code>{c.id}</code><strong>{c.title}</strong>
            <small>{c.status} · {c.transaction_ids.length} {c.transaction_ids.length === 1 ? "payment" : "payments"}</small>
          </button>
        ))}
      </aside>
      <CaseDetail item={current} key={current.id} {...props} />
    </div>
  );
}

const metrics = [
  ["precision", "Precision", "Of the payments flagged, how many had a review label?"],
  ["recall", "Recall", "Of the payments labelled for review, how many were flagged?"],
  ["f1", "F1 score", "Balances precision and recall in a single measure."],
  ["roc_auc", "ROC AUC", "How well the model ranks review examples above routine examples across thresholds."],
];

export function Model() {
  const [info, setInfo] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { request("/model").then(setInfo).catch(err => setError(err.message)); }, []);
  if (!info) return <div className="panel empty">{error || "Loading evaluation…"}</div>;
  return (
    <div className="model-grid">
      <div className="panel padded">
        <h2>Evaluation on fictional payments</h2>
        <p>The first 32 days ({info.train_count.toLocaleString()} payments) trained the models. The final 8 days tested them on {info.test_count.toLocaleString()} later payments, including {info.review_count} marked for review.</p>
        <div className="comparison">
          <div><b>Metric</b><b>XGBoost</b><b>Logistic regression</b></div>
          {metrics.map(([key, title, description]) => (
            <div key={key}>
              <div><strong>{title}</strong><p>{description}</p></div>
              <strong>{info.metrics.xgboost[key].toFixed(3)}</strong>
              <span>{info.metrics.baseline[key].toFixed(3)}</span>
            </div>
          ))}
        </div>
        <p>Review starts at 50/100. Scores from 70 are grouped as high risk. These results describe the simulated labels and need independent validation before any real-world use.</p>
      </div>
      <div className="panel padded">
        <h2>How a score is built</h2>
        <p>XGBoost uses the current payment and earlier activity by the same sender. Imported payments are scored separately from the demo.</p>
        <ul>{info.features.map(name => <li key={name}>{name}</li>)}</ul>
        <p>SHAP shows how each input shifts a prediction. Behavioral rules and account connections provide separate evidence for review.</p>
        <a href="#transactions">Inspect transactions</a>
      </div>
    </div>
  );
}
