"""Explicit maintainer/CI acquisition trial; never store or publish table bytes."""
import json
from pathlib import Path
import sys
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc.contracts import require
from asc.reference_artifacts import MAX_ARTIFACT_BYTES, SOURCES, inspect_artifact, read_observed_pins

class NoRedirect(HTTPRedirectHandler):
    """Reject any redirect away from the fixed reviewed URL."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def fetch_fixed(source_id):
    """Read a bounded text/plain body over standard certificate-verified HTTPS."""
    url = SOURCES[source_id]
    opener = build_opener(ProxyHandler({}), NoRedirect())
    request = Request(url, headers={"User-Agent": "ASC-reference-review/0.1",
                                    "Accept": "text/plain", "Accept-Encoding": "identity"})
    with opener.open(request, timeout=15) as response:
        require(response.status == 200 and response.geturl() == url, "Unexpected response identity")
        require(response.headers.get_content_type() == "text/plain", "Unexpected content type")
        require(response.headers.get("Content-Encoding", "identity").lower() == "identity",
                "Unexpected content encoding")
        length = response.headers.get("Content-Length")
        if length is not None:
            require(length.isascii() and length.isdecimal() and len(length) <= 9
                    and 0 < int(length) <= MAX_ARTIFACT_BYTES, "Invalid response length")
        raw = response.read(MAX_ARTIFACT_BYTES + 1)
        require(0 < len(raw) <= MAX_ARTIFACT_BYTES, "Invalid artifact byte count")
        if length is not None:
            require(len(raw) == int(length), "Incomplete response body")
        return raw

def main():
    """Print only sanitized receipt metadata; preserve failure without payload."""
    pins = read_observed_pins()
    failed = False
    for source_id in SOURCES:
        try:
            raw = fetch_fixed(source_id)
            result = inspect_artifact(source_id, raw, expected_sha256=pins[source_id])
            result.update(retrieval_status="HTTPS_FIXED_URL_OBSERVED", trial_status="PASS")
        except Exception as exc:
            # Never include a raw response, exception body or upstream text in logs.
            result = {"source_id": source_id, "trial_status": "HOLD",
                      "error_type": type(exc).__name__, "production_approved": False}
            failed = True
        print("ASC_ARTIFACT_RECEIPT " + json.dumps(result, sort_keys=True), flush=True)
    return 1 if failed else 0

if __name__ == "__main__":
    raise SystemExit(main())
