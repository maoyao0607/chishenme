import argparse
import base64
import json
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import ValidationError

from .config import ROOT, Settings


def read_public_config(path: Path) -> dict | None:
    """读取构建产物 config.js（module.exports = {...}）中的公开配置。"""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return None
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def origin_of(value: str) -> tuple[str, str, int | None] | None:
    try:
        parts = urlsplit(value)
        return (parts.scheme, parts.hostname or "", parts.port)
    except ValueError:
        return None


def check_release_config(
    settings: Settings, api_base: str, project_config: Path, artifact_config: Path
) -> list[str]:
    issues = []
    if settings.app_env not in ("trial", "production"):
        issues.append("APP_ENV 须为 trial 或 production")

    required = {
        "WECHAT_APP_ID": settings.wechat_app_id,
        "WECHAT_APP_SECRET": settings.wechat_app_secret.get_secret_value(),
        "WECHAT_CALLBACK_TOKEN": settings.wechat_callback_token.get_secret_value(),
        "WECHAT_CALLBACK_AES_KEY": settings.wechat_callback_aes_key.get_secret_value(),
        "WECHAT_SUBSCRIPTION_TEMPLATE_ID": settings.wechat_subscription_template_id,
        "WECHAT_SUBSCRIPTION_DISHES_FIELD": settings.wechat_subscription_dishes_field,
        "WECHAT_SUBSCRIPTION_SENDER_FIELD": settings.wechat_subscription_sender_field,
        "COS_BUCKET": settings.cos_bucket,
        "COS_REGION": settings.cos_region,
        "COS_SECRET_ID": settings.cos_secret_id.get_secret_value(),
        "COS_SECRET_KEY": settings.cos_secret_key.get_secret_value(),
    }
    issues.extend(f"缺少 {name}" for name, value in required.items() if not value.strip())
    if settings.wechat_app_id == "touristappid":
        issues.append("WECHAT_APP_ID 需要正式 AppID")
    aes_key = required["WECHAT_CALLBACK_AES_KEY"]
    if aes_key:
        try:
            valid_aes_key = len(base64.b64decode(aes_key + "=", validate=True)) == 32
        except ValueError:
            valid_aes_key = False
        if not valid_aes_key:
            issues.append("WECHAT_CALLBACK_AES_KEY 格式无效")
    if (settings.wechat_subscription_dishes_field
            and settings.wechat_subscription_dishes_field == settings.wechat_subscription_sender_field):
        issues.append("两个订阅模板字段键需要分别配置")

    try:
        url = urlsplit(api_base)
        port = url.port
        valid_origin = (
            url.scheme == "https" and bool(url.hostname) and (port is None or port > 0)
            and url.username is None and url.password is None and url.path in ("", "/")
            and not url.query and not url.fragment
            and not any(ch.isspace() or ord(ch) < 32 for ch in api_base)
        )
    except ValueError:
        valid_origin = False
    if not valid_origin:
        issues.append("小程序 API 地址应为 HTTPS 源地址")

    try:
        project = json.loads(project_config.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        project = None
    if not isinstance(project, dict):
        issues.append("无法读取小程序 AppID 配置")
    elif not project.get("appid") or project["appid"] == "touristappid":
        issues.append("微信开发者工具项目尚未配置正式 AppID")
    elif project["appid"] != settings.wechat_app_id:
        issues.append("微信开发者工具项目 AppID 与服务端 WECHAT_APP_ID 不一致")

    artifact = read_public_config(artifact_config)
    if artifact is None:
        issues.append("无法读取小程序构建产物配置，请先执行 npm --prefix miniprogram run build")
    else:
        artifact_env = artifact.get("environment")
        if artifact_env != settings.app_env:
            issues.append(
                f"构建产物环境 {artifact_env or '缺失'} 与服务端 APP_ENV {settings.app_env} 不一致")
        artifact_base = artifact.get("apiBaseUrl")
        if not isinstance(artifact_base, str) or not artifact_base.strip():
            issues.append("构建产物缺少 API 地址")
        elif valid_origin and origin_of(artifact_base) != origin_of(api_base):
            issues.append("构建产物 API 地址与 --api-base 不一致")
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="检查微信体验或生产配置，仅读取本地配置与构建产物")
    parser.add_argument("--api-base", required=True, help="小程序构建使用的 HTTPS API 源地址")
    parser.add_argument("--project-config", type=Path, default=ROOT / "miniprogram/project.config.json")
    parser.add_argument(
        "--artifact-config", type=Path, default=ROOT / "miniprogram/dist/config.js",
        help="待上传的小程序构建产物配置，用于交叉校验环境与 API 地址")
    args = parser.parse_args()
    try:
        settings = Settings()
    except ValidationError as error:
        for entry in error.errors(include_input=False, include_context=False, include_url=False):
            field = ".".join(map(str, entry["loc"])).upper() or "APP_ENV、DATABASE_URL 或微信登录配置"
            print(f"配置缺失或格式无效：{field}")
        return 1
    issues = check_release_config(settings, args.api_base, args.project_config, args.artifact_config)
    for issue in issues:
        print(issue)
    if not issues:
        print("本地配置检查通过。账号权限、域名可达性和真机结果以实际联调为准。")
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
