import io
import json
import zipfile
from datetime import datetime, timezone
from typing import Dict

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.core.cache import cached_call
from app.core.database import get_db, get_read_db
from app.models import Base
from app.models.finance import PaymentMethod
from app.models.system import AppSetting, AuditLog
from app.models.user import User
from app.services.audit_service import ensure_default_reference_data, log_audit

router = APIRouter(prefix="/settings", tags=["Settings & Backup"])


class SettingsUpdateIn(BaseModel):
    values: Dict[str, str]


@router.get("")
def get_settings_data(
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    def _build():
        rows = db.scalars(select(AppSetting).order_by(AppSetting.key.asc())).all()
        if not rows:
            ensure_default_reference_data(db)
            rows = db.scalars(select(AppSetting).order_by(AppSetting.key.asc())).all()
        methods = db.scalars(select(PaymentMethod).order_by(PaymentMethod.id.asc())).all()
        return {
            "settings": {r.key: r.value for r in rows},
            "payment_methods": [{"id": m.id, "name": m.name, "is_active": m.is_active} for m in methods],
        }

    return cached_call("settings:data", _build, ttl=30.0)


@router.put("")
def update_settings(
    payload: SettingsUpdateIn,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    for k, v in payload.values.items():
        existing = db.scalar(select(AppSetting).where(AppSetting.key == k))
        if existing:
            existing.value = str(v)
        else:
            db.add(AppSetting(key=k, value=str(v)))

    log_audit(
        db,
        user_id=owner.id,
        action="UPDATE_SETTINGS",
        entity_type="app_settings",
        summary=f"Updated application settings keys: {', '.join(payload.values.keys())}",
    )
    db.commit()
    return {"message": "Settings updated"}


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = 100,
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    logs = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 300))).all()
    return [
        {
            "id": l.id,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "summary": l.summary,
            "details_json": l.details_json,
            "ip_address": l.ip_address,
            "logged_at": l.logged_at,
        }
        for l in logs
    ]


@router.get("/backup")
def download_database_backup(
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    """Export an encrypted-ready full database JSON snapshot archive for backup."""
    snapshot = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "app": "FleetPro",
        "tables": {},
    }

    for table_name, table in Base.metadata.tables.items():
        if table_name == "users":
            # Exclude password_hash & reset tokens from backup export for safety
            rows = db.execute(select(table)).mappings().all()
            snapshot["tables"][table_name] = [
                {k: v for k, v in dict(r).items() if k not in ("password_hash", "reset_token_hash")}
                for r in rows
            ]
        else:
            rows = db.execute(select(table)).mappings().all()
            snapshot["tables"][table_name] = [dict(r) for r in rows]

    log_audit(
        db,
        user_id=owner.id,
        action="DATABASE_BACKUP",
        entity_type="system",
        summary="Exported full database backup archive",
    )
    db.commit()

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "fleetpro_backup.json",
            json.dumps(snapshot, indent=2, default=str),
        )

    filename = f"FleetPro_Backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
    return Response(
        content=zip_buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
