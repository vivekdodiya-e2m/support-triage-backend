
from app.database import SessionLocal
from app.models import Customer, Invoice, Site, Conversation, Message

db = SessionLocal()

try:
    print("\n===== RAILWAY DATABASE VERIFICATION =====")

    print("Customers:", db.query(Customer).count())
    print("Invoices:", db.query(Invoice).count())
    print("Websites:", db.query(Site).count())
    print("Conversations:", db.query(Conversation).count())
    print("Messages:", db.query(Message).count())

    down_sites = db.query(Site).filter_by(status="down").all()

    print("\nWebsites currently DOWN:")

    for site in down_sites:
        print(site.domain)

    topic_change = db.query(Message).filter(
        Message.sender_name == "Rohan",
        Message.content.like("%website is also down%")
    ).count()

    print("\nTopic-change test message found:", topic_change)

    assert db.query(Customer).count() == 10
    assert db.query(Invoice).count() == 20
    assert db.query(Site).count() == 10
    assert db.query(Conversation).count() == 20
    assert len(down_sites) == 1
    assert topic_change == 1

    print("\nSUCCESS: All seed-data checks passed!")

finally:
    db.close()
