"""认证客户端刷新流程测试。"""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


AUTH_CLIENT_PATH = (
    Path(__file__).resolve().parents[1] / "examples" / "auth_client.py"
)


def _load_auth_client():
    """加载示例认证客户端模块。"""
    spec = importlib.util.spec_from_file_location(
        "auth_client_under_test",
        AUTH_CLIENT_PATH,
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _response(data):
    """构造带 JSON 响应的请求模拟对象。"""
    response = Mock()
    response.json.return_value = data
    return response


class AuthEndpointTest(unittest.TestCase):
    def test_default_login_uses_platform_without_environment_proxy(self):
        with patch.dict("os.environ", {}, clear=True):
            client = _load_auth_client()
        origin = "https://kocotree-skills-auth.kktree.cn"
        response = _response({
            "code": 0, "data": {"authorize_url": "test-url", "state": "test-state"},
        })
        with patch.object(client.requests, "get", return_value=response) as get:
            self.assertEqual(client._get_auth_url(), ("test-url", "test-state"))
        get.assert_called_once_with(
            origin + "/api/v1/auth/login",
            proxies={"no_proxy": "kocotree-skills-auth.kktree.cn"},
            timeout=10,
        )

    def test_custom_endpoint_keeps_environment_proxy_settings(self):
        with patch.dict("os.environ", {"AUTH_SERVICE_URL": "http://localhost:5050/"}):
            client = _load_auth_client()
        self.assertEqual(client.AUTH_SERVICE_URL, "http://localhost:5050")
        self.assertIsNone(client._AUTH_PROXIES)


class RefreshTokenTest(unittest.TestCase):
    """验证 Token 刷新及用户信息同步行为。"""

    def setUp(self):
        """为每个用例准备独立的认证文件。"""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.auth_client = _load_auth_client()
        self.auth_client._token_path = str(
            Path(self.temp_dir.name) / "auth.json"
        )
        self.auth_client._token_cache = None

    def tearDown(self):
        """清理测试产生的临时文件。"""
        self.temp_dir.cleanup()

    def _save_existing_token(self):
        """保存包含用户信息的初始认证数据。"""
        self.auth_client._write_token({
            "access_token": "old-access-token",
            "refresh_token": "old-refresh-token",
            "expires_in": 7200,
            "refresh_token_expires_in": 604800,
            "access_token_expires_at": 100,
            "refresh_token_expires_at": 200,
            "name": "原姓名",
            "open_id": "original-open-id",
            "local_setting": "keep",
        })

    def _read_saved_token(self):
        """读取测试生成的认证文件。"""
        with open(
            self.auth_client._token_path,
            "r",
            encoding="utf-8",
        ) as file:
            return json.load(file)

    def test_refresh_updates_token_then_user_info(self):
        """刷新成功后应更新 Token 和最新用户信息。"""
        self._save_existing_token()
        refresh_response = _response({
            "code": 0,
            "data": {
                "access_token": "new-access-token",
                "refresh_token": "new-refresh-token",
                "expires_in": 3600,
                "refresh_token_expires_in": 604800,
                "token_type": "Bearer",
            },
        })
        verify_response = _response({
            "code": 0,
            "data": {
                "name": "新姓名",
                "open_id": "original-open-id",
            },
            "msg": "ok",
        })

        with (
            patch.object(
                self.auth_client.requests,
                "post",
                return_value=refresh_response,
            ),
            patch.object(
                self.auth_client.requests,
                "get",
                return_value=verify_response,
            ) as get_mock,
            patch.object(self.auth_client.time, "time", return_value=1000),
        ):
            refreshed = self.auth_client._refresh()

        saved_data = self._read_saved_token()
        self.assertTrue(refreshed)
        self.assertEqual(saved_data["access_token"], "new-access-token")
        self.assertEqual(saved_data["refresh_token"], "new-refresh-token")
        self.assertEqual(saved_data["access_token_expires_at"], 4600)
        self.assertEqual(saved_data["refresh_token_expires_at"], 605800)
        self.assertEqual(saved_data["name"], "新姓名")
        self.assertEqual(saved_data["open_id"], "original-open-id")
        self.assertEqual(saved_data["local_setting"], "keep")
        get_mock.assert_called_once_with(
            f"{self.auth_client.AUTH_SERVICE_URL}/api/v1/auth/verify",
            proxies=self.auth_client._AUTH_PROXIES,
            headers={"Authorization": "Bearer new-access-token"},
            timeout=10,
        )

    def test_refresh_preserves_user_info_when_query_fails(self):
        """用户信息查询失败时应保留已有姓名和用户标识。"""
        self._save_existing_token()
        refresh_response = _response({
            "code": 0,
            "data": {
                "access_token": "new-access-token",
                "refresh_token": "new-refresh-token",
                "expires_in": 3600,
                "refresh_token_expires_in": 604800,
            },
        })
        verify_response = _response({
            "code": 401,
            "data": None,
            "msg": "Invalid or expired token.",
        })

        with (
            patch.object(
                self.auth_client.requests,
                "post",
                return_value=refresh_response,
            ),
            patch.object(
                self.auth_client.requests,
                "get",
                return_value=verify_response,
            ),
        ):
            refreshed = self.auth_client._refresh()

        saved_data = self._read_saved_token()
        self.assertTrue(refreshed)
        self.assertEqual(saved_data["access_token"], "new-access-token")
        self.assertEqual(saved_data["name"], "原姓名")
        self.assertEqual(saved_data["open_id"], "original-open-id")

    def test_refresh_response_only_updates_allowed_token_fields(self):
        """刷新响应中的非 Token 字段不应覆盖本地数据。"""
        self._save_existing_token()
        refresh_response = _response({
            "code": 0,
            "data": {
                "access_token": "new-access-token",
                "refresh_token": "new-refresh-token",
                "expires_in": 3600,
                "refresh_token_expires_in": 604800,
                "name": "响应中的姓名",
                "open_id": "response-open-id",
                "local_setting": "replace",
                "unexpected_field": "ignore",
            },
        })
        verify_response = _response({
            "code": 500,
            "data": None,
            "msg": "Temporary error.",
        })

        with (
            patch.object(
                self.auth_client.requests,
                "post",
                return_value=refresh_response,
            ),
            patch.object(
                self.auth_client.requests,
                "get",
                return_value=verify_response,
            ),
        ):
            refreshed = self.auth_client._refresh()

        saved_data = self._read_saved_token()
        self.assertTrue(refreshed)
        self.assertEqual(saved_data["name"], "原姓名")
        self.assertEqual(saved_data["open_id"], "original-open-id")
        self.assertEqual(saved_data["local_setting"], "keep")
        self.assertNotIn("unexpected_field", saved_data)


if __name__ == "__main__":
    unittest.main()
