from dataclasses import dataclass
from threading import Lock
from time import monotonic
from typing import Literal, Protocol
from uuid import uuid4
from xml.sax.saxutils import escape

import httpx

from .config import Settings

Environment = Literal["developer", "trial", "formal"]
MessageFields = dict[str, dict[str, str]]
MOCK_ACCOUNTS = {"mock-alice": "mock_openid_alice", "mock-bob": "mock_openid_bob"}


@dataclass(frozen=True)
class WeChatIdentity:
    openid: str
    unionid: str | None = None


@dataclass(frozen=True)
class WeChatCode:
    content: bytes
    media_type: str


class WeChatError(Exception):
    def __init__(self, operation: str, upstream_code: int | None = None):
        super().__init__(f"WeChat operation failed: {operation}")
        self.upstream_code = upstream_code


class WeChat(Protocol):
    def exchange_code(self, code: str) -> WeChatIdentity: ...
    def check_text(self, openid: str, content: str, *, scene: int = 3) -> str: ...
    def submit_image(self, openid: str, media_url: str, *, scene: int = 3) -> str: ...
    def send_subscription(
        self, openid: str, template_id: str, data: MessageFields, *, page: str
    ) -> None: ...
    def get_unlimited_code(self, scene: str, *, page: str) -> WeChatCode: ...


class MockWeChat:
    def exchange_code(self, code: str) -> WeChatIdentity:
        if code not in MOCK_ACCOUNTS:
            raise WeChatError("login", 40029)
        return WeChatIdentity(MOCK_ACCOUNTS[code])

    def check_text(self, openid: str, content: str, *, scene: int = 3) -> str:
        return {"mock:reject": "risky", "mock:review": "review"}.get(content, "pass")

    def submit_image(self, openid: str, media_url: str, *, scene: int = 3) -> str:
        if media_url == "https://example.test/reject.jpg":
            raise WeChatError("image", 40001)
        return f"mock-image-{uuid4().hex}"

    def send_subscription(
        self, openid: str, template_id: str, data: MessageFields, *, page: str
    ) -> None:
        if template_id == "mock:timeout":
            raise WeChatError("subscribe")
        if template_id == "mock:unsubscribed":
            raise WeChatError("subscribe", 43101)

    def get_unlimited_code(self, scene: str, *, page: str) -> WeChatCode:
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="80">'
            '<rect width="300" height="80" fill="#f1f5f9"/>'
            '<text x="12" y="32">MOCK</text>'
            f'<text x="12" y="62">{escape(scene)}</text></svg>'
        )
        return WeChatCode(svg.encode(), "image/svg+xml")


class RealWeChat:
    def __init__(self, settings: Settings, client: httpx.Client):
        self.client = client
        self.app_id = settings.wechat_app_id
        self.app_secret = settings.wechat_app_secret
        self.environment: Environment = (
            "trial" if settings.app_env == "trial" else "formal"
        )
        self._token_lock = Lock()
        self._token = ""
        self._expires_at = 0.0

    def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            response = self.client.request(method, path, **kwargs)
            response.raise_for_status()
        except httpx.HTTPError:
            # Request URLs can contain credentials. Keep the upstream exception private.
            raise WeChatError(path) from None
        return response

    @staticmethod
    def _json(response: httpx.Response, operation: str) -> dict:
        try:
            data = response.json()
        except ValueError:
            raise WeChatError(operation) from None
        if not isinstance(data, dict):
            raise WeChatError(operation)
        code = data.get("errcode", 0)
        if code != 0:
            raise WeChatError(operation, code if type(code) is int else None)
        return data

    def _access_token(self) -> str:
        with self._token_lock:
            if monotonic() < self._expires_at:
                return self._token
            path = "/cgi-bin/stable_token"
            response = self._request("POST", path, json={
                "grant_type": "client_credential",
                "appid": self.app_id,
                "secret": self.app_secret.get_secret_value(),
            })
            data = self._json(response, path)
            token, expires_in = data.get("access_token"), data.get("expires_in")
            if not isinstance(token, str) or type(expires_in) is not int:
                raise WeChatError(path)
            self._token = token
            self._expires_at = monotonic() + max(0, expires_in - 60)
            return token

    def _post(self, path: str, payload: dict) -> httpx.Response:
        token = self._access_token()
        return self._request("POST", path, params={"access_token": token}, json=payload)

    def exchange_code(self, code: str) -> WeChatIdentity:
        path = "/sns/jscode2session"
        response = self._request("GET", path, params={
            "appid": self.app_id,
            "secret": self.app_secret.get_secret_value(),
            "js_code": code,
            "grant_type": "authorization_code",
        })
        data = self._json(response, path)
        openid, unionid = data.get("openid"), data.get("unionid")
        if not isinstance(openid, str) or not openid:
            raise WeChatError(path)
        return WeChatIdentity(openid, unionid if isinstance(unionid, str) else None)

    def check_text(self, openid: str, content: str, *, scene: int = 3) -> str:
        path = "/wxa/msg_sec_check"
        response = self._post(path, {
            "openid": openid, "content": content, "version": 2, "scene": scene,
        })
        result = self._json(response, path).get("result")
        suggestion = result.get("suggest") if isinstance(result, dict) else None
        if suggestion not in ("pass", "review", "risky"):
            raise WeChatError(path)
        return suggestion

    def submit_image(self, openid: str, media_url: str, *, scene: int = 3) -> str:
        path = "/wxa/media_check_async"
        response = self._post(path, {
            "openid": openid, "media_url": media_url, "media_type": 2,
            "version": 2, "scene": scene,
        })
        trace_id = self._json(response, path).get("trace_id")
        if not isinstance(trace_id, str) or not trace_id:
            raise WeChatError(path)
        return trace_id

    def send_subscription(
        self, openid: str, template_id: str, data: MessageFields, *, page: str
    ) -> None:
        path = "/cgi-bin/message/subscribe/send"
        response = self._post(path, {
            "touser": openid, "template_id": template_id, "data": data,
            "page": page, "miniprogram_state": self.environment,
        })
        if self._json(response, path).get("errcode") != 0:
            raise WeChatError(path)

    def get_unlimited_code(self, scene: str, *, page: str) -> WeChatCode:
        path = "/wxa/getwxacodeunlimit"
        response = self._post(path, {"scene": scene, "page": page,
                                    "env_version": self.environment})
        if response.content.startswith(b"\x89PNG\r\n\x1a\n"):
            return WeChatCode(response.content, "image/png")
        if response.content.startswith(b"\xff\xd8\xff"):
            return WeChatCode(response.content, "image/jpeg")
        self._json(response, path)
        raise WeChatError(path)
