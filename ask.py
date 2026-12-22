import json
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    import mh7_qa_bot as bot
    bot.QA_FILE = ROOT / "data" / "qa_pairs.jsonl"
    bot.QURAN_FILE = ROOT / "data" / "quran_complete.json"
    QA_ITEMS = bot.load_qa()
    QURAN_DATA = bot.load_quran()
except Exception:
    bot = None
    QA_ITEMS = []
    QURAN_DATA = None


class handler(BaseHTTPRequestHandler):
    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _answer(self, question: str):
        if bot is None:
            return "mh7_qa_bot.py root folder mein nahi mila."
        return bot.smart_reply(question, QA_ITEMS, quran_data=QURAN_DATA)

    def do_OPTIONS(self):
        self._send_json({"ok": True})

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        question = (params.get("q") or [""])[0].strip()
        if not question:
            return self._send_json({
                "status": "online",
                "entries": len(QA_ITEMS),
                "usage": "/api/ask?q=gdp+kya+hai",
            })
        return self._send_json({"question": question, "answer": self._answer(question)})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8", errors="ignore")
        try:
            data = json.loads(raw) if raw else {}
        except Exception:
            return self._send_json({"error": "Invalid JSON"}, status=400)
        question = str(data.get("q") or data.get("question") or "").strip()
        if not question:
            return self._send_json({"error": "Missing 'q'"}, status=400)
        return self._send_json({"question": question, "answer": self._answer(question)})
