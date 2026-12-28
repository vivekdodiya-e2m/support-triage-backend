
from app.database import SessionLocal
from app.models import Customer
from app.tools.billing_tools import lookup_invoice


def test_billing_tool():

    db = SessionLocal()

    try:
        customer = db.query(Customer).filter_by(
            email="aarav@example.com"
        ).first()

        if not customer:
            raise RuntimeError("Sample customer not found.")

        result = lookup_invoice(
            db=db,
            customer_id=customer.id,
            invoice_number="INV-1002"
        )

        print("\n===== BILLING TOOL TEST =====")
        print("Customer:", customer.name)
        print("Customer ID:", customer.id)
        print("Result:", result)

        assert result["success"] is True
        assert len(result["invoices"]) == 1
        assert result["invoices"][0]["invoice_number"] == "INV-1002"

        # Verify customer isolation
        other_customer = db.query(Customer).filter_by(
            email="diya@example.com"
        ).first()

        isolated_result = lookup_invoice(
            db=db,
            customer_id=other_customer.id,
            invoice_number="INV-1002"
        )

        assert isolated_result["success"] is False

        print("\nCustomer isolation: PASSED")
        print("Billing tool: PASSED")

    finally:
        db.close()


if __name__ == "__main__":
    test_billing_tool()
