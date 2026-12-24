from sqlalchemy import inspect
from app.database import engine

inspector = inspect(engine)

tables = inspector.get_table_names()

print("\nTables present in Railway PostgreSQL:\n")

for table in tables:
    print("-", table)

expected = {
    "customers",
    "invoices",
    "sites",
    "conversations",
    "messages",
    "handoffs",
    "tickets"
}

assert expected.issubset(set(tables)), "Some tables are missing!"

print("\nSUCCESS: All seven application tables exist!")