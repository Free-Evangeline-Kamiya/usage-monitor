import json
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def send_webhook(url, event, *, allow_local_http=False, timeout=10):
    target = urlsplit(url)
    local = target.hostname in {"localhost", "127.0.0.1", "::1"}
    if target.scheme != "https" and not (allow_local_http and local and target.scheme == "http"):
        raise ValueError("Webhook requires HTTPS")
    request = Request(url, data=json.dumps(event).encode(),
                      headers={"Content-Type": "application/json"}, method="POST")
    with build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
        return response.status
