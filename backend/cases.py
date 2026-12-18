"""Attach transactions and notes to a case, then preserve the evidence behind a report."""

from threading import Lock
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .ledger import Dataset, payment, transactions
from .relationships import explore
from .reports import generate
from .storage import Case, Transaction, get_db, utc_now

router = APIRouter(prefix="/api/cases")
case_lock = Lock()


class NewCase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    transaction_id: str


class CaseUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    transaction_id: str | None = None
    note: str | None = Field(default=None, min_length=1, max_length=2000)
    status: Literal["Open", "In review", "Closed"] | None = None


class ReportOptions(BaseModel):
    use_llm: bool = False


def find_case(db, case_id, *, lock=False):
    case = db.get(Case, case_id, with_for_update=lock)
    if not case:
        raise HTTPException(404, "Case not found.")
    return case


def find_payment(db, transaction_id):
    tx = db.get(Transaction, transaction_id)
    if not tx:
        raise HTTPException(404, "Transaction not found.")
    return tx


@router.get("")
def list_cases(dataset: Dataset = "demo", db: Session = Depends(get_db)):
    query = select(Case).where(Case.dataset == dataset).order_by(Case.updated_at.desc())
    return db.scalars(query).all()


@router.post("", status_code=201)
def create_case(data: NewCase, db: Session = Depends(get_db)):
    tx = find_payment(db, data.transaction_id)
    case = Case(id="CS-" + uuid4().hex[:10].upper(), title=data.title,
                dataset=tx.dataset, transaction_ids=[tx.id])
    db.add(case)
    db.commit()
    return case


@router.patch("/{case_id}")
def update_case(case_id: str, data: CaseUpdate, db: Session = Depends(get_db)):
    with case_lock:
        case = find_case(db, case_id, lock=True)
        if data.transaction_id:
            tx = find_payment(db, data.transaction_id)
            if tx.dataset != case.dataset:
                raise HTTPException(409, "Choose a case from the same dataset.")
            if tx.id not in case.transaction_ids:
                if len(case.transaction_ids) >= 25:
                    raise HTTPException(422, "A case can hold up to 25 payments.")
                case.transaction_ids.append(tx.id)
        if data.note:
            case.notes.append({"text": data.note, "created_at": utc_now().isoformat()})
        if data.status:
            case.status = data.status
        db.commit()
        return case


def collect_evidence(db, case):
    ledger = transactions(db, case.dataset)
    records = {tx.id: tx for tx in ledger}
    rows = [payment(tx) for tx in ledger]
    items = []
    for transaction_id in case.transaction_ids:
        tx = records[transaction_id]
        graph = explore(rows, tx.id)
        items.append({
            **payment(tx), **tx.analysis, "timestamp": tx.timestamp.isoformat(),
            "signals": graph["signals"], "paths": graph["paths"],
            "connections": graph["edges"],
        })
    return {
        "case_id": case.id, "title": case.title, "status": case.status,
        "dataset": case.dataset, "notes": list(case.notes), "transactions": items,
    }


@router.post("/{case_id}/report")
def report(case_id: str, options: ReportOptions, db: Session = Depends(get_db)):
    case = find_case(db, case_id)
    version = case.updated_at
    evidence = collect_evidence(db, case)
    captured = utc_now().isoformat()
    # Release the connection while the optional local language model runs.
    db.rollback()
    result = generate(evidence, use_llm=options.use_llm)
    with case_lock:
        case = find_case(db, case_id, lock=True)
        if case.updated_at != version:
            raise HTTPException(409, "This case changed. Refresh before generating a new report.")
        case.report = {**result, "evidence": evidence, "captured_at": captured}
        db.commit()
        return case.report
