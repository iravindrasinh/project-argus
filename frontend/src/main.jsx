import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { ScanEye, ArrowLeftRight, FolderOpen, Network, ChartNoAxesCombined, Upload, Database, ChevronDown, FileUp } from "lucide-react";
import { request } from "./api";
import { Transactions, NetworkView } from "./Review";
import { Cases, AddToCase, ImportCSV, Model } from "./Workspace";
import "./style.css";

const tabs = [
  ["transactions", "Transactions", ArrowLeftRight, "Transaction review"],
  ["network", "Network", Network, "Account network"],
  ["cases", "Cases", FolderOpen, "Investigations"],
  ["model", "Model", ChartNoAxesCombined, "Model performance"],
];

function currentTab() {
  return tabs.find(item => "#" + item[0] === location.hash) || tabs[0];
}

function App() {
  const [tab, setTab] = useState(currentTab);
  const [dataset, setDataset] = useState(() => sessionStorage.getItem("argus-dataset") || "demo");
  const [ledger, setLedger] = useState(null);
  const [cases, setCases] = useState([]);
  const [selectedId, setSelectedId] = useState("");
  const [selectedCase, setSelectedCase] = useState("");
  const [modal, setModal] = useState("");
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  const [graph, setGraph] = useState(null);
  const [graphError, setGraphError] = useState("");
  const [page] = tab;
  const tx = ledger?.find(item => item.id === selectedId) || ledger?.[0];

  useEffect(() => {
    function onChange() {
      const next = currentTab();
      setTab(next);
      document.title = "Argus AI · " + next[3];
      window.scrollTo(0, 0);
    }
    window.addEventListener("hashchange", onChange);
    onChange();
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  useEffect(() => {
    let active = true;
    setError("");
    setLedger(null);
    const query = "?dataset=" + dataset;
    Promise.all([request("/transactions" + query), request("/cases" + query)])
      .then(([rows, investigations]) => {
        if (!active) return;
        setLedger(rows);
        setCases(investigations);
      })
      .catch(err => { if (active) setError(err.message); });
    return () => { active = false; };
  }, [dataset, version]);

  useEffect(() => {
    if (!tx) return;
    let active = true;
    setGraphError("");
    setGraph(null);
    request("/transactions/" + encodeURIComponent(tx.id) + "/network")
      .then(data => { if (active) setGraph({ ...data, id: tx.id }); })
      .catch(err => { if (active) setGraphError(err.message); });
    return () => { active = false; };
  }, [tx]);

  function changeDataset(value, firstId = "") {
    sessionStorage.setItem("argus-dataset", value);
    setSelectedId(firstId);
    setSelectedCase("");
    setDataset(value);
    setVersion(v => v + 1);
    location.hash = "transactions";
  }

  function saveCase(updated) {
    setCases(current => [updated, ...current.filter(item => item.id !== updated.id)]);
    setSelectedCase(updated.id);
  }

  function inspect(id) {
    setSelectedId(id);
    location.hash = "transactions";
  }

  const view = {
    rows: ledger, tx, select: setSelectedId, inspect,
    graph: graph?.id === tx?.id ? graph : null, graphError,
    add: () => setModal("case"),
  };

  return (
    <>
      <header className="top">
        <div className="wrap top-inner">
          <a className="brand" href="#transactions"><ScanEye size={32} strokeWidth={2.1} />Argus <span>AI</span></a>
          <nav aria-label="Workspace">
            {tabs.map(([id, label, Icon]) => (
              <a key={id} href={"#" + id} aria-current={page === id ? "page" : undefined}>
                <Icon size={17} />{label}
              </a>
            ))}
          </nav>
          <button className="import" onClick={() => setModal("import")}><Upload size={16} />Import CSV</button>
        </div>
      </header>
      <main className="wrap">
        <div className="page-head">
          <h1>{tab[3]}</h1>
          {page !== "model" && (
            <label className="switcher">
              <Database size={15} />
              <select aria-label="Dataset" value={dataset} onChange={event => changeDataset(event.target.value)}>
                <option value="demo">Demo data</option>
                <option value="imported">My imports</option>
              </select>
              <ChevronDown size={15} />
            </label>
          )}
        </div>
        {error && <div className="panel empty" role="alert">{error}<button onClick={() => setVersion(v => v + 1)}>Retry</button></div>}
        {!error && !ledger && <div className="panel empty" role="status">Loading workspace…</div>}
        {ledger && !ledger.length && page !== "model" && (
          <div className="panel empty"><FileUp /><h2>Import your first payments</h2>
            <p>Upload a CSV to start reviewing transactions in this workspace.</p>
            <button className="primary" onClick={() => setModal("import")}>Import CSV</button>
          </div>
        )}
        {ledger?.length > 0 && page === "transactions" && <Transactions {...view} />}
        {ledger?.length > 0 && page === "network" && <NetworkView {...view} />}
        {ledger?.length > 0 && page === "cases" && (
          <Cases cases={cases} selected={selectedCase} choose={setSelectedCase}
            save={saveCase} rows={ledger} inspect={inspect} />
        )}
        {page === "model" && <Model />}
      </main>
      {modal === "import" && <ImportCSV close={() => setModal("")} show={id => changeDataset("imported", id)} />}
      {modal === "case" && tx && <AddToCase tx={tx} cases={cases} close={() => setModal("")}
        done={item => { saveCase(item); setModal(""); location.hash = "cases"; }} />}
    </>
  );
}

createRoot(document.getElementById("root")).render(<App />);
