#app/firefly_client.py


import os, aiohttp

FIREFLY_BASE  = os.getenv("FIREFLY_BASE", "http://localhost:8080")
FIREFLY_TOKEN = os.getenv("FIREFLY_TOKEN", "")

async def create_expense_tx(amount, currency, date, description,
                            asset_account_id, expense_account_id):
    url = f"{FIREFLY_BASE}/api/v1/transactions"
    payload = {
        "apply_rules": True,
        "group_title": description or "Receipt",
        "transactions": [{
            "type": "withdrawal",
            "date": date,                      # "YYYY-MM-DD"
            "amount": str(amount),
            "currency_code": currency,         # למשל ILS
            "description": description,
            "source_id": asset_account_id,     # Asset account id
            "destination_id": expense_account_id  # Expense account id
        }]
    }
    headers = {"Authorization": f"Bearer {FIREFLY_TOKEN}",
               "Content-Type": "application/json"}

    async with aiohttp.ClientSession(headers=headers) as s:
        async with s.post(url, json=payload) as r:
            return r.status < 300
