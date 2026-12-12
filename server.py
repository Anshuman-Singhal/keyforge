"""Web UI server, standard library only.

    python3 server.py            # http://127.0.0.1:8765
    PORT=9000 python3 server.py

Endpoints:
    GET  /                  the single-page UI
    GET  /api/corpora       bundled sample corpora (prose, code)
    POST /api/analyze       {corpus, layout?} -> every named layout scored
    POST /api/optimize      {corpus, seed, iterations, pin, start}
"""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from keyforge.corpus import CorpusStats
from keyforge.effort import breakdown
from keyforge.layouts import NAMED_LAYOUTS, Layout
from keyforge.optimize import optimize

ROOT = os.path.dirname(os.path.abspath(__file__))
MAX_ITERATIONS = 200000
MAX_CORPUS_CHARS = 200000


def _read(relpath):
    with open(os.path.join(ROOT, relpath), encoding="utf-8") as handle:
        return handle.read()


def _layout_payload(layout, stats):
    result = breakdown(layout, stats)
    return {
        "name": layout.name,
        "rows": list(layout.rows),
        "effort": result["total"],
        "components": result["components"],
        "home_row_share": result["home_row_share"],
        "same_finger_bigram_share": result["same_finger_bigram_share"],
        "hand_alternation_share": result["hand_alternation_share"],
        "finger_load": result["finger_load"],
        "hand_share": result["hand_share"],
        "unigrams": stats.unigrams,
    }


def analyze(payload):
    stats = CorpusStats(payload["corpus"][:MAX_CORPUS_CHARS])
    layouts = [
        _layout_payload(layout, stats) for layout in NAMED_LAYOUTS.values()
    ]
    if payload.get("layout"):
        custom = Layout("custom", payload["layout"].lower())
        layouts.append(_layout_payload(custom, stats))
    layouts.sort(key=lambda item: item["effort"])
    return {"layouts": layouts, "total_chars": stats.total_chars}


def run_optimize(payload):
    stats = CorpusStats(payload["corpus"][:MAX_CORPUS_CHARS])
    start_name = payload.get("start", "qwerty")
    if start_name not in NAMED_LAYOUTS:
        raise ValueError("unknown start layout %r" % (start_name,))
    iterations = max(1000, min(int(payload.get("iterations", 60000)),
                                MAX_ITERATIONS))
    result = optimize(
        NAMED_LAYOUTS[start_name],
        stats,
        seed=int(payload.get("seed", 7)),
        iterations=iterations,
        pinned=payload.get("pin", ""),
    )
    payload_out = _layout_payload(result.layout, stats)
    payload_out["start_score"] = result.start_score
    payload_out["iterations"] = result.iterations
    payload_out["accepted"] = result.accepted
    return payload_out


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, status, body, content_type):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, status, obj):
        self._send(status, json.dumps(obj), "application/json")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, _read("web/index.html"), "text/html; charset=utf-8")
        elif self.path == "/app.js":
            self._send(200, _read("web/app.js"), "text/javascript")
        elif self.path == "/style.css":
            self._send(200, _read("web/style.css"), "text/css")
        elif self.path == "/api/corpora":
            self._send_json(200, {
                "prose": _read("data/prose.txt"),
                "code": _read("data/code.txt"),
            })
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/analyze":
                self._send_json(200, analyze(payload))
            elif self.path == "/api/optimize":
                self._send_json(200, run_optimize(payload))
            else:
                self._send_json(404, {"error": "not found"})
        except (ValueError, KeyError) as exc:
            self._send_json(400, {"error": str(exc)})


def main():
    port = int(os.environ.get("PORT", "8765"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print("keyforge at http://127.0.0.1:%d (ctrl-c to stop)" % port)
    server.serve_forever()


if __name__ == "__main__":
    main()
