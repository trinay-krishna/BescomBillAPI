import os
import threading

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from bescom_bill import get_bill_amount

app = FastAPI(title="BESCOM bill API")

API_KEY = os.environ.get("API_KEY")  # if set, callers must send it as X-API-Key
# each lookup launches a Chrome, so cap how many run at once
_slots = threading.BoundedSemaphore(int(os.environ.get("MAX_CONCURRENT", 2)))


class BillRequest(BaseModel):
    account_id: str


def check_key(x_api_key: str | None = Header(default=None)):
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="invalid api key")


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/bill", dependencies=[Depends(check_key)])
def bill(req: BillRequest):
    # plain `def` -> FastAPI runs this in a worker thread, so Selenium doesn't block the loop
    if not _slots.acquire(timeout=60):
        return {"status": "failed", "error": "server busy, try again", "bill_amount": None}
    try:
        return get_bill_amount(req.account_id, headless=True)
    finally:
        _slots.release()
