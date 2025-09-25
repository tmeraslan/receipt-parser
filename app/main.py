
#app/main.py
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from pydantic import BaseModel
from typing import Optional
from uuid import uuid4
from dotenv import load_dotenv; load_dotenv()

from app.providers import openai_vision as provider

from app.firefly_client import create_expense_tx

app = FastAPI(title="Receipt Parser")

class ParseResult(BaseModel):
    receipt_id: str
    merchant: Optional[str] = None
    total_amount: Optional[float] = None
    currency: Optional[str] = "ILS"
    purchase_date: Optional[str] = None  # YYYY-MM-DD
    vat_amount: Optional[float] = None
    confidence: float = 0.0
    raw_text: Optional[str] = None

@app.post("/parse", response_model=ParseResult)
async def parse_receipt(file: UploadFile = File(...)):
    content = await file.read()
    parsed = await provider.parse(content, file.filename)
    parsed["receipt_id"] = parsed.get("receipt_id") or str(uuid4())
    return ParseResult(**parsed)

@app.post("/ingest-to-firefly", response_model=ParseResult)
async def ingest_to_firefly(
    file: UploadFile = File(...),
    asset_account_id: str = Form(...),
    expense_account_id: str = Form(...),
):
    result = await parse_receipt(file)
    ok = await create_expense_tx(
        amount=result.total_amount,
        currency=result.currency or "ILS",
        date=result.purchase_date,
        description=result.merchant or "Receipt",
        asset_account_id=asset_account_id,
        expense_account_id=expense_account_id,
    )
    if not ok:
        raise HTTPException(status_code=502, detail="Failed to create Firefly transaction")
    return result
