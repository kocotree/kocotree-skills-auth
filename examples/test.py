import requests
from auth_client import AUTH_SERVICE_URL, _AUTH_PROXIES, with_auth, get_headers

@with_auth
def test_call():
    return requests.get(
        f"{AUTH_SERVICE_URL}/api/v1/auth/verify",
        headers=get_headers(), proxies=_AUTH_PROXIES, timeout=10,
    )

resp = test_call()
print(resp.json())
