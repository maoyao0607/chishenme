import hmac
import logging
from email.parser import BytesParser
from email.policy import default
from secrets import token_bytes
from time import time
from typing import Annotated, Protocol
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from sqlalchemy import and_, or_, select

from .access import BusinessError, CurrentUser, Database, now, require_member
from .config import Settings
from .models import Dish, DishImage, DishVersion, Media, Member, Order, OrderImage

router = APIRouter(prefix="/api/v1/media")
MAX_IMAGE_BYTES = 5 * 1024 * 1024
logger = logging.getLogger(__name__)


class MediaStore(Protocol):
    def put(self, resource_id: UUID, content: bytes, content_type: str) -> None: ...
    def signed_url(self, resource_id: UUID, origin: str, ttl: int = 300) -> str: ...
    def delete(self, resource_id: UUID) -> None: ...


class LocalMediaStore:
    def __init__(self, settings: Settings):
        self.directory = settings.media_directory
        self.signing_key = token_bytes(32)

    def put(self, resource_id: UUID, content: bytes, content_type: str) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        (self.directory / resource_id.hex).write_bytes(content)

    def signature(self, resource_id: UUID, expires: int) -> str:
        return hmac.digest(self.signing_key, f"{resource_id}:{expires}".encode(), "sha256").hex()

    def signed_url(self, resource_id: UUID, origin: str, ttl: int = 300) -> str:
        expires = int(time()) + ttl
        return f"{origin}api/v1/media/{resource_id}/local?expires={expires}&signature={self.signature(resource_id, expires)}"

    def delete(self, resource_id: UUID) -> None:
        (self.directory / resource_id.hex).unlink(missing_ok=True)


class CosMediaStore:
    def __init__(self, settings: Settings):
        from qcloud_cos import CosConfig, CosS3Client

        self.bucket = settings.cos_bucket
        self.client = CosS3Client(CosConfig(
            Region=settings.cos_region, SecretId=settings.cos_secret_id.get_secret_value(),
            SecretKey=settings.cos_secret_key.get_secret_value(), Scheme="https",
        ))

    def put(self, resource_id: UUID, content: bytes, content_type: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=f"meal/{resource_id.hex}",
                               Body=content, ContentType=content_type)

    def signed_url(self, resource_id: UUID, origin: str, ttl: int = 300) -> str:
        return self.client.get_presigned_download_url(
            Bucket=self.bucket, Key=f"meal/{resource_id.hex}", Expired=ttl,
        )

    def delete(self, resource_id: UUID) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=f"meal/{resource_id.hex}")


def make_media_store(settings: Settings) -> MediaStore:
    if settings.app_env == "local":
        return LocalMediaStore(settings)
    return CosMediaStore(settings)


def image_type(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n") and data.endswith(b"IEND\xaeB`\x82"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"):
        return "image/jpeg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP" and int.from_bytes(data[4:8], "little") + 8 == len(data):
        return "image/webp"
    raise BusinessError(415, "INVALID_IMAGE", "图片须为 JPG、PNG 或 WebP")


async def read_upload(request: Request) -> bytes:
    content_type = request.headers.get("content-type", "application/octet-stream")
    multipart = content_type.lower().startswith("multipart/form-data;")
    limit = MAX_IMAGE_BYTES + (16 * 1024 if multipart else 0)
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > limit:
            raise BusinessError(413, "IMAGE_TOO_LARGE", "单张图片不得超过 5 MB")
        data.extend(chunk)
    if multipart:
        if not content_type.isascii() or "\r" in content_type or "\n" in content_type:
            raise BusinessError(400, "INVALID_UPLOAD", "图片上传格式无效")
        message = BytesParser(policy=default).parsebytes(
            f"Content-Type: {content_type}\r\n\r\n".encode() + data,
        )
        parts = list(message.iter_parts())
        if (message.defects or len(parts) != 1 or parts[0].is_multipart()
                or parts[0].get_param("name", header="content-disposition") != "file"):
            raise BusinessError(400, "INVALID_UPLOAD", "请选择一张图片")
        data = parts[0].get_payload(decode=True)
        if not isinstance(data, bytes):
            raise BusinessError(400, "INVALID_UPLOAD", "图片上传格式无效")
    if len(data) > MAX_IMAGE_BYTES:
        raise BusinessError(413, "IMAGE_TOO_LARGE", "单张图片不得超过 5 MB")
    return bytes(data)


@router.post("", status_code=201)
def upload(request: Request, db: Database, user_id: CurrentUser,
           data: Annotated[bytes, Depends(read_upload)]):
    content_type = image_type(data)
    member = require_member(db, user_id, lock=True)
    resource_id = uuid4()
    request.app.state.media.put(resource_id, data, content_type)
    db.add(Media(id=resource_id, family_id=member.family_id, uploader_id=member.id,
                 content_type=content_type, orphaned_at=now()))
    try:
        db.commit()
    except Exception:
        # Do not leave an unreferenced object behind when the row cannot be
        # written; otherwise it can never be found by the retention sweep.
        db.rollback()
        try:
            request.app.state.media.delete(resource_id)
        except Exception:
            logger.warning("Uploaded image cleanup failed id=%s", resource_id)
        raise
    return {"id": resource_id}


def dish_image_access(db: Database, member: Member, resource: Media) -> bool:
    if resource.uploader_id == member.id:
        return True
    allowed = select(DishImage.media_id).join(DishVersion).join(Dish).where(
        DishImage.media_id == resource.id, Dish.family_id == member.family_id,
        Dish.deleted_at.is_(None), or_(
            Dish.published_number == DishVersion.number,
            and_(Dish.author_id == member.user_id, Dish.latest_number == DishVersion.number),
        ),
    )
    if db.scalar(allowed.limit(1)):
        return True
    historical = select(OrderImage.media_id).join(Order).where(
        OrderImage.media_id == resource.id, Order.family_id == member.family_id,
        or_(Order.sender_id == member.id, Order.receiver_id == member.id),
    )
    return bool(db.scalar(historical.limit(1)))


@router.get("/{resource_id}")
def media_url(resource_id: UUID, request: Request, db: Database, user_id: CurrentUser):
    member = require_member(db, user_id)
    # Hold a shared lock on the member row until the URL is signed. leave()
    # updates this row, so it waits for us: a member can never be handed a new
    # family image URL after their departure has committed.
    locked = db.scalar(select(Member).where(Member.id == member.id).with_for_update(read=True))
    if locked is None or locked.left_at is not None:
        raise BusinessError(403, "FAMILY_REQUIRED", "请先加入家庭")
    resource = db.get(Media, resource_id)
    if (not resource or resource.family_id != member.family_id or resource.deleted_at is not None
            or not dish_image_access(db, member, resource)):
        raise BusinessError(404, "MEDIA_NOT_FOUND", "图片不可查看")
    url = request.app.state.media.signed_url(resource_id, str(request.base_url))
    db.commit()
    return {"url": url}


@router.get("/{resource_id}/local", include_in_schema=False)
def local_media(resource_id: UUID, expires: int, signature: str, request: Request, db: Database):
    store = request.app.state.media
    resource = db.get(Media, resource_id)
    if (not isinstance(store, LocalMediaStore) or expires < time() or not signature.isascii()
            or not hmac.compare_digest(signature, store.signature(resource_id, expires))
            or not resource or resource.deleted_at is not None):
        raise BusinessError(404, "MEDIA_NOT_FOUND", "图片不可查看")
    path = store.directory / resource_id.hex
    if not path.is_file():
        raise BusinessError(404, "MEDIA_NOT_FOUND", "图片不可查看")
    return FileResponse(path, media_type=resource.content_type,
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
