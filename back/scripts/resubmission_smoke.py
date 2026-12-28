"""Check the public preflight and TourAPI endpoints. No analysis or writes."""
import argparse
import sys
from urllib.parse import urlsplit

import requests


ORIGIN = "https://route-check-dramz.vercel.app"
CLOUD_RUN = "https://route-check-backend-410288244869.asia-northeast3.run.app"


def check(api, origin):
    checks = [
        ("OPTIONS", "/api/simulation/analyze", None),
        ("GET", "/api/search", {"keyword": "경복궁", "numOfRows": 5}),
        ("GET", "/api/recommendations", {"numOfRows": 4}),
    ]
    ok = True
    for method, path, params in checks:
        headers = {"Origin": origin}
        if method == "OPTIONS":
            headers.update({"Access-Control-Request-Method": "POST",
                            "Access-Control-Request-Headers": "content-type"})
        try:
            response = requests.request(method, api + path, headers=headers,
                                        params=params, timeout=(5, 25), allow_redirects=False)
            passed = response.status_code in (200, 204) and (
                response.headers.get("Access-Control-Allow-Origin") == origin)
            if passed and method == "OPTIONS":
                passed = ("POST" in response.headers.get("Access-Control-Allow-Methods", "")
                          and "content-type" in response.headers.get("Access-Control-Allow-Headers", "").lower())
            elif passed:
                data = response.json()
                places = data["results"]
                passed = data["total_count"] > 0 and bool(places) and all(
                    p["contentid"] and p["title"] and p["contenttypeid"]
                    and -180 <= float(p["mapx"]) <= 180 and -90 <= float(p["mapy"]) <= 90
                    for p in places)
                if path == "/api/search":
                    passed = passed and any("경복궁" in p["title"] for p in places)
            print(method, path, response.status_code, "OK" if passed else "FAIL")
            ok &= passed
        except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
            print(method, path, "FAIL", type(exc).__name__)
            ok = False
    return ok


def candidate_url(value):
    url = urlsplit(value)
    if (url.scheme != "https" or not url.hostname or url.netloc != url.hostname
            or not url.hostname.endswith(".run.app") or "---route-check-backend-" not in url.hostname
            or url.query or url.fragment or url.path not in ("", "/")):
        raise argparse.ArgumentTypeError("Use the HTTPS tag URL of route-check-backend.")
    return value.rstrip("/")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--production", action="store_true", help="Call the deployed Cloud Run service")
    target.add_argument("--candidate", type=candidate_url, help="Check a tagged Cloud Run revision")
    args = parser.parse_args()
    if args.production or args.candidate:
        sys.exit(0 if check(args.candidate or CLOUD_RUN, ORIGIN) else 1)
    sys.exit(0 if check("http://127.0.0.1:18000", "http://localhost:3000") else 1)
