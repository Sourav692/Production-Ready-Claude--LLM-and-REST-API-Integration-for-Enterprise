"""The payment system of an old bank, for the challenge. It has never heard of idempotency keys.

POST /payments {"reference": "...", "amount": 100}   pays, every time you ask
GET /payments?reference=...                          lists the payments with this reference"""
import asyncio

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Old bank")
app.state.payments = []
app.state.plan = []  # what happens to the next requests to pay: lost, never_arrived or refused
app.state.blind = False  # True: the list is out of order


class Payment(BaseModel):
    reference: str
    amount: int


@app.post("/payments", status_code=201)
async def pay(payment: Payment):
    event = app.state.plan.pop(0) if app.state.plan else ""
    if event == "refused":
        raise HTTPException(409, "Account closed")
    if event == "never_arrived":
        raise HTTPException(504, "Gateway timeout")
    await asyncio.sleep(0.01)
    app.state.payments.append(payment)
    if event == "lost":
        raise HTTPException(504, "Gateway timeout")  # the same words as above, but the money is gone
    return payment


@app.get("/payments")
async def find(reference: str) -> list[Payment]:
    if app.state.blind:
        raise HTTPException(503, "Try again later")
    return [payment for payment in app.state.payments if payment.reference == reference]
