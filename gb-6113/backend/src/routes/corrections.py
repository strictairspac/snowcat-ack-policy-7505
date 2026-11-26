from fastapi import APIRouter, Depends

from src.config.resources import engine
from src.controllers.access import identity, operator
from src.controllers.workbench import new_correction, recompute_history
from src.schemas.corrections import CorrectionEntry, CorrectionInput, RecomputeEntry
from src.services import corrections

router = APIRouter(prefix="/corrections", tags=["Corrections"])


@router.get("", response_model=list[CorrectionEntry], dependencies=[Depends(identity)])
def list_corrections():
    with engine.connect() as db:
        return corrections.list_entries(db)


@router.post("", response_model=CorrectionEntry, status_code=201)
def register(form: CorrectionInput, user=Depends(operator)):
    return new_correction(form, user)


@router.get("/{correction_id}", response_model=CorrectionEntry, dependencies=[Depends(identity)])
def correction_detail(correction_id: int):
    with engine.connect() as db:
        return corrections.get(db, correction_id)


@router.get("/{correction_id}/recomputes",
            response_model=list[RecomputeEntry], dependencies=[Depends(identity)])
def correction_recomputes(correction_id: int):
    return recompute_history(correction_id=correction_id)
