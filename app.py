"""domainfinder - 使われていないドメイン（未登録ドメイン）を探すツール。

判定は RDAP の応答を主とする参考情報です。404 が返っても登録可能性を
保証するものではなく、最終確認は必ずレジストラで行ってください。
"""
# Unit 001: imports / constants
import re
import socket
import time
import urllib.error
import urllib.request

from flask import Flask, jsonify, render_template_string, request

app = Flask(__name__)

DEFAULT_TLDS = [".com", ".net", ".org", ".io", ".jp", ".app", ".dev"]
ALLOWED_TLDS = DEFAULT_TLDS + [".co.jp", ".xyz", ".me", ".ai", ".tech"]
PREFIXES = ["get", "try", "use", "go", "my", "hello"]
SUFFIXES = ["ly", "hub", "lab", "hq", "base", "works", "app"]
MAX_CHECK = 50
RDAP_TIMEOUT = 10
CACHE_TTL = 300

# Unit 002: domain validation / normalisation
DOMAIN_RE = re.compile(
    r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$"
)
KEYWORD_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")


def normalize_domain(raw):
    """入力を小文字ドメインに整え、不正なら None を返す。"""
    if not isinstance(raw, str):
        return None
    d = raw.strip().lower().removeprefix("https://").removeprefix("http://")
    d = d.split("/")[0].split(":")[0].rstrip(".")
    return d if DOMAIN_RE.match(d) else None


def parse_domains(payload):
    """文字列（改行/カンマ区切り）または配列からドメイン一覧を取り出す。"""
    raw = payload.get("domains")
    items = []
    if isinstance(raw, str):
        items = re.split(r"[\s,]+", raw)
    elif isinstance(raw, list):
        items = raw
    domains, invalid = [], []
    for item in items:
        if item in (None, ""):
            continue
        d = normalize_domain(item)
        (domains if d else invalid).append(d or str(item))
    # order-preserving dedupe
    return list(dict.fromkeys(domains)), invalid


# Unit 003: candidate generation
def generate_candidates(keyword, tlds=None):
    kw = (keyword or "").strip().lower()
    if not KEYWORD_RE.match(kw):
        return []
    chosen = [t for t in (tlds or DEFAULT_TLDS) if t in ALLOWED_TLDS]
    if not chosen:
        chosen = DEFAULT_TLDS
    bases = [kw]
    bases += [p + kw for p in PREFIXES]
    bases += [kw + s for s in SUFFIXES]
    bases += [kw + "-" + s for s in ("hub", "lab", "app")]
    out = []
    for base in dict.fromkeys(bases):
        for tld in chosen:
            d = base + tld
            if DOMAIN_RE.match(d):
                out.append(d)
    return out


# Unit 004: RDAP lookup (+ DNS as auxiliary info), with a small cache
_cache = {}


def rdap_status(domain):
    """Return (status, detail). status: available_likely / taken / unknown."""
    url = "https://rdap.org/domain/" + domain
    req = urllib.request.Request(url, headers={"User-Agent": "domainfinder/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=RDAP_TIMEOUT) as resp:
            return ("taken", f"RDAP {resp.status}: 登録情報が見つかりました")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return ("available_likely", "RDAP 404: 登録情報が見つかりませんでした")
        return ("unknown", f"RDAP {e.code}: 判定できませんでした")
    except Exception as e:  # network error, timeout, etc.
        return ("unknown", f"RDAP 問い合わせエラー: {type(e).__name__}")


def dns_hint(domain):
    try:
        socket.getaddrinfo(domain, None)
        return "DNS応答あり"
    except Exception:
        return "DNS応答なし"


def check_domain(domain):
    now = time.time()
    hit = _cache.get(domain)
    if hit and now - hit[0] < CACHE_TTL:
        return hit[1]
    status, detail = rdap_status(domain)
    result = {
        "domain": domain,
        "status": status,
        "detail": detail,
        "dns": dns_hint(domain),
        "note": "参考判定です。最終確認はレジストラで行ってください。",
    }
    _cache[domain] = (now, result)
    return result


# Unit 005: pages / API
CSS = """
* { box-sizing: border-box; }
body { margin:0; font-family: system-ui, sans-serif; background:#f4f7f5; color:#1d2a22; }
main { max-width: 760px; margin: 0 auto; padding: 24px 16px 48px; }
h1 { font-size: 1.6rem; } .card { background:#fff; border:1px solid #d8e2da; border-radius:12px; padding:16px; margin:16px 0; }
label { display:block; font-weight:600; margin:10px 0 4px; }
input, textarea, button { width:100%; padding:10px; font-size:1rem; border-radius:8px; border:1px solid #b9c8bc; }
button { background:#2f6b45; color:#fff; border:0; cursor:pointer; margin-top:12px; }
.note { background:#fff8e1; border:1px solid #e6d28a; border-radius:8px; padding:10px; font-size:.9rem; }
pre { white-space: pre-wrap; word-break: break-all; background:#eef3ef; padding:12px; border-radius:8px; }
"""

SCRIPT = """
async function post(path, body, out) {
  out.textContent = '調べています…';
  const r = await fetch(path, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
  const j = await r.json();
  out.textContent = JSON.stringify(j, null, 2);
}
document.getElementById('gen').addEventListener('click', () => {
  const kw = document.getElementById('kw').value;
  post('/api/generate', {keyword: kw}, document.getElementById('genout'));
});
document.getElementById('chk').addEventListener('click', () => {
  const v = document.getElementById('domains').value;
  post('/api/check', {domains: v}, document.getElementById('chkout'));
});
"""

HTML = """<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>domainfinder - 未使用ドメイン探索</title><style>{{ css|safe }}</style></head>
<body><main>
<h1>domainfinder</h1>
<p>使われていない（未登録の可能性がある）ドメインを探すためのツールです。</p>
<p class="note">判定は RDAP への問い合わせに基づく参考情報です。空き表示でも登録できることを保証しません。最終確認は必ずレジストラで行ってください。</p>
<section class="card"><h2>キーワードから候補を作る</h2>
<label for="kw">キーワード（英小文字・数字・ハイフン）</label>
<input id="kw" placeholder="例: sakuracafe">
<button id="gen">候補を生成する</button><pre id="genout"></pre></section>
<section class="card"><h2>ドメインの空きを調べる</h2>
<label for="domains">ドメイン（複数行・カンマ区切り可、最大50件）</label>
<textarea id="domains" rows="5" placeholder="example.com&#10;my-new-idea-12345.com"></textarea>
<button id="chk">チェックする</button><pre id="chkout"></pre></section>
</main><script>{{ script|safe }}</script></body></html>
"""


@app.route("/")
def index():
    return render_template_string(HTML, css=CSS, script=SCRIPT)


@app.route("/healthz")
def healthz():
    return jsonify({"status": "ok", "service": "domainfinder"})


@app.route("/api/generate", methods=["POST"])
def api_generate():
    data = request.get_json(silent=True) or {}
    keyword = data.get("keyword", "")
    if not KEYWORD_RE.match((keyword or "").strip().lower()):
        return jsonify({"error": "keyword が不正です（英小文字・数字・ハイフン）"}), 400
    candidates = generate_candidates(keyword, data.get("tlds"))
    return jsonify({"keyword": keyword, "count": len(candidates), "candidates": candidates})


@app.route("/api/check", methods=["POST"])
def api_check():
    data = request.get_json(silent=True) or {}
    domains, invalid = parse_domains(data)
    if not domains and not invalid:
        return jsonify({"error": "domains が空です"}), 400
    if len(domains) > MAX_CHECK:
        return jsonify({"error": f"1回にチェックできるのは最大{MAX_CHECK}件までです"}), 400
    return jsonify({
        "results": [check_domain(d) for d in domains],
        "invalid": invalid,
        "disclaimer": "参考判定です。最終確認はレジストラで行ってください。",
    })


# Unit 006: entry point
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
