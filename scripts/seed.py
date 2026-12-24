
from datetime import date
from decimal import Decimal

from app.database import SessionLocal
from app.models import Customer, Invoice, Site, Conversation, Message


# --------------------------------------------------
# 1. SAMPLE CUSTOMERS
# --------------------------------------------------

CUSTOMERS = [
    ("Aarav Shah", "aarav@example.com", "Shah Technologies", "9876500001"),
    ("Diya Patel", "diya@example.com", "Patel Digital", "9876500002"),
    ("Rohan Mehta", "rohan@example.com", "Mehta Solutions", "9876500003"),
    ("Ananya Desai", "ananya@example.com", "Desai Enterprises", "9876500004"),
    ("Kabir Joshi", "kabir@example.com", "Joshi Networks", "9876500005"),
    ("Isha Trivedi", "isha@example.com", "Trivedi Webworks", "9876500006"),
    ("Arjun Shah", "arjun@example.com", "Shah Cloud Services", "9876500007"),
    ("Mira Shah", "mira@example.com", "Mira Innovations", "9876500008"),
    ("Dev Patel", "dev@example.com", "Dev Hosting", "9876500009"),
    ("Nisha Mehta", "nisha@example.com", "Mehta Web Studio", "9876500010"),
]


# --------------------------------------------------
# 2. INVOICE DATA
# Two invoices per customer
# --------------------------------------------------

INVOICES = [
    ("INV-1001", "aarav@example.com", "4999.00", "paid"),
    ("INV-1002", "aarav@example.com", "2999.00", "pending"),

    ("INV-1003", "diya@example.com", "5999.00", "paid"),
    ("INV-1004", "diya@example.com", "1999.00", "overdue"),

    ("INV-1005", "rohan@example.com", "8999.00", "pending"),
    ("INV-1006", "rohan@example.com", "3999.00", "paid"),

    ("INV-1007", "ananya@example.com", "2499.00", "paid"),
    ("INV-1008", "ananya@example.com", "1499.00", "pending"),

    ("INV-1009", "kabir@example.com", "7999.00", "overdue"),
    ("INV-1010", "kabir@example.com", "2999.00", "paid"),

    ("INV-1011", "isha@example.com", "4999.00", "pending"),
    ("INV-1012", "isha@example.com", "1999.00", "paid"),

    ("INV-1013", "arjun@example.com", "9999.00", "paid"),
    ("INV-1014", "arjun@example.com", "3999.00", "pending"),

    ("INV-1015", "mira@example.com", "3499.00", "paid"),
    ("INV-1016", "mira@example.com", "2499.00", "overdue"),

    ("INV-1017", "dev@example.com", "6999.00", "pending"),
    ("INV-1018", "dev@example.com", "1999.00", "paid"),

    ("INV-1019", "nisha@example.com", "8999.00", "paid"),
    ("INV-1020", "nisha@example.com", "2999.00", "pending"),
]


# --------------------------------------------------
# 3. WEBSITE DATA
# Exactly one website is DOWN
# --------------------------------------------------

SITES = [
    ("aarav.example.com", "https://aarav.example.com", "operational"),
    ("diya.example.com", "https://diya.example.com", "operational"),
    ("rohan.example.com", "https://rohan.example.com", "down"),
    ("ananya.example.com", "https://ananya.example.com", "operational"),
    ("kabir.example.com", "https://kabir.example.com", "operational"),
    ("isha.example.com", "https://isha.example.com", "operational"),
    ("arjun.example.com", "https://arjun.example.com", "operational"),
    ("mira.example.com", "https://mira.example.com", "operational"),
    ("dev.example.com", "https://dev.example.com", "operational"),
    ("nisha.example.com", "https://nisha.example.com", "operational"),
]


# --------------------------------------------------
# 4. TWENTY TEST CONVERSATIONS
# --------------------------------------------------

CASES = [
    {
        "key": "case-01",
        "email": "aarav@example.com",
        "priority": "normal",
        "messages": [
            ("customer", "Aarav", "Can you check the status of invoice INV-1002?")
        ]
    },
    {
        "key": "case-02",
        "email": "diya@example.com",
        "priority": "normal",
        "messages": [
            ("customer", "Diya", "Why is invoice INV-1004 overdue?")
        ]
    },
    {
        "key": "case-03",
        "email": "rohan@example.com",
        "priority": "normal",
        "messages": [
            ("customer", "Rohan", "Please explain my latest hosting bill.")
        ]
    },
    {
        "key": "case-04",
        "email": "ananya@example.com",
        "priority": "normal",
        "messages": [
            ("customer", "Ananya", "Can I get a copy of my latest invoice?")
        ]
    },
    {
        "key": "case-05",
        "email": "kabir@example.com",
        "priority": "high",
        "messages": [
            ("customer", "Kabir", "I have been charged twice. Please investigate.")
        ]
    },
    {
        "key": "case-06",
        "email": "isha@example.com",
        "priority": "normal",
        "messages": [
            ("customer", "Isha", "When is my next payment due?")
        ]
    },
    {
        "key": "case-07",
        "email": "arjun@example.com",
        "priority": "normal",
        "messages": [
            ("customer", "Arjun", "My website is not loading. Please check it.")
        ]
    },
    {
        "key": "case-08",
        "email": "mira@example.com",
        "priority": "high",
        "messages": [
            ("customer", "Mira", "My website is showing a server error.")
        ]
    },
    {
        "key": "case-09",
        "email": "rohan@example.com",
        "priority": "urgent",
        "messages": [
            ("customer", "Rohan", "My website is completely down. Please fix this urgently.")
        ]
    },
    {
        "key": "case-10",
        "email": "dev@example.com",
        "priority": "normal",
        "messages": [
            ("customer", "Dev", "Can you check whether my website is operational?")
        ]
    },
    {
        "key": "case-11",
        "email": "nisha@example.com",
        "priority": "normal",
        "messages": [
            ("customer", "Nisha", "My website is loading very slowly.")
        ]
    },
    {
        "key": "case-12",
        "email": "diya@example.com",
        "priority": "high",
        "messages": [
            ("customer", "Diya", "My domain is not connecting to the hosting server.")
        ]
    },
    {
        "key": "case-13",
        "email": "aarav@example.com",
        "priority": "normal",
        "messages": [
            ("customer", "Aarav", "I want to upgrade my hosting plan.")
        ]
    },
    {
        "key": "case-14",
        "email": "ananya@example.com",
        "priority": "normal",
        "messages": [
            ("customer", "Ananya", "What hosting packages do you offer?")
        ]
    },
    {
        "key": "case-15",
        "email": "kabir@example.com",
        "priority": "normal",
        "messages": [
            ("customer", "Kabir", "Can someone arrange a sales consultation?")
        ]
    },
    {
        "key": "case-16",
        "email": "isha@example.com",
        "priority": "normal",
        "messages": [
            ("customer", "Isha", "I need hosting for three new websites.")
        ]
    },
    {
        "key": "case-17",
        "email": "mira@example.com",
        "priority": "high",
        "messages": [
            ("customer", "Mira", "I want to speak with a human support executive.")
        ]
    },
    {
        "key": "case-18",
        "email": "dev@example.com",
        "priority": "normal",
        "messages": [
            ("customer", "Dev", "Please escalate my unresolved technical issue to a human.")
        ]
    },
    {
        "key": "case-19",
        "email": "rohan@example.com",
        "priority": "high",
        "messages": [
            ("customer", "Rohan", "Can you explain invoice INV-1005?"),
            ("agent", "billing", "Your invoice is pending. Let me help with the billing details."),
            ("customer", "Rohan", "Actually, my website is also down. Can you check it?")
        ]
    },
    {
        "key": "case-20",
        "email": "nisha@example.com",
        "priority": "normal",
        "messages": [
            ("customer", "Nisha", "I want to upgrade my hosting, but first I need to know if my current website is healthy.")
        ]
    },
]


# --------------------------------------------------
# 5. SEED DATABASE
# --------------------------------------------------

def seed_database():

    db = SessionLocal()

    try:
        customers_by_email = {}

        # Customers
        for name, email, company, phone in CUSTOMERS:

            customer = db.query(Customer).filter_by(
                email=email
            ).first()

            if customer is None:
                customer = Customer(email=email)
                db.add(customer)

            customer.name = name
            customer.company = company
            customer.phone = phone

            customers_by_email[email] = customer

        db.flush()

        # Invoices
        for number, email, amount, status in INVOICES:

            invoice = db.query(Invoice).filter_by(
                invoice_number=number
            ).first()

            if invoice is None:
                invoice = Invoice(invoice_number=number)
                db.add(invoice)

            invoice.customer_id = customers_by_email[email].id
            invoice.amount = Decimal(amount)
            invoice.status = status
            invoice.due_date = date(2027, 1, 15)

        # Websites
        for domain, url, status in SITES:

            site = db.query(Site).filter_by(
                domain=domain
            ).first()

            if site is None:
                site = Site(domain=domain)
                db.add(site)

            site.customer_id = customers_by_email[
                domain.split(".")[0] + "@example.com"
            ].id
            site.url = url
            site.status = status

        db.flush()

        # Existing seeded conversation markers
        existing_markers = {
            row[0]
            for row in db.query(Message.sender_name).filter(
                Message.sender_name.like("seed:v1:%")
            ).all()
        }

        conversations_created = 0

        # Test conversations
        for case in CASES:

            marker = f"seed:v1:{case['key']}"

            if marker in existing_markers:
                continue

            conversation = Conversation(
                customer_id=customers_by_email[case["email"]].id,
                current_agent="router",
                status="open",
                priority=case["priority"]
            )

            db.add(conversation)
            db.flush()

            # Internal test-case marker
            db.add(Message(
                conversation_id=conversation.id,
                sender_type="system",
                sender_name=marker,
                content=f"Seeded test scenario: {case['key']}"
            ))

            # Conversation history
            for sender_type, sender_name, content in case["messages"]:
                db.add(Message(
                    conversation_id=conversation.id,
                    sender_type=sender_type,
                    sender_name=sender_name,
                    content=content
                ))

            conversations_created += 1

        db.commit()

        print("\n========== SEED SUCCESS ==========")
        print(f"Customers: {len(CUSTOMERS)}")
        print(f"Invoices: {len(INVOICES)}")
        print(f"Websites: {len(SITES)}")
        print(f"New conversations: {conversations_created}")
        print(f"Total test cases: {len(CASES)}")
        print("One website is deliberately DOWN.")
        print("==================================\n")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
