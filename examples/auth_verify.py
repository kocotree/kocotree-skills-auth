"""后端 Flask 装饰器：调 auth 服务验证飞书 token。

使用方式：
    from auth_verify import require_auth

    @app.route("/my-api")
    @require_auth
    def my_api():
        return jsonify({"code": 0, "data": "hello", "msg": "ok"})

环境变量：
    AUTH_SERVICE_URL  auth 服务地址，默认 https://kocotree-skills-auth.kktree.cn
"""

import os
from functools import wraps

import requests
from flask import jsonify, request

_AUTH_ORIGIN = "https://kocotree-skills-auth.kktree.cn"
AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", _AUTH_ORIGIN).rstrip("/")
# Bypass environment proxies only for the production authentication endpoint.
_AUTH_PROXIES = (
    {"no_proxy": "kocotree-skills-auth.kktree.cn"}
    if AUTH_SERVICE_URL == _AUTH_ORIGIN else None
)
VERIFY_URL = f"{AUTH_SERVICE_URL}/api/v1/auth/verify"


def _verify_token(auth_header):
    """调 auth 服务校验 token，透传 Authorization header。"""
    try:
        resp = requests.get(VERIFY_URL, proxies=_AUTH_PROXIES, headers={"Authorization": auth_header}, timeout=5)
        return resp.json()
    except (requests.RequestException, ValueError):
        return None


def require_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")

        if not auth_header:
            return jsonify({"code": 401, "data": None, "msg": "Missing access token."}), 401

        result = _verify_token(auth_header)
        if not result or result.get("code") != 0:
            msg = result.get("msg", "Invalid or expired token.") if result else "Auth service unavailable."
            return jsonify({"code": 401, "data": None, "msg": msg}), 401

        return f(*args, **kwargs)

    return decorated
