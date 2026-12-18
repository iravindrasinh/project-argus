"""Ledger imports and the transaction review API."""

from threading import Lock
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .demo import demo_rows
from .imports import parse_csv
from .relationships import explore
from .scoring import analyze, model_info
from .storage import Transaction, get_db

router = APIRouter(prefix="/api")
Dataset = Literal["demo", "imported"]
MAX_BYTES = 2 * 1024 * 1024
import_lock = Lock()


def payment(row):
    return {
        "id": row.id, "timestamp": row.timestamp, "sender": row.sender,
        "receiver": row.receiver, "amount": float(row.amount), "channel": row.channel,
    }


def transactions(db, dataset):
    query = select(Transaction).where(Transaction.dataset == dataset)
    return db.scalars(query.order_by(Transaction.timestamp.desc(), Transaction.id.desc())).all()


def lock_ledger(db):
    if db.get_bind().dialect.name == "postgresql":
        # Two imports must not calculate different versions of the same sender history.
        db.execute(text("LOCK TABLE transactions IN SHARE ROW EXCLUSIVE MODE"))


def seed_demo(db):
    lock_ledger(db)
    if not db.scalar(select(Transaction.id).where(Transaction.dataset == "demo").limit(1)):
        rows = demo_rows()
        for row, analysis in zip(rows, analyze(rows)):
            db.add(Transaction(**row, dataset="demo", analysis=analysis))
    db.commit()


@router.get("/transactions")
def list_transactions(dataset: Dataset = "demo", db: Session = Depends(get_db)):
    return [{**payment(tx), **tx.analysis} for tx in transactions(db, dataset)]


@router.get("/transactions/{transaction_id}/network")
def transaction_network(transaction_id: str, db: Session = Depends(get_db)):
    selected = db.get(Transaction, transaction_id)
    if not selected:
        raise HTTPException(404, "Transaction not found.")
    rows = [payment(tx) for tx in transactions(db, selected.dataset)]
    return explore(rows, transaction_id)


@router.get("/model")
def model():
    return model_info()


@router.get("/sample.csv")
def sample_file():
    return Response(
        "id,timestamp,sender,receiver,amount,channel\n"
        "IN-001,2026-12-17T09:30:00+05:30,AC-101,AC-202,4500,UPI\n"
        "IN-002,2026-12-17T09:38:00+05:30,AC-202,AC-303,4150,IMPS\n"
        "IN-003,2026-12-17T10:10:00+05:30,AC-303,AC-101,4000,UPI\n",
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="argus-sample.csv"'},
    )


@router.post("/import")
def import_csv(file: UploadFile, db: Session = Depends(get_db)):
    content = file.file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "Select a CSV smaller than 2 MB.")
    try:
        rows, errors = parse_csv(content)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    with import_lock:
        lock_ledger(db)
        known = set(db.scalars(select(Transaction.id)))
        fresh = [row for row in rows if row["id"] not in known]
        if fresh:
            # Backdated uploads can change the historical features of later payments.
            previous = transactions(db, "imported")
            if len(previous) + len(fresh) > 10000:
                raise HTTPException(413, "The local ledger holds up to 10,000 imported payments.")
            combined = previous + [Transaction(**row, dataset="imported") for row in fresh]
            scores = analyze([payment(tx) for tx in combined])
            for tx, result in zip(combined, scores):
                tx.analysis = result
            db.add_all(combined[len(previous):])
        db.commit()

    return {
        "imported": len(fresh), "duplicates": len(rows) - len(fresh),
        "errors": errors, "first_id": fresh[0]["id"] if fresh else None,
    }
