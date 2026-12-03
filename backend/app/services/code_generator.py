from sqlalchemy import func, select
from sqlalchemy.orm import Session


def generate_code(db: Session, model, code_column: str, prefix: str, pad: int = 3) -> str:
    """Generate sequential human-readable business codes like VEH-001, BKG-012."""
    col = getattr(model, code_column)
    count = db.scalar(select(func.count(model.id))) or 0
    next_num = count + 1
    while True:
        candidate = f"{prefix}-{str(next_num).zfill(pad)}"
        exists = db.scalar(select(model.id).where(col == candidate))
        if not exists:
            return candidate
        next_num += 1
