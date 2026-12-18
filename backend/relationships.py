"""Build a small, directed account map for one transaction."""

import networkx as nx


MAX_ACCOUNTS = 12
MAX_EDGES = 24
MAX_PATHS = 3
MAX_EXAMPLES = 8


def _return_paths(graph, sender, receiver):
    """Find short directed loops without assuming a chronological flow of funds."""
    if sender == receiver:
        return [[sender, sender]]

    # A single reverse search finds a route back for each neighbor of the receiver.
    without_receiver = nx.subgraph_view(graph, filter_node=lambda node: node != receiver)
    routes = nx.single_target_shortest_path(without_receiver, sender, cutoff=2)
    paths = [
        [sender, receiver] + routes[neighbor]
        for neighbor in graph.successors(receiver)
        if neighbor in routes
    ]
    return sorted(paths, key=lambda path: (len(path), path))[:MAX_PATHS]


def explore(rows, transaction_id: str):
    graph = nx.DiGraph()
    selected = None
    for row in rows:
        source, target = row["sender"], row["receiver"]
        if row["id"] == transaction_id:
            selected = (source, target)
        if not graph.has_edge(source, target):
            graph.add_edge(source, target, count=0, paise=0, ids=[])
        edge = graph[source][target]
        edge["count"] += 1
        edge["paise"] += round(row["amount"] * 100)
        if len(edge["ids"]) < MAX_EXAMPLES:
            edge["ids"].append(row["id"])
        elif row["id"] == transaction_id:
            edge["ids"][-1] = transaction_id

    if selected is None:
        raise ValueError("Unknown transaction ID")

    sender, receiver = selected
    paths = _return_paths(graph, sender, receiver)
    loop_edges = {pair for path in paths for pair in zip(path, path[1:])}
    distances = nx.multi_source_dijkstra_path_length(
        graph.to_undirected(as_view=True), set(selected), cutoff=2, weight=None
    )

    def priority(pair):
        a, b = pair
        return (
            pair != selected,
            pair not in loop_edges,
            min(distances[a], distances[b]),
            -graph[a][b]["count"],
            a,
            b,
        )

    # Add whole connections so every account on the map has a visible edge.
    candidates = sorted(graph.subgraph(distances).edges(), key=priority)
    accounts = dict.fromkeys(selected)
    edges = []
    for source, target in candidates:
        if len(accounts.keys() | {source, target}) > MAX_ACCOUNTS:
            continue
        accounts[source] = accounts[target] = None
        edge = graph[source][target]
        edges.append({
            "source": source, "target": target, "count": edge["count"],
            "amount": edge["paise"] / 100, "ids": edge["ids"],
            "selected": (source, target) == selected,
        })
        if len(edges) == MAX_EDGES:
            break

    signals = []
    transfer = edges[0]
    if transfer["count"] > 1:
        signals.append({
            "name": "Repeated transfers",
            "detail": f"{transfer['count']} transfers from {sender} to {receiver} "
                      f"total INR {transfer['amount']:,.2f} across the dataset.",
        })
    if paths:
        signals.append({
            "name": "Circular connection",
            "detail": f"Account links form a loop through {' → '.join(paths[0])}. "
                      "The links may have occurred at different times.",
        })
    if graph.out_degree(receiver) >= 4:
        signals.append({
            "name": "Multiple destinations",
            "detail": f"{receiver} sent payments to {graph.out_degree(receiver)} distinct accounts.",
        })

    roles = {receiver: "receiver", sender: "sender"}
    return {
        "nodes": [{"id": account, "role": roles.get(account, "related")} for account in accounts],
        "edges": edges,
        "paths": paths,
        "signals": signals,
        "truncated": len(edges) < len(candidates),
    }
