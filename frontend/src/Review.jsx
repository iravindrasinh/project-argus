import React, { useEffect, useMemo, useRef, useState } from "react";
import { ArrowRight, ArrowUpDown, ChevronDown, ChevronLeft, ChevronRight, CircleAlert, FolderPlus, Search, SlidersHorizontal, X } from "lucide-react";
import AccountMap from "./AccountMap";
import { band, money, dateTime, shortTime } from "./api";

function Trend({ series, color }) {
  const ref = useRef(null);
  useEffect(() => {
    const ctx = ref.current.getContext("2d");
    ctx.clearRect(0, 0, 192, 80);
    if (series.length < 2) return;
    const peak = Math.max(1, ...series);
    const floor = Math.min(...series) * .85;
    const gradient = ctx.createLinearGradient(0, 0, 0, 80);
    gradient.addColorStop(0, color + "38");
    gradient.addColorStop(1, color + "00");
    ctx.strokeStyle = color;
    ctx.lineWidth = 3.6;
    ctx.lineJoin = "round";
    ctx.beginPath();
    series.forEach((v, i) => ctx.lineTo(2 + 188 * i / (series.length - 1), 65 - 56 * (v - floor) / (peak - floor)));
    ctx.stroke();
    ctx.lineTo(190, 80);
    ctx.lineTo(2, 80);
    ctx.fillStyle = gradient;
    ctx.fill();
  }, [series, color]);
  return <canvas className="trend" ref={ref} width="192" height="80" aria-hidden="true" />;
}

function Summary({ rows }) {
  const metrics = useMemo(() => {
    const byDay = new Map();
    const accounts = new Set();
    for (const tx of rows) {
      const date = new Date(Date.parse(tx.timestamp) + 330 * 60000).toISOString().slice(0, 10);
      if (!byDay.has(date)) byDay.set(date, { accounts: new Set(), total: 0, alerts: 0, high: 0 });
      const day = byDay.get(date);
      day.total++;
      if (tx.score >= 50) day.alerts++;
      if (tx.score >= 70) day.high++;
      for (const id of [tx.sender, tx.receiver]) {
        accounts.add(id);
        day.accounts.add(id);
      }
    }
    const days = [...byDay.values()].reverse();
    return [
      ["Transactions", rows.length, days.map(d => d.total), "#087e75"],
      ["Unique accounts", accounts.size, days.map(d => d.accounts.size), "#5376c8"],
      ["Flagged for review", rows.filter(t => t.score >= 50).length, days.map(d => d.alerts), "#ca801c"],
      ["High risk", rows.filter(t => t.score >= 70).length, days.map(d => d.high), "#d45856"],
    ];
  }, [rows]);
  return (
    <section className="summary" aria-label="Dataset totals">
      {metrics.map(([label, value, series, color]) => (
        <div className="panel stat" key={label} title={label + " by active day, oldest first"}>
          <div><span>{label}</span><strong>{value.toLocaleString("en-IN")}</strong></div>
          <Trend series={series} color={color} />
        </div>
      ))}
    </section>
  );
}

function Score({ tx }) {
  return <span className={"risk " + band(tx.score)} title={band(tx.score) + " risk · " + tx.score + "/100"}>
    <i />{Math.floor(tx.score)}
  </span>;
}

function Signals({ tx, graph }) {
  const [mode, setMode] = useState("rules");
  const max = Math.max(...tx.explanations.map(f => Math.abs(f.impact)), .001);
  const signals = [...tx.rules, ...(graph?.signals || [])];
  return (
    <div className="signals">
      <div className="subnav">
        <button aria-pressed={mode === "rules"} onClick={() => setMode("rules")}>Signals ({signals.length})</button>
        <button aria-pressed={mode === "shap"} onClick={() => setMode("shap")}>Model explanation</button>
      </div>
      {mode === "rules" ? (
        <div className="stack">
          {signals.map(signal => (
            <div className="signal" key={signal.name}>
              <CircleAlert size={16} /><div><strong>{signal.name}</strong><p>{signal.detail}</p></div>
            </div>
          ))}
          {!signals.length && <p className="hint">No behavioral or relationship flags for this transaction.</p>}
        </div>
      ) : (
        <div className="effects stack">
          <p>SHAP contributions to the XGBoost score. Positive values raise the model’s estimate, negative values lower it.</p>
          {tx.explanations.map(item => (
            <div key={item.feature}>
              <div className="spread"><strong>{item.feature}</strong><span>{item.value}</span></div>
              <div className="effect-bar">
                <div><span style={{ width: Math.abs(item.impact) / max * 100 + "%", background: item.impact > 0 ? "#d3695d" : "#339086" }} /></div>
                <code>{item.impact > 0 ? "+" : ""}{item.impact.toFixed(3)}</code>
              </div>
            </div>
          ))}
          <p>Base value {tx.base_value.toFixed(3)}. Contributions are in log-odds. Logistic regression scored this payment {tx.baseline_score.toFixed(1)}/100.</p>
        </div>
      )}
    </div>
  );
}

function Inspector({ tx, graph, graphError, add }) {
  return (
    <aside className="panel inspect" id="inspector">
      <div className="spread inspect-heading">
        <div><h2>{tx.id}</h2><p>{dateTime(tx.timestamp)} · {tx.channel}</p></div>
        <button className="primary" onClick={add}><FolderPlus size={16} />Add to case</button>
      </div>
      <div className="amount-line">
        <div>
          <h3>{money(tx.amount)}</h3>
          <div className="route"><code>{tx.sender}</code><ArrowRight size={15} /><code>{tx.receiver}</code></div>
        </div>
        <div className={"score-dial " + band(tx.score)} title={"XGBoost score " + tx.score + " out of 100"}>
          <div style={{ "--score": tx.score + "%" }}><b>{Math.floor(tx.score)}</b></div>
          <span>{band(tx.score)} risk</span>
        </div>
      </div>
      <div className="map-box">
        <div className="spread"><h3>Connected accounts</h3><a href="#network">View network</a></div>
        {graph ? <AccountMap graph={graph} compact /> : <p className="hint">{graphError || "Loading network…"}</p>}
      </div>
      <Signals tx={tx} graph={graph} />
    </aside>
  );
}

const pageSize = 10;

function sortRows(rows, { key, desc }) {
  return [...rows].sort((a, b) => {
    const diff = key === "timestamp" ? Date.parse(a[key]) - Date.parse(b[key]) : a[key] - b[key];
    return desc ? -diff : diff;
  });
}

export function Transactions(props) {
  const { rows, select, tx } = props;
  const [query, setQuery] = useState("");
  const [risk, setRisk] = useState("All");
  const [sort, setSort] = useState({ key: "timestamp", desc: true });
  const matches = useMemo(() => {
    const term = query.trim().toLowerCase();
    const filtered = rows.filter(row =>
      (risk === "All" || band(row.score) === risk || (risk === "Flagged" && row.score >= 50)) &&
      [row.id, row.sender, row.receiver, row.channel].some(field => field.toLowerCase().includes(term))
    );
    return sortRows(filtered, sort);
  }, [rows, query, risk, sort]);

  const index = matches.findIndex(item => item.id === tx.id);
  const current = Math.max(index, 0);
  const start = Math.floor(current / pageSize) * pageSize;
  const visible = matches.slice(start, start + pageSize);
  useEffect(() => {
    if (index < 0 && matches.length) select(matches[0].id);
  }, [matches, index, select]);

  function sortBy(key) {
    const next = { key, desc: key !== sort.key || !sort.desc };
    setSort(next);
    if (matches.length) select(sortRows(matches, next)[0].id);
  }
  function pick(item) {
    select(item.id);
    if (window.innerWidth < 980) document.getElementById("inspector")?.scrollIntoView({ behavior: "smooth" });
  }
  function column(key, title) {
    return <th aria-sort={sort.key === key ? (sort.desc ? "descending" : "ascending") : undefined}>
      <button className="sort" onClick={() => sortBy(key)}>{title}<ArrowUpDown size={13} /></button>
    </th>;
  }

  return (
    <>
      <Summary rows={rows} />
      <div className="review-grid">
        <section className="panel ledger">
          <div className="toolbar">
            <label className="search">
              <Search size={17} />
              <input type="search" placeholder="Search transaction or account" aria-label="Search transactions"
                value={query} onChange={e => setQuery(e.target.value)} />
            </label>
            <label className="switcher">
              <SlidersHorizontal size={15} />
              <select aria-label="Risk filter" value={risk} onChange={e => setRisk(e.target.value)}>
                <option value="All">All risks</option>
                <option value="Flagged">Flagged · 50+</option>
                <option value="High">High · 70+</option>
                <option value="Medium">Medium · 50–69</option>
                <option value="Low">Low · 0–49</option>
              </select>
              <ChevronDown size={14} />
            </label>
          </div>
          <table className="tx-table">
            <thead><tr>{column("timestamp", "Transaction")}<th>From / To</th>{column("amount", "Amount")}{column("score", "Risk")}</tr></thead>
            <tbody>
              {visible.map(item => (
                <tr key={item.id} className={item.id === tx.id ? "active" : ""} onClick={() => pick(item)}>
                  <td><button className="row-link" onClick={e => { e.stopPropagation(); pick(item); }}>{item.id}</button>
                    <small>{shortTime(item.timestamp)}</small></td>
                  <td><div className="route"><code>{item.sender}</code><ArrowRight /><code>{item.receiver}</code></div></td>
                  <td>{money(item.amount)}</td>
                  <td><Score tx={item} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          {!matches.length && <div className="empty">No matching transactions.
            <button onClick={() => { setRisk("All"); setQuery(""); }}>Clear filters</button></div>}
          {matches.length > 0 && <div className="pager spread">
            <span>{start + 1}–{start + visible.length} of {matches.length} transactions</span>
            <div className="actions">
              <button aria-label="Previous page" disabled={start === 0} onClick={() => select(matches[start - pageSize].id)}><ChevronLeft size={17} /></button>
              <button aria-label="Next page" disabled={start + pageSize >= matches.length} onClick={() => select(matches[start + pageSize].id)}><ChevronRight size={17} /></button>
            </div>
          </div>}
        </section>
        {matches.length > 0 ? <Inspector {...props} /> : <div className="empty panel">Select a matching payment to see its evidence.</div>}
      </div>
    </>
  );
}

export function NetworkView({ tx, graph, graphError, inspect, rows, select, add }) {
  const [account, setAccount] = useState("");
  return (
    <div className="network-page">
      <section className="panel padded">
        <div className="spread network-title">
          <div>
            <h2>{tx.sender} → {tx.receiver}</h2>
            <p>{tx.id} · {money(tx.amount)} · {dateTime(tx.timestamp)}</p>
          </div>
          <button className="primary" onClick={add}><FolderPlus size={16} />Add to case</button>
        </div>
        {!graph ? <p>{graphError || "Loading connections…"}</p> : <>
          <AccountMap graph={graph} selected={account} onSelect={id => setAccount(id === account ? "" : id)} />
          <div className="map-key">
            <span>Sender</span><span>Receiver</span><span>Related</span>
            <small>{graph.truncated ? "Showing a subset of nearby accounts" : "Select an account to filter transfers"}</small>
          </div>
          <h3>Return paths</h3>
          {graph.paths.map(path => <p className="path" key={path.join(" ")}>{path.join(" → ")}</p>)}
          <p>{graph.paths.length ? "These connections span the ledger. Check timestamps and amounts before inferring a flow of funds." : "No return path found within four transfers."}</p>
          {graph.signals.map(item => <p className="network-signal" key={item.name}><b>{item.name}</b> {item.detail}</p>)}
        </>}
      </section>
      <aside className="panel connections">
        <div className="stack">
          <h2>Linked transfers</h2>
          <select aria-label="Focus transaction" value={tx.id} onChange={e => { select(e.target.value); setAccount(""); }}>
            {rows.map(item => <option key={item.id} value={item.id}>{item.id} · {money(item.amount)}</option>)}
          </select>
          <button onClick={() => inspect(tx.id)}>Inspect {tx.id}</button>
          {account && <button onClick={() => setAccount("")}>{account}<X size={15} /></button>}
        </div>
        <div className="edge-list">
          {graph?.edges.filter(e => !account || e.source === account || e.target === account).map(edge => (
            <div className="edge" key={edge.source + ":" + edge.target}>
              <strong>{edge.source} → {edge.target}</strong>
              <p>{edge.count} {edge.count === 1 ? "payment" : "payments"} · {money(edge.amount)}</p>
              <div className="actions">
                {edge.ids.map(id => <button key={id} onClick={() => inspect(id)}>{id}</button>)}
                {edge.count > edge.ids.length && <small>Showing {edge.ids.length} examples</small>}
              </div>
            </div>
          ))}
        </div>
      </aside>
    </div>
  );
}
