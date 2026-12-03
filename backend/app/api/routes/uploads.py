from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from app.api.deps import get_current_owner
from app.core.storage import resolve_upload_path
from app.models.user import User

router = APIRouter(prefix="/uploads", tags=["Files"])


@router.get("/{relative_path:path}")
def download_uploaded_file(
    relative_path: str,
    _: User = Depends(get_current_owner),
):
    path = resolve_upload_path(relative_path)
    return FileResponse(path)
