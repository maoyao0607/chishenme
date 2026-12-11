import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from .access import BusinessError
from .callbacks import router as callbacks_router
from .config import Settings
from .contracts import error_response
from .db import DatabaseNotReady, check_database, make_engine
from .families import router as families_router
from .media import make_media_store, router as media_router
from .orders import router as orders_router
from .recipes import router as recipes_router
from .wechat import MockWeChat, RealWeChat, WeChatError

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    settings = Settings()
    engine = make_engine(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            if settings.app_env == "local":
                app.state.wechat = MockWeChat()
                yield
            else:
                # HTTPX info logs include query strings with access tokens.
                logging.getLogger("httpx").setLevel(logging.WARNING)
                with httpx.Client(base_url="https://api.weixin.qq.com", timeout=8) as client:
                    app.state.wechat = RealWeChat(settings, client)
                    yield
        finally:
            engine.dispose()

    app = FastAPI(title="家庭点菜 API", lifespan=lifespan)
    app.state.engine = engine
    app.state.settings = settings
    app.state.media = make_media_store(settings)
    app.include_router(families_router)
    app.include_router(recipes_router)
    app.include_router(media_router)
    app.include_router(orders_router)
    app.include_router(callbacks_router)

    @app.exception_handler(BusinessError)
    async def business_error(request: Request, exc: BusinessError):
        return error_response(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        return error_response(422, "INVALID_REQUEST", "请求参数不符合接口约定")

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        codes = {404: ("NOT_FOUND", "接口或资源不存在"),
                 405: ("METHOD_NOT_ALLOWED", "接口不支持此请求方法")}
        code, message = codes.get(exc.status_code, ("HTTP_ERROR", "请求失败"))
        response = error_response(exc.status_code, code, message)
        if exc.headers:
            response.headers.update(exc.headers)
        return response

    @app.exception_handler(WeChatError)
    async def wechat_error(request: Request, exc: WeChatError):
        if exc.upstream_code == 40029:
            return error_response(401, "WECHAT_INVALID_CODE", "微信登录凭证无效")
        if exc.upstream_code == 43101:
            return error_response(409, "WECHAT_NOT_SUBSCRIBED", "接收人未订阅")
        if exc.upstream_code is None:
            return error_response(502, "WECHAT_RESULT_UNKNOWN", "微信调用结果未知")
        return error_response(502, "WECHAT_REJECTED", "微信接口拒绝请求")

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        route = request.scope.get("route")
        logger.error("API failure method=%s route=%s type=%s",
                     request.method, getattr(route, "path", "unmatched"), type(exc).__name__)
        return error_response(500, "INTERNAL_ERROR", "服务暂时无法处理请求")

    @app.get("/api/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "environment": settings.app_env}

    @app.get("/api/v1/ready")
    def ready():
        try:
            check_database(engine)
        except (SQLAlchemyError, DatabaseNotReady):
            return error_response(503, "DATABASE_UNAVAILABLE", "数据库或初始迁移尚未就绪")
        return {"status": "ready"}

    @app.get("/api/v1/subscription-template")
    def subscription_template():
        return {"template_id": settings.wechat_subscription_template_id
                if settings.app_env != "local" else ""}

    if settings.app_env == "local":
        from .dev import router

        app.include_router(router)

    return app
