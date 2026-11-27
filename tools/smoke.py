"""Read-only/denied-request HTTP security checks of a running local server."""

import argparse
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def check(base):
    paths = {
        "/": 200,
        "/auth": 200,
        "/auth.js": 200,
        "/style.css": 200,
        "/script.js": 200,
        "/api/status": 200,
        "/api/scholarships": 200,
        "/api/scholarships/facets": 200,
        "/api/catalogue/stats": 200,
        "/admin/review": 401,
        "/admin/review.js": 401,
        "/api/admin/scholarships": 401,
        "/api/admin/catalogue-audit": 401,
        "/api/auth/csrf": 200,
        "/api/auth/me": 200,
        "/api/dashboard": 401,
        "/api/profile": 401,
        "/api/saved": 401,
        "/api/applications": 401,
        "/api/model/metrics": 401,
    }
    results = {}
    for path, expected in paths.items():
        try:
            response = urlopen(base.rstrip("/") + path, timeout=15)
        except HTTPError as exc:
            response = exc
        with response:
            assert response.status == expected, (path, response.status)
            assert response.headers["X-Content-Type-Options"] == "nosniff"
            assert response.headers["X-Frame-Options"] == "DENY"
            if path.startswith("/api/"):
                payload = json.load(response)
                assert "no-store" in response.headers["Cache-Control"]
                if path == "/api/scholarships":
                    assert all(
                        item["record_status"] == "verified"
                        and item["source_type"] not in ("demo", "test", "fixture")
                        for item in payload["items"]
                    )
                if path == "/api/auth/me":
                    assert payload["authenticated"] is False
            results["GET " + path] = response.status
    # These requests are intentionally rejected before executing any operation.
    for path, expected in [
        ("/api/auth/login", 400),
        ("/api/auth/register", 400),
        ("/api/model/train", 401),
    ]:
        req = Request(
            base.rstrip("/") + path,
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            response = urlopen(req, timeout=15)
        except HTTPError as exc:
            response = exc
        with response:
            assert response.status == expected, (path, response.status)
            results["POST " + path] = response.status
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:5000")
    args = parser.parse_args()
    print(json.dumps(check(args.base), indent=2))
