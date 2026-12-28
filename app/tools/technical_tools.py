
from sqlalchemy.orm import Session

from app.models import Site


def check_site_status(
    db: Session,
    customer_id: int,
    domain: str | None = None
) -> dict:
    """
    Retrieve website status for a specific customer.
    Customers cannot access another customer's sites.
    """

    query = db.query(Site).filter(
        Site.customer_id == customer_id
    )

    if domain:
        query = query.filter(Site.domain == domain)

    sites = query.all()

    if not sites:
        return {
            "success": False,
            "message": "No matching website found.",
            "sites": []
        }

    results = []

    for site in sites:
        results.append({
            "domain": site.domain,
            "url": site.url,
            "status": site.status,
            "last_checked_at": (
                site.last_checked_at.isoformat()
                if site.last_checked_at else None
            )
        })

    return {
        "success": True,
        "message": "Website information retrieved.",
        "sites": results
    }
