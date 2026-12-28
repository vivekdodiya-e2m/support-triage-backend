
from sqlalchemy.orm import Session

from app.models import Invoice


def lookup_invoice(
    db: Session,
    customer_id: int,
    invoice_number: str | None = None
) -> dict:
    """
    Retrieve invoices belonging to a particular customer.

    If invoice_number is supplied, retrieve that invoice
    only if it belongs to the specified customer.
    """

    query = db.query(Invoice).filter(
        Invoice.customer_id == customer_id
    )

    if invoice_number:
        query = query.filter(
            Invoice.invoice_number == invoice_number
        )

    invoices = query.order_by(
        Invoice.created_at.desc()
    ).all()

    if not invoices:
        return {
            "success": False,
            "message": "No matching invoice found.",
            "invoices": []
        }

    results = []

    for invoice in invoices:
        results.append({
            "invoice_number": invoice.invoice_number,
            "amount": str(invoice.amount),
            "status": invoice.status,
            "due_date": invoice.due_date.isoformat()
        })

    return {
        "success": True,
        "message": "Invoice information retrieved.",
        "invoices": results
    }
