import psycopg2
import json
import pandas as pd
import numpy as np
from datetime import datetime
import random

# Your InsForge PostgreSQL connection
DB_CONFIG = {
    "host": "7qqa3ax5.ap-southeast.database.insforge.app",
    "port": 5432,
    "dbname": "insforge",
    "user": "postgres",
    "password": "69e99917f4e5deb1d3cf4aa5517ad66e",
    "sslmode": "require"
}

def init_insforge_db():
    """Create table for all 4 agents"""
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()
    
    cur.execute("""
    CREATE TABLE IF NOT EXISTS guardianai_transactions (
        id SERIAL PRIMARY KEY,
        agent_name VARCHAR(50),
        user_id VARCHAR(50),
        amount DECIMAL(10,2),
        merchant_id VARCHAR(50),
        device_id VARCHAR(100),
        ip_country VARCHAR(10),
        timestamp BIGINT,
        transaction_history JSONB,
        risk_score DECIMAL(3,2),
        decision VARCHAR(20),
        created_at TIMESTAMP DEFAULT NOW()
    )
    """)
    conn.commit()
    cur.close()
    conn.close()
    print("✅ Database table created!")

def generate_synthetic_transaction(agent_name, is_fraud=False):
    """Generate realistic Indian transaction"""
    user_id = f"U{random.randint(10000, 99999)}"
    merchant_id = f"M{random.randint(100, 999)}"
    device_id = f"web_{random.randint(100000, 999999)}"
    ip_country = random.choice(["IN", "US", "SG"])
    
    if is_fraud:
        # Fraud patterns
        amount = random.choice([1.00, 9999.99, 50000.00])  # Tiny or huge
        history = [100, 100, 100, 9999]  # Velocity attack
        risk_score = round(random.uniform(0.7, 1.0), 2)
        decision = random.choice(["BLOCK", "REVIEW"])
    else:
        # Normal patterns
        amount = round(random.uniform(100, 5000), 2)
        history = [amount * 0.8, amount * 1.1, amount * 0.9]
        risk_score = round(random.uniform(0.0, 0.3), 2)
        decision = "ALLOW"
    
    return {
        "user_id": user_id,
        "amount": amount,
        "merchant_id": merchant_id,
        "device_id": device_id,
        "ip_country": ip_country,
        "timestamp": int(datetime.now().timestamp()),
        "transaction_history": history,
        "risk_score": risk_score,
        "decision": decision
    }

def generate_and_store_for_agents(total_samples=15000):
    """Generate & store data for all 4 agents"""
    init_insforge_db()
    
    agents = {
        'pec-agent3': 0.15,
        'pec-risk-a3': 0.25,
        'alert-block-agent': 0.35,
        'guardian-ai-trans-monitor': 0.20
    }
    
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()
    
    for agent_name, fraud_ratio in agents.items():
        print(f"Generating {total_samples//4} samples for {agent_name}...")
        
        for _ in range(total_samples//4):
            is_fraud = random.random() < fraud_ratio
            txn = generate_synthetic_transaction(agent_name, is_fraud)
            
            cur.execute("""
            INSERT INTO guardianai_transactions 
            (agent_name, user_id, amount, merchant_id, device_id, ip_country, 
             timestamp, transaction_history, risk_score, decision)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                agent_name, txn['user_id'], txn['amount'], txn['merchant_id'],
                txn['device_id'], txn['ip_country'], txn['timestamp'],
                json.dumps(txn['transaction_history']),
                txn['risk_score'], txn['decision']
            ))
        
        conn.commit()
    
    cur.close()
    conn.close()
    print("✅ All 4 agents data stored in InsForge PostgreSQL!")
    print_data_summary()

def print_data_summary():
    """Verify data was stored"""
    conn = psycopg2.connect(**DB_CONFIG)
    df = pd.read_sql("SELECT agent_name, COUNT(*) as count FROM guardianai_transactions GROUP BY agent_name", conn)
    conn.close()
    print("\n📊 Data Summary:")
    print(df)

if __name__ == "__main__":
    generate_and_store_for_agents(15000)
