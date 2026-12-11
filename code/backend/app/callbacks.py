import base64
import hmac
import json
from hashlib import sha1

from fastapi import APIRouter, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy.dialects.mysql import insert

from .access import BusinessError, Database
from .config import Settings
from .models import ReviewReceipt

router = APIRouter(prefix="/api/v1/wechat", include_in_schema=False)


def check_signature(settings: Settings, signature: str, timestamp: str, nonce: str,
                    encrypted: str | None = None) -> None:
    token = settings.wechat_callback_token.get_secret_value()
    if not token or settings.app_env == "local" or not signature.isascii():
        raise BusinessError(403, "CALLBACK_FORBIDDEN", "回调验证失败")
    parts = [token, timestamp, nonce]
    if encrypted is not None:
        parts.append(encrypted)
    expected = sha1("".join(sorted(parts)).encode()).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise BusinessError(403, "CALLBACK_FORBIDDEN", "回调验证失败")


def decrypt_message(settings: Settings, encrypted: str) -> bytes:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    try:
        key = base64.b64decode(settings.wechat_callback_aes_key.get_secret_value() + "=", validate=True)
        if len(key) != 32:
            raise ValueError
        decryptor = Cipher(algorithms.AES(key), modes.CBC(key[:16])).decryptor()
        plaintext = decryptor.update(base64.b64decode(encrypted, validate=True)) + decryptor.finalize()
        padding = plaintext[-1]
        if not 1 <= padding <= 32 or plaintext[-padding:] != bytes([padding]) * padding:
            raise ValueError
        body = plaintext[:-padding]
        length = int.from_bytes(body[16:20], "big")
        end = 20 + length
        if end > len(body) or body[end:] != settings.wechat_app_id.encode():
            raise ValueError
        return body[20:end]
    except (ValueError, IndexError):
        raise BusinessError(403, "CALLBACK_FORBIDDEN", "回调验证失败") from None


@router.get("/callback", response_class=PlainTextResponse)
def verify_callback(request: Request, signature: str, timestamp: str, nonce: str, echostr: str):
    check_signature(request.app.state.settings, signature, timestamp, nonce)
    return echostr


@router.post("/callback", response_class=PlainTextResponse)
def accept_callback(request: Request, msg_signature: str, timestamp: str, nonce: str,
                    body: dict, db: Database):
    settings = request.app.state.settings
    encrypted = body.get("Encrypt")
    if not isinstance(encrypted, str) or len(encrypted) > 65536:
        raise BusinessError(400, "INVALID_CALLBACK", "无效回调")
    check_signature(settings, msg_signature, timestamp, nonce, encrypted)
    try:
        event = json.loads(decrypt_message(settings, encrypted))
    except ValueError:
        raise BusinessError(400, "INVALID_CALLBACK", "无效回调") from None
    if not isinstance(event, dict):
        raise BusinessError(400, "INVALID_CALLBACK", "无效回调")
    if str(event.get("Event", "")).lower() == "wxa_media_check":
        trace_id = event.get("trace_id")
        if not isinstance(trace_id, str) or not 1 <= len(trace_id) <= 128:
            raise BusinessError(400, "INVALID_CALLBACK", "无效审核记录")
        result = event.get("result")
        suggest = result.get("suggest") if isinstance(result, dict) else None
        passed = event.get("errcode", 0) == 0 and suggest == "pass"
        db.execute(insert(ReviewReceipt).values(trace_id=trace_id, passed=passed)
                   .on_duplicate_key_update(trace_id=ReviewReceipt.trace_id))
        db.commit()
    return "success"
