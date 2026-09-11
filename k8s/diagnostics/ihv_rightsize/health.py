import urllib.request

for url in [
    "http://qdrant.ihv-cenic.svc.cluster.local:6333/readyz",
    "http://map-sensor-ingestion.ihv-cenic.svc.cluster.local:8080/readyz",
    "http://influxdb-standby.nrp-thingsboard.svc.cluster.local:80/health",
]:
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            print(url, r.status, r.read(400).decode(), flush=True)
    except Exception as e:
        print(url, type(e).__name__, str(e), flush=True)
