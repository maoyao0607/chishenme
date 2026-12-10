from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from .contracts import Page, PageQuery
from .wechat import MOCK_ACCOUNTS, WeChat

router = APIRouter(prefix="/api/v1/dev/wechat", tags=["local mock"])


def get_wechat(request: Request) -> WeChat:
    return request.app.state.wechat


WeChatAdapter = Annotated[WeChat, Depends(get_wechat)]


class Account(BaseModel):
    code: str
    openid: str


class LoginRequest(BaseModel):
    code: str = Field(min_length=1, max_length=256)


class TextRequest(BaseModel):
    content: str = Field(min_length=1, max_length=2500)


class ImageRequest(BaseModel):
    media_url: str = Field(min_length=1, max_length=2048)


class SubscriptionRequest(BaseModel):
    outcome: Literal["success", "unsubscribed", "timeout"]


class CodeRequest(BaseModel):
    scene: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")


@router.get("/accounts")
def accounts(pagination: PageQuery) -> Page[Account]:
    items = [Account(code=code, openid=openid) for code, openid in MOCK_ACCOUNTS.items()]
    start = pagination.offset
    return Page[Account](items=items[start:start + pagination.page_size],
                         page=pagination.page, page_size=pagination.page_size,
                         total=len(items))


@router.post("/login")
def login(body: LoginRequest, wechat: WeChatAdapter) -> dict[str, str]:
    identity = wechat.exchange_code(body.code)
    return {"openid": identity.openid}


@router.post("/text")
def check_text(body: TextRequest, wechat: WeChatAdapter) -> dict[str, str]:
    return {"suggestion": wechat.check_text(MOCK_ACCOUNTS["mock-alice"], body.content)}


@router.post("/image")
def submit_image(body: ImageRequest, wechat: WeChatAdapter) -> dict[str, str]:
    return {"trace_id": wechat.submit_image(MOCK_ACCOUNTS["mock-alice"], body.media_url)}


@router.post("/subscription")
def send_subscription(body: SubscriptionRequest, wechat: WeChatAdapter) -> dict[str, str]:
    wechat.send_subscription(MOCK_ACCOUNTS["mock-bob"], f"mock:{body.outcome}",
                             {}, page="pages/index/index")
    return {"status": "accepted"}


@router.post("/code")
def get_code(body: CodeRequest, wechat: WeChatAdapter) -> Response:
    code = wechat.get_unlimited_code(body.scene, page="pages/index/index")
    return Response(code.content, media_type=code.media_type)
