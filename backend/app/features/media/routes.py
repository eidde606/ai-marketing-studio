"""Authenticated HeyGen asset endpoints."""

import json
import os
import httpx
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from sqlalchemy.orm import Session

from app.auth import get_authenticated_principal, verify_token
from app.database import get_db
from app.errors import ApplicationError, ErrorKind
from app.features.access.principal import AuthenticatedPrincipal
from app.http_errors import http_error
from . import asset_access_service, generation_service, workflows_service
from .heygen_provider import HeyGenConfigurationError
from .schemas import (
    AvatarLookPage,
    AvatarOwnership,
    AvatarType,
    HeyGenAssetAssignmentRequest,
    HeyGenGenerationRequest,
    HeyGenGenerationResponse,
    HeyGenVoicePage,
    ImageReuseRequest,
    ImageRevisionRequest,
    VoiceType,
)

router = APIRouter(dependencies=[Depends(verify_token)])
webhook_router = APIRouter()


@router.post("/drafts/{draft_id}/upload-video")
def upload_draft_video(
    draft_id: str,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    try:
        draft = workflows_service.prepare_manual_video_upload(
            db,
            principal,
            draft_id,
        )
        if file.content_type != "video/mp4":
            raise http_error(
                ApplicationError(
                    ErrorKind.UNSUPPORTED_MEDIA,
                    "Only MP4 videos are supported",
                )
            )
        video_bytes = file.file.read(workflows_service.MAX_MANUAL_VIDEO_SIZE + 1)
        if len(video_bytes) > workflows_service.MAX_MANUAL_VIDEO_SIZE:
            raise http_error(
                ApplicationError(
                    ErrorKind.TOO_LARGE,
                    "Video exceeds the 100 MB limit",
                )
            )
        return workflows_service.save_manual_video_upload(
            db,
            principal,
            draft,
            video_bytes,
        )
    except ApplicationError as exc:
        raise http_error(exc) from exc


@router.post("/drafts/{draft_id}/upload-image")
def upload_draft_image(
    draft_id: str,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    try:
        _context, draft = workflows_service.prepare_manual_image_upload(
            db,
            principal,
            draft_id,
        )
        image_bytes = file.file.read(
            workflows_service.MAX_MANUAL_IMAGE_SIZE + 1,
        )
        if len(image_bytes) > workflows_service.MAX_MANUAL_IMAGE_SIZE:
            raise http_error(
                ApplicationError(
                    ErrorKind.TOO_LARGE,
                    "Image exceeds the 20 MB limit",
                )
            )
        return workflows_service.save_manual_image_upload(
            db,
            principal,
            draft,
            image_bytes,
        )
    except ApplicationError as exc:
        raise http_error(exc) from exc


@router.get("/drafts/{draft_id}/reusable-images")
def get_reusable_images(
    draft_id: str,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return workflows_service.list_reusable_images(
            db,
            principal,
            draft_id,
        )
    except ApplicationError as exc:
        raise http_error(exc) from exc


@router.post("/drafts/{draft_id}/reuse-image")
def reuse_draft_image(
    draft_id: str,
    request: ImageReuseRequest,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return workflows_service.reuse_image(
            db,
            principal,
            draft_id,
            request.source_draft_id,
        )
    except ApplicationError as exc:
        raise http_error(exc) from exc


@router.get("/drafts/{draft_id}/video-preview")
def get_draft_video_preview(
    draft_id: str,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return workflows_service.video_preview(db, principal, draft_id)
    except ApplicationError as exc:
        raise http_error(exc) from exc


@router.post("/drafts/{draft_id}/generate-image")
def generate_draft_image(
    draft_id: str,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return workflows_service.generate_image(db, principal, draft_id)
    except ApplicationError as exc:
        raise http_error(exc) from exc


@router.get("/drafts/{draft_id}/image")
def get_draft_image(
    draft_id: str,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return workflows_service.image_preview(db, principal, draft_id)
    except ApplicationError as exc:
        raise http_error(exc) from exc


@router.post("/drafts/{draft_id}/reset-image")
def reset_stuck_image(
    draft_id: str,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return workflows_service.reset_image(db, principal, draft_id)
    except ApplicationError as exc:
        raise http_error(exc) from exc


@router.post(
    "/drafts/{draft_id}/image-revisions",
    status_code=201,
)
def create_image_revision(
    draft_id: str,
    request: ImageRevisionRequest,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return workflows_service.create_image_revision(
            db,
            principal,
            draft_id,
            request.instructions,
        )
    except ApplicationError as exc:
        raise http_error(exc) from exc


@router.get("/drafts/{draft_id}/image-revisions")
def list_image_revisions(
    draft_id: str,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return workflows_service.list_image_revisions(db, principal, draft_id)
    except ApplicationError as exc:
        raise http_error(exc) from exc


@router.post("/drafts/{draft_id}/image-revisions/{revision_id}/accept")
def accept_image_revision(
    draft_id: str,
    revision_id: str,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return workflows_service.accept_image_revision(
            db,
            principal,
            draft_id,
            revision_id,
        )
    except ApplicationError as exc:
        raise http_error(exc) from exc


@router.post("/drafts/{draft_id}/image-revisions/{revision_id}/reject")
def reject_image_revision(
    draft_id: str,
    revision_id: str,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return workflows_service.reject_image_revision(
            db,
            principal,
            draft_id,
            revision_id,
        )
    except ApplicationError as exc:
        raise http_error(exc) from exc


def _raise_provider_error(exc: Exception) -> None:
    if isinstance(exc, HeyGenConfigurationError):
        raise HTTPException(
            status_code=503,
            detail="AI Video Studio is not configured",
        ) from exc
    if isinstance(exc, httpx.HTTPStatusError):
        raise HTTPException(
            status_code=502,
            detail="The video service could not return the requested assets",
        ) from exc
    if isinstance(exc, httpx.RequestError):
        raise HTTPException(
            status_code=502,
            detail="The video service connection failed",
        ) from exc
    raise HTTPException(
        status_code=502,
        detail="The video service returned an invalid asset response",
    ) from exc


@router.get("/heygen/avatars")
def list_legacy_avatars(
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return asset_access_service.list_platform_stock_avatars(db, principal)
    except (httpx.HTTPError, HeyGenConfigurationError, ValueError) as exc:
        _raise_provider_error(exc)


@router.get("/heygen/voices")
def list_legacy_voices(
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return asset_access_service.list_platform_stock_voices(db, principal)
    except (httpx.HTTPError, HeyGenConfigurationError, ValueError) as exc:
        _raise_provider_error(exc)


@router.post(
    "/businesses/{business_id}/heygen/assets/assignments",
    status_code=201,
)
def assign_private_heygen_asset(
    business_id: str,
    request: HeyGenAssetAssignmentRequest,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return asset_access_service.assign_private_asset(
            db,
            principal,
            business_id,
            request.asset_type,
            request.provider_asset_id,
        )
    except ApplicationError as exc:
        raise http_error(exc) from exc


@router.post("/businesses/{business_id}/heygen/assets/assignments/revoke")
def revoke_private_heygen_asset(
    business_id: str,
    request: HeyGenAssetAssignmentRequest,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        asset_access_service.remove_private_asset(
            db,
            principal,
            business_id,
            request.asset_type,
            request.provider_asset_id,
        )
        return {"revoked": True}
    except ApplicationError as exc:
        raise http_error(exc) from exc


@router.get("/heygen/assets/avatars", response_model=AvatarLookPage)
def list_avatar_assets(
    business_id: str | None = None,
    avatar_type: AvatarType | None = None,
    ownership: AvatarOwnership = "private",
    limit: int = Query(default=20, ge=1, le=50),
    token: str | None = Query(default=None, min_length=1, max_length=4096),
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return asset_access_service.list_avatar_assets(
            db,
            principal,
            business_id,
            avatar_type=avatar_type,
            ownership=ownership,
            limit=limit,
            token=token,
        )
    except ApplicationError as exc:
        raise http_error(exc) from exc
    except (httpx.HTTPError, HeyGenConfigurationError, ValueError) as exc:
        _raise_provider_error(exc)


@router.get("/heygen/assets/voices", response_model=HeyGenVoicePage)
def list_voice_assets(
    business_id: str | None = None,
    voice_type: VoiceType = Query(default="private", alias="type"),
    limit: int = Query(default=20, ge=1, le=100),
    token: str | None = Query(default=None, min_length=1, max_length=4096),
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return asset_access_service.list_voice_assets(
            db,
            principal,
            business_id,
            voice_type=voice_type,
            limit=limit,
            token=token,
        )
    except ApplicationError as exc:
        raise http_error(exc) from exc
    except (httpx.HTTPError, HeyGenConfigurationError, ValueError) as exc:
        _raise_provider_error(exc)


@router.post(
    "/businesses/{business_id}/drafts/{draft_id}/heygen-generation",
    response_model=HeyGenGenerationResponse,
)
def submit_video_generation(
    business_id: str,
    draft_id: str,
    request: HeyGenGenerationRequest,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return generation_service.submit_generation(
            db,
            principal=principal,
            business_id=business_id,
            draft_id=draft_id,
            request=request,
        )
    except ApplicationError as exc:
        raise http_error(exc) from exc


@router.get("/businesses/{business_id}/heygen/usage")
def get_heygen_usage(
    business_id: str,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    from . import usage_service

    try:
        return usage_service.usage(db, principal, business_id)
    except ApplicationError as exc:
        raise http_error(exc) from exc


@router.get(
    "/businesses/{business_id}/drafts/{draft_id}/heygen-generation",
    response_model=HeyGenGenerationResponse,
)
def get_video_generation_status(
    business_id: str,
    draft_id: str,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return generation_service.get_latest_generation(
            db,
            principal=principal,
            business_id=business_id,
            draft_id=draft_id,
        )
    except ApplicationError as exc:
        raise http_error(exc) from exc


@router.post(
    "/businesses/{business_id}/drafts/{draft_id}/heygen-generation/reconcile",
    response_model=HeyGenGenerationResponse,
)
def reconcile_video_generation(
    business_id: str,
    draft_id: str,
    principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    db: Session = Depends(get_db),
):
    try:
        return generation_service.get_latest_generation(
            db,
            principal=principal,
            business_id=business_id,
            draft_id=draft_id,
        )
    except ApplicationError as exc:
        raise http_error(exc) from exc


@webhook_router.post("/webhooks/heygen", status_code=202)
async def receive_heygen_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    body_chunks = []
    body_size = 0
    async for chunk in request.stream():
        body_size += len(chunk)
        if body_size > 64 * 1024:
            raise HTTPException(status_code=413, detail="Webhook payload is too large")
        body_chunks.append(chunk)
    raw_body = b"".join(body_chunks)
    if not generation_service.verify_webhook_signature(
        raw_body,
        request.headers.get("signature"),
    ):
        if not os.getenv("HEYGEN_WEBHOOK_SECRET"):
            raise HTTPException(
                status_code=503, detail="HeyGen webhook is not configured"
            )
        raise HTTPException(status_code=401, detail="Invalid HeyGen webhook signature")

    try:
        event = json.loads(raw_body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Invalid webhook JSON") from exc

    event_type = event.get("event_type") if isinstance(event, dict) else None
    event_data = event.get("event_data") if isinstance(event, dict) else None
    video_id = event_data.get("video_id") if isinstance(event_data, dict) else None
    callback_id = (
        event_data.get("callback_id") if isinstance(event_data, dict) else None
    )
    if (
        event_type not in {"avatar_video.success", "avatar_video.fail"}
        or not isinstance(video_id, str)
        or not video_id
        or len(video_id) > 255
        or (
            callback_id is not None
            and (not isinstance(callback_id, str) or len(callback_id) > 36)
        )
    ):
        raise HTTPException(status_code=400, detail="Unsupported HeyGen video event")

    delivery = generation_service.record_webhook_delivery(
        db,
        event_type=event_type,
        provider_video_id=video_id,
        callback_id=callback_id,
    )
    background_tasks.add_task(
        generation_service.process_webhook_delivery,
        delivery.id,
    )
    return {"accepted": True}
