from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.routers.deps import get_ctx, require
from app.schemas.assets import AssetOut
from app.services import asset_service, audit_service
from app.services.context import Principal, RequestContext

router = APIRouter(prefix="/assets", tags=["assets"])


@router.post("", response_model=AssetOut, status_code=201)
def upload(file: UploadFile = File(...), db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx),
           principal: Principal = Depends(require("asset:create"))):
    asset = asset_service.create_asset(db, ctx, principal, file)
    db.commit()
    return asset_service.asset_view(asset)


@router.get("/{asset_id}", response_model=AssetOut)
def get_asset(asset_id: str, db: Session = Depends(get_db), _: Principal = Depends(require("asset:read"))):
    return asset_service.asset_view(asset_service.get_asset_or_404(db, asset_id))


@router.get("/{asset_id}/content")
def get_content(asset_id: str, db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx),
                principal: Principal = Depends(require("asset:read"))):
    asset = asset_service.get_asset_or_404(db, asset_id)
    data = asset_service.read_bytes(asset)
    audit_service.record(db, ctx, principal, "asset", "asset.content.read", target_type="asset", target_id=asset.id)
    db.commit()
    return Response(content=data, media_type=asset.mime_type, headers={
        "Content-Disposition": f'inline; filename="{asset.original_filename}"',
        "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})
