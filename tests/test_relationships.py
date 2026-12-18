import pytest

from backend.relationships import MAX_ACCOUNTS, MAX_EDGES, MAX_EXAMPLES, explore


def transfer(reference, sender, receiver, amount=10.15):
    return {"id": reference, "sender": sender, "receiver": receiver, "amount": amount}


def test_directed_loops_preserve_distinct_edges_and_aggregate_amounts():
    payments = [
        transfer("T1", "A", "B", 10.01),
        transfer("T2", "B", "C"),
        transfer("T3", "C", "A"),
        transfer("T4", "A", "B", 3.15),
        transfer("T5", "B", "A"),
        transfer("T6", "P", "Q"),
    ]
    result = explore(payments, "T4")
    assert result["paths"] == [["A", "B", "A"], ["A", "B", "C", "A"]]
    assert {n["id"] for n in result["nodes"]} == {"A", "B", "C"}
    assert result["edges"][0] == {
        "source": "A", "target": "B", "amount": 13.16, "count": 2,
        "ids": ["T1", "T4"], "selected": True,
    }
    assert [s["name"] for s in result["signals"]] == ["Repeated transfers", "Circular connection"]


def test_graph_caps_keep_the_selected_payment_and_return_path():
    payments = [transfer(f"T{i}", "A", "B") for i in range(100)]
    payments += [transfer(f"U{i}", "B", str(i)) for i in range(100)]
    payments += [transfer("return", "99", "A")]
    result = explore(payments, "T99")
    assert result["truncated"]
    assert len(result["nodes"]) <= MAX_ACCOUNTS
    assert len(result["edges"]) <= MAX_EDGES
    assert result["edges"][0]["count"] == 100
    assert len(result["edges"][0]["ids"]) <= MAX_EXAMPLES
    assert "T99" in result["edges"][0]["ids"]
    assert result["paths"] == [["A", "B", "99", "A"]]
    assert "99" in {n["id"] for n in result["nodes"]}


def test_no_return_path_if_direction_does_not_match():
    payments = [transfer("1", "A", "B"), transfer("2", "B", "C"), transfer("3", "A", "C")]
    result = explore(payments, "1")
    assert result["paths"] == []
    assert result["signals"] == []
    with pytest.raises(ValueError, match="Unknown transaction"):
        explore(payments, "missing")
