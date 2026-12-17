import csv
from datetime import timedelta

from sqlalchemy import select

from ..config import get_settings
from ..models import BackgroundJob, Company, utc_now


def csv_cell(value: object) -> str:
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def export_companies(db, job: BackgroundJob) -> dict:
    root = get_settings().export_storage_path.resolve()
    root.mkdir(parents=True, exist_ok=True)
    path = (root / f"{job.id}.csv").resolve()
    if not path.is_relative_to(root):
        raise ValueError("unsafe export path")
    companies = db.scalars(
        select(Company).where(Company.org_id == job.org_id, Company.status == "active").order_by(Company.created_at)
    ).all()
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "legal_name", "country_code", "region", "website", "version"])
        for company in companies:
            writer.writerow(
                [
                    csv_cell(company.id),
                    csv_cell(company.legal_name),
                    csv_cell(company.country_code),
                    csv_cell(company.region),
                    csv_cell(company.website),
                    company.version,
                ]
            )
    return {
        "file_name": path.name,
        "count": len(companies),
        "expires_at": (utc_now() + timedelta(days=1)).isoformat(),
        "status": "ready",
    }
