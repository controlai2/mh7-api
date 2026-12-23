"""
MH7 Background Image Generator with Quality-Check & Auto-Regenerate Loop
File path in GitHub repo: api/image.py
Works on Vercel (Free Tier) using Cloudflare Workers AI Free Allowance:
  - 10,000 free Neurons/day (~230 FLUX.1 [schnell] 512x512 images/day)
  - Requires 2 Environment Variables in Vercel (NEVER put keys in GitHub!):
      CLOUDFLARE_ACCOUNT_ID
      CLOUDFLARE_API_TOKEN

Endpoint:
  GET  /api/image?prompt=a+cute+robot+in+park
  POST /api/image  {"prompt": "a cute robot in park", "max_tries": 2}
"""
import base64
import json
import os
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler

MIN_IMAGE_BYTES = 8000  # Blank/broken images reject karne ke liye basic check


def generate_flux_image(prompt: str, account_id: str, api_token: str, steps: int = 4):
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    payload = json.dumps({"prompt": prompt, "steps": steps}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json",
            "User-Agent": "MH7-ImageGen/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    b64 = (data.get("result") or {}).get("image")
    if not b64:
        return None
    raw = base64.b64decode(b64)
    return raw, b64


def quality_ok(img_bytes: bytes) -> bool:
    """Checks image is non-empty, valid PNG/JPEG header, and not tiny/blank."""
    if not img_bytes or len(img_bytes) < MIN_IMAGE_BYTES:
        return False
    is_png = img_bytes.startswith(b"\x89PNG")
    is_jpg = img_bytes.startswith(b"\xff\xd8\xff")
    return is_png or is_jpg


def generate_with_retry(prompt: str, account_id: str, api_token: str, max_tries: int = 2):
    """Draw -> Check -> Auto-regenerate with refined prompt if needed."""
    max_tries = max(1, min(int(max_tries), 3))
    best_b64 = None
    best_bytes = 0
    attempt_used = 0
    used_prompt = prompt

    for attempt in range(1, max_tries + 1):
        attempt_used = attempt
        if attempt == 1:
            used_prompt = prompt
        else:
            used_prompt = f"{prompt}, high detail, sharp focus, clear composition"
        try:
            res = generate_flux_image(used_prompt, account_id, api_token, steps=4 if attempt == 1 else 6)
            if not res:
                continue
            raw, b64 = res
            if len(raw) > best_bytes:
                best_bytes = len(raw)
                best_b64 = b64
            if quality_ok(raw):
                return {
                    "ok": True,
                    "attempts": attempt_used,
                    "matched_prompt": used_prompt,
                    "bytes": len(raw),
                    "image_data_url": f"data:image/png;base64,{b64}",
                }
        except Exception as e:
            if attempt == max_tries and not best_b64:
                return {"ok": False, "error": str(e), "attempts": attempt_used}

    if best_b64:
        return {
            "ok": True,
            "attempts": attempt_used,
            "matched_prompt": used_prompt,
            "bytes": best_bytes,
            "image_data_url": f"data:image/png;base64,{best_b64}",
        }
    return {"ok": False, "error": "Image generate nahi ho saki.", "attempts": attempt_used}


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

    def do_OPTIONS(self):
        self._send_json({"ok": True})

    def _handle(self, prompt: str, max_tries: int = 2):
        if not prompt:
            return self._send_json({"error": "Missing 'prompt'"}, status=400)
        acc = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
        tok = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
        if not acc or not tok:
            return self._send_json(
                {
                    "error": "Vercel Environment Variables missing: CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN"
                },
                status=500,
            )
        result = generate_with_retry(prompt, acc, tok, max_tries=max_tries)
        return self._send_json(result, status=200 if result.get("ok") else 502)

    def do_GET(self):
        params = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        prompt = (params.get("prompt") or params.get("q") or [""])[0].strip()
        max_tries = int((params.get("max_tries") or ["2"])[0])
        self._handle(prompt, max_tries)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8", errors="ignore")
        try:
            data = json.loads(raw) if raw else {}
        except Exception:
            return self._send_json({"error": "Invalid JSON"}, status=400)
        prompt = str(data.get("prompt") or data.get("q") or "").strip()
        max_tries = int(data.get("max_tries") or 2)
        self._handle(prompt, max_tries)
