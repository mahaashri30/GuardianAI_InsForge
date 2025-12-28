import razorpay
from fastapi import FastAPI, Request
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
import httpx

# Razorpay test keys
RAZORPAY_KEY_ID = "rzp_test_RwiJUPVj3qsj0C"
RAZORPAY_KEY_SECRET = "Zol5YFo7C5C21byI1ZN9FvM5"

app = FastAPI(title="GuardianAI + Razorpay Demo")

# CORS – only ONE app, CORS attached to it
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5500", "http://localhost:5500"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))

AGENT_URLS = [
    "https://guardian-ai-trans-monitor.onrender.com/fraud-check",
    "https://pec-agent3.onrender.com/fraud-check",
    "https://pec-risk-a3.onrender.com/fraud-check",
    "https://alert-block-agent.onrender.com/fraud-check",
]

class CreatePayment(BaseModel):
    amount: int          # in rupees
    user_id: str
    merchant_id: str = "demo_merchant"
    device_id: str = "web_demo"
    ip_country: str = "IN"


def combine_agent_results(results):
    """ALLOW / REVIEW / DENY based on agents."""
    final = "ALLOW"
    for r in results:
        data = r.get("data") or {}
        action = data.get("action") or data.get("decision")
        if not action:
            continue
        if action in ("BLOCK", "DENY"):
            return "DENY"
        if action == "REVIEW" and final == "ALLOW":
            final = "REVIEW"
    return final


@app.post("/precheck-and-create-order")
async def precheck_and_create_order(req: CreatePayment):
    # Step 1: build transaction for agents (before payment)
    txn = {
        "user_id": req.user_id,
        "amount": req.amount,
        "merchant_id": req.merchant_id,
        "device_id": req.device_id,
        "ip_country": req.ip_country,
        "timestamp": 0,
        "transaction_id": "init_only",
        "user_transaction_history": []
    }

    # Step 2: call all agents
    results = []
    async with httpx.AsyncClient(timeout=5.0) as http_client:
        for url in AGENT_URLS:
            try:
                resp = await http_client.post(url, json=txn)
                results.append({
                    "agent": url,
                    "ok": resp.status_code,
                    "data": resp.json()
                })
            except Exception as e:
                results.append({
                    "agent": url,
                    "ok": 0,
                    "error": str(e)
                })

    decision = combine_agent_results(results)

    # Step 3: if DENY → do not create Razorpay order
    if decision == "DENY":
        return {
            "allowed": False,
            "decision": "DENY",
            "agents": results
        }

    # Step 4: ALLOW or REVIEW → create Razorpay order now
    order = client.order.create({
        "amount": req.amount * 100,
        "currency": "INR",
        "receipt": f"rcpt_{req.user_id}",
        "notes": {
            "user_id": req.user_id,
            "merchant_id": req.merchant_id
        }
    })

    return {
        "allowed": True,
        "decision": decision,  # ALLOW or REVIEW
        "order_id": order["id"],
        "amount": req.amount,
        "key_id": RAZORPAY_KEY_ID,
        "agents": results
    }


# Optional: keep webhook to log what actually got paid
@app.post("/razorpay-webhook")
async def razorpay_webhook(request: Request):
    payload = await request.json()
    payment = payload["payload"]["payment"]["entity"]

    return {
        "payment_id": payment["id"],
        "status": payment["status"],
    }
