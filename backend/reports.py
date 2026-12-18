"""Generate a report from the case snapshot, with optional local evidence selection."""

import json
import os

import httpx


def _brief_options(transactions):
    # Refer to evidence by position so names, notes and uploaded IDs stay out of the model prompt.
    highest = max(range(len(transactions)), key=lambda i: transactions[i]["score"])
    largest = max(range(len(transactions)), key=lambda i: transactions[i]["amount"])
    facts = [
        f"Entry {highest + 1} has the highest model score at {transactions[highest]['score']:.1f}/100.",
        f"Entry {largest + 1} has the largest amount at INR {transactions[largest]['amount']:,.2f}.",
    ]
    checks = ["Compare the selected transfers with the original records and sender histories."]
    with_rules = sum(bool(tx["rules"]) for tx in transactions)
    with_links = sum(bool(tx["signals"]) for tx in transactions)
    if with_rules:
        facts.append(f"Transfers matching at least one behavioral rule: {with_rules}.")
        checks.append("Check whether the flagged behavior is typical for each sender.")
    if with_links:
        facts.append(f"Transfers with an account relationship indicator: {with_links}.")
        checks.append("Compare amounts and timestamps along the linked accounts before inferring a flow.")
    return facts, checks


def _local_brief(facts, checks):
    """Let Ollama choose and order supplied facts. Render only validated choices."""
    host = os.getenv("ARGUS_OLLAMA_HOST", "127.0.0.1")
    if host not in {"127.0.0.1", "localhost", "host.docker.internal", "ollama"}:
        raise ValueError("Unsupported local model host")

    schema = {
        "type": "object",
        "properties": {
            "facts": {
                "type": "array", "minItems": 1, "maxItems": 3,
                "items": {"type": "integer", "enum": list(range(len(facts)))},
            },
            "check": {"type": "integer", "enum": list(range(len(checks)))},
        },
        "required": ["facts", "check"],
        "additionalProperties": False,
    }
    prompt = (
        "Draft an investigator's brief by selecting up to three evidence facts in order of "
        "importance and one relevant follow-up check. Use only the zero-based option numbers. "
        "Prioritize supporting observations over amount alone.\n"
        + json.dumps({"facts": dict(enumerate(facts)), "checks": dict(enumerate(checks))})
    )
    payload = {
        "model": os.getenv("ARGUS_OLLAMA_MODEL", "qwen2.5:0.5b"),
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "think": False,
        "format": schema,
        "options": {"temperature": 0, "num_ctx": 2048, "num_predict": 80},
        "keep_alive": "1m",
    }
    with httpx.Client(trust_env=False, timeout=httpx.Timeout(60, connect=3)) as client:
        response = client.post(f"http://{host}:11434/api/chat", json=payload)
        response.raise_for_status()
        result = json.loads(response.json()["message"]["content"])

    choices, check = result["facts"], result["check"]
    if not isinstance(choices, list) or not 1 <= len(choices) <= 3:
        raise ValueError("Expected one to three facts")
    if any(type(i) is not int or i not in range(len(facts)) for i in choices):
        raise ValueError("Unknown evidence reference")
    if type(check) is not int or check not in range(len(checks)):
        raise ValueError("Unknown follow-up check")
    return [facts[i] for i in dict.fromkeys(choices)], checks[check]


def _entry(index, tx):
    lines = [
        f"Entry {index}   {tx['id']}   {tx['timestamp']}",
        f"{tx['sender']} → {tx['receiver']}   INR {tx['amount']:,.2f}   {tx['channel']}",
        f"Model score {tx['score']:.1f}/100   Baseline {tx['baseline_score']:.1f}/100",
    ]
    for item in tx["explanations"][:3]:
        lines.append(f"  SHAP   {item['feature']} ({item['value']})   {item['impact']:+.3f} log-odds")
    for rule in tx["rules"]:
        lines.append(f"  Rule   {rule['name']} — {rule['detail']}")
    for signal in tx["signals"]:
        lines.append(f"  Network   {signal['name']} — {signal['detail']}")
    for path in tx["paths"]:
        lines.append("  Account path   " + " → ".join(path))
    return "\n".join(lines)


def generate(evidence: dict, use_llm: bool = False) -> dict:
    transactions = evidence["transactions"]
    mode = "template"
    warning = ""
    sections = [
        f"Argus AI   |   Investigation {evidence['case_id']}\n{evidence['title']}\nStatus: {evidence['status']}",
    ]
    if transactions:
        facts, checks = _brief_options(transactions)
        highlights, check = facts, checks[0]
        if use_llm:
            try:
                highlights, check = _local_brief(facts, checks)
                mode = "ollama"
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                warning = "Local model unavailable or returned invalid references. Used the standard summary."
        total = sum(round(tx["amount"] * 100) for tx in transactions) / 100
        sections.append(
            f"Case summary\nSelected transfers: {len(transactions)}   Total: INR {total:,.2f}\n"
            + " ".join(highlights) + f"\nSuggested check: {check}"
        )
        sections.append("Transaction evidence")
        sections.extend(_entry(i, tx) for i, tx in enumerate(transactions, 1))
    else:
        sections.append("No transactions attached to this case.")
        if use_llm:
            warning = "Add transactions to generate an assisted summary."

    if evidence["notes"]:
        sections.append("Analyst notes\n" + "\n".join(
            f"{note['created_at']}   {note['text']}" for note in evidence["notes"]
        ))
    source = "Local model selected the summary from recorded facts." if mode == "ollama" else "Standard summary."
    sections.append(
        f"{source} Scores come from a model trained on synthetic data. "
        "Account paths describe connections across the dataset. "
        "All indicators require independent review."
    )
    return {"text": "\n\n".join(sections), "mode": mode, "warning": warning}
