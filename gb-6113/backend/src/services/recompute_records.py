from sqlalchemy import select

from src.models.recomputes import recomputes


def list_recomputes(db, run_id=None, correction_id=None):
    statement = select(recomputes).order_by(recomputes.c.id.desc()).limit(200)
    if run_id is not None:
        statement = select(recomputes).where(recomputes.c.run_id == run_id).order_by(recomputes.c.id)
    if correction_id is not None:
        statement = select(recomputes).where(
            recomputes.c.correction_id == correction_id
        ).order_by(recomputes.c.id)
    return [dict(row) for row in db.execute(statement).mappings()]
