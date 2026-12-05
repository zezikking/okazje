import json, os, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scanner"))
SAMPLE = (Path(__file__).parent / "sample_feed.xml").read_bytes()
received = []


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/rss":
            self.send_response(200); self.send_header("Content-Type", "application/rss+xml"); self.end_headers()
            self.wfile.write(SAMPLE)
        else:
            self.send_response(404); self.end_headers()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        received.append((self.path, dict(self.headers), body))
        self.send_response(201); self.end_headers()


def test_scan_end_to_end(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), H)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    src = ROOT / "tests" / "_sources.json"
    src.write_text(json.dumps([{"name": "Test", "url": f"http://127.0.0.1:{port}/rss"}]))
    monkeypatch.setenv("SOURCES_FILE", str(src))
    monkeypatch.setenv("SUPABASE_URL", f"http://127.0.0.1:{port}")
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "tajny-klucz")
    monkeypatch.setenv("USER_AGENT", "")
    import importlib, scan
    importlib.reload(scan)
    try:
        assert scan.main() == 0
    finally:
        srv.shutdown(); src.unlink()
    deals = [r for r in received if r[0].startswith("/rest/v1/deals")]
    assert deals and "on_conflict=source,ext_id" in deals[0][0]
    assert deals[0][1]["Authorization"] == "Bearer tajny-klucz"
    assert "merge-duplicates" in deals[0][1]["Prefer"]
    rows = deals[0][2]
    assert {r["ext_id"] for r in rows} == {"test-1", "test-2", "test-3", "test-4"}
    assert next(r for r in rows if r["ext_id"] == "test-1")["discount"] == 28
    assert all("last_seen" in r for r in rows)
    assert any(r[0] == "/rest/v1/scans" and r[2]["ok"] for r in received)
