"""Apifox 鉴权命令行入口。"""

import json
import logging
import sys
from contextlib import redirect_stdout

from auth_client import get_headers


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)


def main() -> int:
    """为 Apifox 获取访问令牌。

    功能说明：
        调用现有鉴权客户端，完成本地 Token 加载、刷新或用户授权，
        并将 access_token 以 JSON 格式输出到标准输出。

    参数：
        无。

    返回值：
        int：成功返回 0；需要用户完成授权返回 2；其他错误返回 1。
    """
    logger.info("开始获取 Apifox 鉴权令牌")

    try:
        # 将现有客户端的授权提示转发到 stderr，保证 stdout 只有 JSON
        with redirect_stdout(sys.stderr):
            headers = get_headers()

        authorization = headers.get("Authorization", "")
        scheme, separator, token = authorization.partition(" ")

        if separator != " " or scheme.lower() != "bearer" or not token.strip():
            raise RuntimeError("鉴权客户端没有返回有效的 Bearer Token")

        print(
            json.dumps(
                {"access_token": token.strip()},
                ensure_ascii=False,
            ),
            flush=True,
        )
        logger.info("鉴权令牌获取成功")
        return 0

    except SystemExit:
        # 首次运行时 auth_client 会输出授权链接并退出
        logger.warning("请完成飞书授权，然后重新发送 Apifox 请求")
        return 2
    except Exception:
        logger.exception("获取鉴权令牌失败")
        return 1


if __name__ == "__main__":
    sys.exit(main())