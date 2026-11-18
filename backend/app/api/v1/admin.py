from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.ai_engine.rag.ingestion import (
    DestinationDatasetUploadRequest,
    DestinationDatasetUploadResponse,
    ingest_destination_dataset,
    seed_lisbon_destination,
)
from app.api.deps import require_roles
from app.core.security import UserRole
from app.database.session import get_db
from app.models.user import User

router = APIRouter(prefix="/admin/destinations", tags=["Admin Venue Dataset Management"])


@router.post(
    "/upload",
    response_model=DestinationDatasetUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Validate and ingest a destination venue dataset (Admin only per PRD Section 6.3)",
)
def upload_destination_dataset_endpoint(
    payload: DestinationDatasetUploadRequest,
    _admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> DestinationDatasetUploadResponse:
    return ingest_destination_dataset(db, payload)


@router.post(
    "/seed",
    response_model=DestinationDatasetUploadResponse,
    status_code=status.HTTP_200_OK,
    summary="Idempotently seed the local Lisbon destination dataset (Admin only)",
)
def seed_default_destination_endpoint(
    _admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> DestinationDatasetUploadResponse:
    return seed_lisbon_destination(db)
