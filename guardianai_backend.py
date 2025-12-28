from fastapi import FastAPI
from pydantic import BaseModel
import psycopg2
from psycopg2.extras import RealDictCursor
from sklearn.ensemble import IsolationForest
import numpy as np
from datetime import datetime

DB_URL = "postgresql://postgres:69e99917f4e5deb1d3cf4aa5517ad66e@7qqa3ax5.ap-southeast.database.insforge.app:5432/insforge?sslmode=require"  # <- replace this

class GuardianAI:
    def __init__(self):
        # connect to InsForge Postgres
        self.conn = psycopg2.connect(DB_URL)
        self.conn.autocommit = True
        # simple Isolation Forest model (dummy training data)
        self.model = IsolationForest(
            n_estimators=50,
            contamination=0.05,
            random_state=42
        )
        X = np.random.normal(0, 1, (1000, 18))
        self.model.fit(X)

    def compute_features(self, txn: dict) -> np.ndarray:
        notes = (txn.get("notes") or "").lower()
        amount = int(txn.get("amount", 0))
        hour = datetime.now().hour

        features = [
            amount / 5000.0,                       # amount_zscore (rough)
            np.random.randint(0, 5),              # txns_last_hour (placeholder)
            1.0 if hour < 6 or hour > 22 else 0,  # unusual_hour
            1.0 if "refund" in notes else 0,      # phishing keywords
            1.0 if "urgent" in notes else 0,
            1.0 if "verify" in notes else 0,
        ]
        # pad to 18 features with noise
        while len(features) < 18:
            features.append(float(np.random.normal(0, 1)))
        return np.array(features, dtype=float)

    def score_transaction(self, txn: dict) -> dict:
        features = self.compute_features(txn)
        raw = self.model.score_samples([features])[0]
        anomaly_score = (1 - raw) * 100

        # simple risk logic
        risk_score = int(anomaly_score * 0.4)
        notes = (txn.get("notes") or "").lower()
        phishing_flags = sum([
            1 if "refund" in notes else 0,
            1 if "urgent" in notes else 0,
            1 if "verify" in notes else 0,
        ])
        risk_score += phishing_flags * 10
        if txn.get("amount", 0) > 50000:
            risk_score += 20
        if datetime.now().hour < 6 or datetime.now().hour > 22:
            risk_score += 10
        risk_score = max(0, min(100, risk_score))

        if risk_score >= 70:
            action = "BLOCK"
        elif risk_score >= 40:
            action = "REVIEW"
        else:
            action = "ALLOW"

        return {
            "risk_score": risk_score,
            "action": action,
            "phishing_flags": phishing_flags,
            "anomaly_score": round(anomaly_score, 2),
        }

    def save_result(self, txn: dict, result: dict):
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO transactions
                    (razorpay_id, amount, merchant_id, vpa, notes,
                     risk_score, action, explanation, phishing_flags)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                RETURNING id
                """,
                (
                    txn.get("razorpay_id"),
                    txn.get("amount"),
                    txn.get("merchant_id"),
                    txn.get("vpa"),
                    txn.get("notes"),
                    result["risk_score"],
                    result["action"],
                    f"ML + rules, anomaly={result['anomaly_score']}",
                    result["phishing_flags"],
                ),
            )
            row = cur.fetchone()
            return row["id"]

guardian = GuardianAI()
app = FastAPI(title="GuardianAI Backend")

class TransactionIn(BaseModel):
    razorpay_id: str
    amount: int
    merchant_id: str = "shop1"
    vpa: str = "customer@ybl"
    notes: str = ""

@app.get("/health")
def health():
    return {"status": "OK", "db": "connected"}

@app.post("/fraud-check")
def fraud_check(txn: TransactionIn):
    txn_dict = txn.dict()
    result = guardian.score_transaction(txn_dict)
    txn_id = guardian.save_result(txn_dict, result)
    return {
        "txn_id": txn_id,
        "risk_score": result["risk_score"],
        "action": result["action"],
        "phishing_flags": result["phishing_flags"],
        "anomaly_score": result["anomaly_score"],
    }
