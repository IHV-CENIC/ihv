import json
import urllib.request
import urllib.error

url = "https://tb.nrp-nautilus.io"
for path in [
    "/gateway-health",
    "/api/v1/ihv-security-probe-not-a-token/attributes?probe=ihv-sensitive-query",
]:
    try:
        r = urllib.request.urlopen(url + path, timeout=12)
    except urllib.error.HTTPError as e:
        r = e
    print(
        json.dumps(
            {
                "probe": "health" if path == "/gateway-health" else "invalid-device",
                "status": r.code,
                "log_policy": r.headers.get("X-IHV-Log-Policy"),
                "final_scheme": r.url.split(":", 1)[0],
            }
        )
    )
    r.close()
