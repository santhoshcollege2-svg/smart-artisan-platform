"""
SMART ARTISAN PLATFORM (SAP) - Zero-package edition
Pure Python standard library. No pip/npm installs needed.

Run:  python server.py   ->  open http://localhost:8000

Modules implemented:
1. Image processing      : validation (magic bytes) + safe storage
2. Speech recognition    : browser Web Speech API (frontend side)
3. Translation           : MyMemory external translation API
4. LLM catalog generation: Ollama (optional) with rule-based fallback
5. Price recommendation  : pure-Python ML linear regression + heuristic
"""
import base64, hashlib, hmac, html, json, os, re, secrets, sqlite3, time, uuid
from contextlib import closing
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote, urlencode
from urllib.error import HTTPError, URLError
from urllib.request import Request as UrlRequest, urlopen

PORT = int(os.environ.get("PORT", "8000"))
ROOT = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(ROOT, "sap.db")
UPLOAD_DIR = os.path.join(ROOT, "uploads")
MODEL_PATH = os.path.join(ROOT, "price_model.json")
SECRET_PATH = os.path.join(ROOT, ".sap_secret")
OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = os.environ.get("SAP_MODEL", "llama3.2")
TRANSLATION_CONTACT_EMAIL = os.environ.get("SAP_TRANSLATION_EMAIL", "").strip()
os.makedirs(UPLOAD_DIR, exist_ok=True)

def load_secret():
    configured = os.environ.get("SAP_SECRET")
    if configured:
        if len(configured) < 32:
            raise RuntimeError("SAP_SECRET must contain at least 32 characters")
        return configured
    try:
        with open(SECRET_PATH, "r", encoding="ascii") as f:
            secret = f.read().strip()
        if secret:
            return secret
    except FileNotFoundError:
        pass
    secret = secrets.token_hex(32)
    try:
        with open(SECRET_PATH, "x", encoding="ascii") as f:
            f.write(secret)
        return secret
    except FileExistsError:
        with open(SECRET_PATH, "r", encoding="ascii") as f:
            existing = f.read().strip()
        if existing:
            return existing
        raise RuntimeError("SAP signing secret file is empty")

SECRET = load_secret()

CATEGORY_BASE = {"Home Decor": 800, "Textiles": 700, "Pottery": 500, "Jewellery": 900,
                 "Woodwork": 850, "Painting": 1200, "Clothing": 750, "Kitchenware": 600,
                 "Toys": 400, "Other": 500}
CATEGORY_KEYWORDS = [
    ("pottery|clay|ceramic|vase|terracotta", "Pottery"),
    ("wood|carv|lamp|teak", "Woodwork"),
    ("silk|cotton|wool|weave|embroid|scarf|shawl|fabric", "Textiles"),
    ("necklac|earring|bracelet|ring|bead|silver", "Jewellery"),
    ("paint|canvas|madhubani|warli|artwork", "Painting"),
    ("curtain|cushion|decor|wall hang|lantern|diya", "Home Decor"),
    ("kurti|saree|dress|shirt|wear|clothing", "Clothing"),
    ("bowl|cup|plate|spoon|kitchen|cooking", "Kitchenware"),
    ("toy|doll|puzzle|puppet|kids", "Toys"),
]
STOP = {"the", "and", "a", "an", "of", "with", "using", "by", "for", "is", "it", "this",
        "that", "to", "in", "on", "from", "its", "are", "very", "takes", "two", "days",
        "complete", "created", "made", "was", "has", "have"}

class ApiError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message

# ---------------- DATABASE ----------------
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.isolation_level = None          # autocommit mode
    return conn

def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")

def init_db():
    with closing(db()) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, email TEXT UNIQUE,
          password_hash TEXT, salt TEXT, role TEXT, created_at TEXT);
        CREATE TABLE IF NOT EXISTS products(
          id INTEGER PRIMARY KEY AUTOINCREMENT, artisan_id INTEGER, title TEXT,
          description TEXT DEFAULT '', category TEXT DEFAULT 'Other', tags TEXT DEFAULT '',
          price REAL, image_path TEXT, status TEXT DEFAULT 'draft', created_at TEXT);
        CREATE TABLE IF NOT EXISTS orders(
          id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER, product_id INTEGER,
          quantity INTEGER DEFAULT 1, total REAL, status TEXT DEFAULT 'placed', created_at TEXT);
        """)
        seed_demo(c)

def make_user(name, email, pw, role):
    salt = uuid.uuid4().hex[:16]
    return (name, email, hashlib.sha256((salt + pw).encode()).hexdigest(), salt, role, now())

DEMO_PRODUCTS = [
    ("Traditional Handcrafted Wooden Lamp", "A decorative wooden lamp handcrafted using traditional wood carving techniques. Takes two days to complete. Perfect for living room decor.", "Woodwork", "Handmade,Wooden Craft,Traditional,Home Decor", 1499, "#8B5A2B"),
    ("Handwoven Silk Scarf", "Soft silk scarf handwoven on a traditional loom by master weavers. Rich colours with elegant border design.", "Textiles", "Handmade,Silk,Woven,Traditional", 899, "#7C3AED"),
    ("Clay Pottery Vase Set", "Set of two terracotta vases shaped and baked using age-old pottery techniques. Eco-friendly and rustic.", "Pottery", "Handmade,Clay,Pottery,Eco-friendly", 649, "#C2410C"),
    ("Traditional Beaded Necklace", "Hand-strung bead necklace in traditional design by tribal artisans. Lightweight and festive.", "Jewellery", "Handmade,Beads,Jewellery,Festive", 549, "#DB2777"),
    ("Madhubani Wall Painting", "Authentic Madhubani folk painting on handmade paper, framed and ready to hang.", "Painting", "Handmade,Madhubani,Folk Art,Wall Decor", 1299, "#0F766E"),
]

def make_placeholder(title, color):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="640" height="480">'
           f'<rect width="640" height="480" fill="{color}"/>'
           '<circle cx="320" cy="170" r="85" fill="rgba(255,255,255,0.25)"/>'
           f'<text x="320" y="330" font-size="28" fill="#ffffff" text-anchor="middle" font-family="Arial">{title[:34]}</text>'
           '<text x="320" y="368" font-size="17" fill="rgba(255,255,255,0.85)" text-anchor="middle" font-family="Arial">Handmade with love</text></svg>')
    name = f"demo_{uuid.uuid4().hex[:8]}.svg"
    with open(os.path.join(UPLOAD_DIR, name), "w", encoding="utf-8") as f:
        f.write(svg)
    return "uploads/" + name

def seed_demo(c):
    if c.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0:
        return
    c.execute("INSERT INTO users(name,email,password_hash,salt,role,created_at) VALUES(?,?,?,?,?,?)",
              make_user("Demo Artisan", "artisan@demo.com", "demo1234", "artisan"))
    c.execute("INSERT INTO users(name,email,password_hash,salt,role,created_at) VALUES(?,?,?,?,?,?)",
              make_user("Demo Customer", "customer@demo.com", "demo1234", "customer"))
    aid = c.execute("SELECT id FROM users WHERE email='artisan@demo.com'").fetchone()[0]
    for title, desc, cat, tags, price, color in DEMO_PRODUCTS:
        c.execute("INSERT INTO products(artisan_id,title,description,category,tags,price,image_path,status,created_at) "
                  "VALUES(?,?,?,?,?,?,?,?,?)",
                  (aid, title, desc, cat, tags, price, make_placeholder(title, color), "published", now()))

# ---------------- AUTH ----------------
def create_token(uid, role):
    payload = base64.urlsafe_b64encode(json.dumps(
        {"uid": uid, "role": role, "exp": time.time() + 7 * 86400}).encode()).decode()
    sig = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return payload + "." + sig

def read_token(token):
    try:
        payload, sig = token.split(".")
        good = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            return None
        data = json.loads(base64.urlsafe_b64decode(payload))
        return data if data.get("exp", 0) > time.time() else None
    except Exception:
        return None

# ---------------- AI: IMAGE PROCESSING ----------------
def save_image(content, filename):
    if len(content) > 5 * 1024 * 1024:
        raise ApiError(400, "Image too large (max 5 MB)")
    ext = None
    if content[:3] == b"\xff\xd8\xff":                       ext = ".jpg"
    elif content[:8] == b"\x89PNG\r\n\x1a\n":                ext = ".png"
    elif content[:4] == b"RIFF" and content[8:12] == b"WEBP": ext = ".webp"
    if not ext:
        raise ApiError(400, "Only JPG, PNG or WEBP images are allowed")
    name = f"{uuid.uuid4().hex}{ext}"
    with open(os.path.join(UPLOAD_DIR, name), "wb") as f:
        f.write(content)
    return "uploads/" + name

# ---------------- AI: OLLAMA (optional) + FALLBACKS ----------------
def ollama(prompt, timeout=120):
    req = UrlRequest(OLLAMA_URL,
        data=json.dumps({"model": OLLAMA_MODEL, "prompt": prompt, "stream": False}).encode(),
        headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode()).get("response", "").strip()

def detect_category(text):
    t = text.lower()
    for pat, cat in CATEGORY_KEYWORDS:
        if re.search(pat, t):
            return cat
    return "Other"

def fallback_catalog(notes):
    cat = detect_category(notes)
    words = [w for w in re.findall(r"[A-Za-z]{3,}", notes) if w.lower() not in STOP][:3]
    title = ("Handcrafted " + " ".join(w.capitalize() for w in words))[:80] or f"Handcrafted {cat} Item"
    desc = (f"This beautiful {cat.lower()} piece is entirely handmade by a skilled traditional artisan. "
            f"Artisan notes: \"{notes.strip()}\" Each item is one of a kind, crafted with care using "
            "time-honoured techniques. Ideal as a gift or for your own home.")
    return {"title": title, "description": desc, "category": cat,
            "tags": ["Handmade", cat, "Traditional", "Artisan Craft", "Unique"],
            "engine": "rule-based fallback"}

def generate_catalog(notes):
    prompt = ("You are a catalog assistant for an artisan handicraft marketplace.\n"
              f'Artisan notes: "{notes}"\n'
              'Return ONLY valid JSON: {"title": "...", "description": "...", "category": "...", "tags": ["..."]}\n'
              "title: max 8 words. description: 2-3 sentences on craftsmanship and use. "
              "category: one of Home Decor, Textiles, Pottery, Jewellery, Woodwork, Painting, "
              "Clothing, Kitchenware, Toys, Other. tags: 4-6 short tags.")
    try:
        raw = ollama(prompt)
        m = re.search(r"\{.*\}", raw, re.S)
        d = json.loads(m.group() if m else raw)
        return {"title": str(d.get("title", ""))[:90],
                "description": str(d.get("description", "")),
                "category": d.get("category") or detect_category(notes),
                "tags": [str(t) for t in (d.get("tags") or [])][:6],
                "engine": f"ollama:{OLLAMA_MODEL}"}
    except Exception:
        return fallback_catalog(notes)

TRANSLATION_LANGUAGES = {
    "english": "en", "en": "en",
    "hindi": "hi", "hi": "hi",
    "tamil": "ta", "ta": "ta",
    "telugu": "te", "te": "te",
    "bengali": "bn", "bn": "bn",
    "marathi": "mr", "mr": "mr",
    "kannada": "kn", "kn": "kn",
    "malayalam": "ml", "ml": "ml",
    "gujarati": "gu", "gu": "gu",
    "punjabi": "pa", "pa": "pa",
}

def _translation_chunks(text, max_bytes=450):
    chunks = []
    while text:
        byte_count = 0
        cut = 0
        for i, char in enumerate(text):
            char_bytes = len(char.encode("utf-8"))
            if byte_count + char_bytes > max_bytes:
                break
            byte_count += char_bytes
            cut = i + 1
        if cut == len(text):
            chunks.append(text)
            break
        whitespace = list(re.finditer(r"\s", text[:cut]))
        if whitespace and whitespace[-1].start() > 0:
            cut = whitespace[-1].start()
        chunk = text[:cut].strip()
        if chunk:
            chunks.append(chunk)
        text = text[cut:].lstrip()
    return chunks

def translate_text(text, language, source_language="English"):
    if not isinstance(text, str) or not text.strip():
        raise ApiError(400, "Enter a product description to translate.")
    if len(text) > 5000:
        raise ApiError(400, "Translation text must be 5,000 characters or fewer.")
    source_code = TRANSLATION_LANGUAGES.get(str(source_language).strip().lower())
    target_code = TRANSLATION_LANGUAGES.get(str(language).strip().lower())
    if not source_code or not target_code:
        raise ApiError(400, "Choose a supported source and target language.")
    if source_code == target_code:
        return {"translated": text, "engine": "No translation needed (same language)"}

    translated_chunks = []
    for chunk in _translation_chunks(text):
        params = {
            "q": chunk,
            "langpair": f"{source_code}|{target_code}",
        }
        if TRANSLATION_CONTACT_EMAIL:
            params["de"] = TRANSLATION_CONTACT_EMAIL
        url = "https://api.mymemory.translated.net/get?" + urlencode(params)
        request = UrlRequest(url, headers={"User-Agent": "SmartArtisanPlatform/1.0"})
        try:
            with urlopen(request, timeout=15) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            try:
                error_result = json.loads(error.read().decode("utf-8"))
            except ValueError:
                error_result = {}
            details = str(error_result.get("responseDetails", ""))
            if error.code == 429 or error_result.get("quotaFinished") or "quota" in details.lower():
                raise ApiError(429, "The free translation limit has been reached. Please try again later.")
            raise ApiError(502, f"External translation service returned HTTP {error.code}.")
        except (URLError, TimeoutError):
            raise ApiError(502, "External translation service is temporarily unavailable.")
        except ValueError:
            raise ApiError(502, "External translation service returned an invalid response.")
        if not isinstance(result, dict):
            raise ApiError(502, "External translation service returned an invalid response.")
        details = str(result.get("responseDetails", ""))
        if result.get("quotaFinished") or "quota" in details.lower():
            raise ApiError(429, "The free translation limit has been reached. Please try again later.")
        if str(result.get("responseStatus", "")) != "200":
            raise ApiError(502, "External translation service could not translate this text.")
        response_data = result.get("responseData")
        translated = response_data.get("translatedText", "") if isinstance(response_data, dict) else ""
        if not isinstance(translated, str) or not translated.strip():
            raise ApiError(502, "External translation service returned an empty translation.")
        translated_chunks.append(html.unescape(translated).strip())

    return {"translated": " ".join(translated_chunks), "engine": "MyMemory external translation"}

# ---------------- AI: PRICE PREDICTION (pure-python ML) ----------------
def price_features(title, description, category, tags):
    n_tags = len([t for t in tags.split(",") if t.strip()])
    return [1.0, min(len(description) / 200.0, 3.0), min(len(title) / 40.0, 2.0),
            CATEGORY_BASE.get(category, 500) / 1000.0, min(n_tags / 5.0, 2.0)]

def recommend_price(title, description, category, tags):
    if os.path.exists(MODEL_PATH):
        try:
            w = json.load(open(MODEL_PATH))["weights"]
            x = price_features(title, description, category, tags)
            price = sum(a * b for a, b in zip(w, x)) * 1000.0
            return {"price": max(99, round(price / 10) * 10), "method": "trained linear model"}
        except Exception:
            pass
    base = CATEGORY_BASE.get(category, 500)
    n_tags = len([t for t in tags.split(",") if t.strip()])
    price = base * (1 + min(len(description), 400) / 800.0) + 40 * min(n_tags, 5)
    return {"price": max(99, round(price / 10) * 10), "method": "heuristic (train the model for ML predictions)"}

def train_price_model(samples):
    if len(samples) < 5:
        raise ValueError("Need at least 5 priced products to train (add more products first)")
    X = [price_features(s["title"], s["description"], s["category"], s["tags"]) for s in samples]
    y = [s["price"] / 1000.0 for s in samples]
    w, lr = [0.0] * len(X[0]), 0.03
    for _ in range(3000):
        for x, target in zip(X, y):
            err = sum(a * b for a, b in zip(w, x)) - target
            for j in range(len(w)):
                w[j] -= lr * err * x[j] / len(X)
    with open(MODEL_PATH, "w") as f:
        json.dump({"weights": w, "trained_on": len(X)}, f)
    preds = [sum(a * b for a, b in zip(w, x)) for x in X]
    mape = sum(abs(p - t) / max(t, 0.01) for p, t in zip(preds, y)) / len(y) * 100
    return {"trained_on": len(X), "mape_percent": round(mape, 1),
            "weights": [round(v, 4) for v in w]}

# ---------------- MULTIPART PARSER (for image uploads) ----------------
def parse_multipart(body, content_type):
    boundary = content_type.split("boundary=")[-1].strip().strip('"').encode()
    fields, files = {}, {}
    for part in body.split(b"--" + boundary)[1:-1]:
        part = part[2:-2]                             # strip leading/trailing \r\n
        if b"\r\n\r\n" not in part:
            continue
        head, _, data = part.partition(b"\r\n\r\n")
        headers = head.decode(errors="replace")
        m_name = re.search(r'name="([^"]+)"', headers)
        if not m_name:
            continue
        m_file = re.search(r'filename="([^"]*)"', headers)
        if m_file:
            files[m_name.group(1)] = {"filename": m_file.group(1), "content": data}
        else:
            fields[m_name.group(1)] = data.decode(errors="replace")
    return fields, files

# ---------------- JSON HELPERS ----------------
def product_json(r):
    return {"id": r["id"], "title": r["title"], "description": r["description"],
            "category": r["category"], "tags": r["tags"], "price": r["price"],
            "image_path": r["image_path"], "status": r["status"], "created_at": r["created_at"],
            "artisan_name": r["artisan_name"] if "artisan_name" in r.keys() else None}

def order_json(r):
    keys = r.keys()
    return {"id": r["id"], "quantity": r["quantity"], "total": r["total"], "status": r["status"],
            "created_at": r["created_at"], "product_title": r["product_title"],
            "product_image": r["product_image"], "unit_price": r["unit_price"] if "unit_price" in keys else None,
            "customer_name": r["customer_name"] if "customer_name" in keys else None,
            "artisan_name": r["artisan_name"] if "artisan_name" in keys else None}

CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "application/javascript",
                 ".svg": "image/svg+xml", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                 ".png": "image/png", ".webp": "image/webp", ".ico": "image/x-icon", ".json": "application/json"}

# ---------------- HTTP HANDLER ----------------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _send(self, code, data, ctype="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _json_body(self):
        try:
            return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        except Exception:
            return {}

    def _multipart(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        return parse_multipart(body, self.headers.get("Content-Type", ""))

    def _require(self, user, role=None):
        if not user:
            raise ApiError(401, "Please login first")
        if role and user["role"] != role:
            raise ApiError(403, f"{role.capitalize()} account required")

    def _user(self):
        h = self.headers.get("Authorization", "")
        if h.startswith("Bearer "):
            t = read_token(h[7:])
            if t:
                with closing(db()) as c:
                    row = c.execute("SELECT * FROM users WHERE id=?", (t["uid"],)).fetchone()
                if row:
                    return dict(row)
        return None

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,PUT,DELETE,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Authorization,Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):    self.route("GET")
    def do_POST(self):   self.route("POST")
    def do_PUT(self):    self.route("PUT")
    def do_DELETE(self): self.route("DELETE")

    def route(self, method):
        parsed = urlparse(self.path)
        path, query = unquote(parsed.path), {k: v[0] for k, v in parse_qs(parsed.query).items()}
        try:
            if method == "GET" and not path.startswith("/api/"):
                return self.serve_static(path)
            self.handle_api(method, path, query, self._user())
        except ApiError as e:
            self._send(e.code, {"error": e.message})
        except Exception as e:
            self._send(500, {"error": f"Server error: {e}"})

    def serve_static(self, path):
        if path == "/":
            path = "/index.html"
        full = os.path.normpath(os.path.join(ROOT, path.lstrip("/")))
        try:
            inside_root = os.path.commonpath([ROOT, full]) == ROOT
        except ValueError:
            inside_root = False
        if not inside_root:
            return self._send(403, {"error": "Forbidden"})
        if not os.path.isfile(full):
            return self._send(404, {"error": "Not found"})
        ext = os.path.splitext(full)[1].lower()
        with open(full, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES.get(ext, "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    # ------------------- ALL API ENDPOINTS -------------------
    def handle_api(self, method, path, query, user):
        # ---- AUTH ----
        if method == "POST" and path == "/api/register":
            b = self._json_body()
            name = str(b.get("name", "")).strip()
            email = str(b.get("email", "")).strip().lower()
            if not name:
                raise ApiError(400, "Name is required")
            if "@" not in email or "." not in email:
                raise ApiError(400, "Valid email is required")
            if b.get("role") not in ("artisan", "customer"):
                raise ApiError(400, "Role must be artisan or customer")
            if len(b.get("password", "")) < 6:
                raise ApiError(400, "Password must be at least 6 characters")
            with closing(db()) as c:
                try:
                    c.execute("INSERT INTO users(name,email,password_hash,salt,role,created_at) VALUES(?,?,?,?,?,?)",
                              make_user(name, email, b["password"], b["role"]))
                    row = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
                except sqlite3.IntegrityError:
                    raise ApiError(400, "Email already registered")
                u = dict(row)
            return self._send(200, {"token": create_token(u["id"], u["role"]),
                                    "user": {"id": u["id"], "name": u["name"], "email": u["email"], "role": u["role"]}})

        if method == "POST" and path == "/api/login":
            b = self._json_body()
            email = str(b.get("email", "")).strip().lower()
            with closing(db()) as c:
                row = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            if not row:
                raise ApiError(401, "Invalid email or password")
            u = dict(row)
            if hashlib.sha256((u["salt"] + b.get("password", "")).encode()).hexdigest() != u["password_hash"]:
                raise ApiError(401, "Invalid email or password")
            return self._send(200, {"token": create_token(u["id"], u["role"]),
                                    "user": {"id": u["id"], "name": u["name"], "email": u["email"], "role": u["role"]}})

        # ---- ARTISAN: AI endpoints ----
        if method == "POST" and path == "/api/ai/catalog":
            self._require(user, "artisan")
            return self._send(200, generate_catalog(self._json_body().get("notes", "")))

        if method == "POST" and path == "/api/ai/translate":
            self._require(user, "artisan")
            b = self._json_body()
            return self._send(200, translate_text(b.get("text", ""), b.get("language", "Hindi"),
                                                  b.get("sourceLanguage", "English")))

        if method == "POST" and path == "/api/ai/price":
            self._require(user, "artisan")
            b = self._json_body()
            return self._send(200, recommend_price(b.get("title", ""), b.get("description", ""),
                                                   b.get("category", "Other"), b.get("tags", "")))

        if method == "POST" and path == "/api/ai/train":
            self._require(user, "artisan")
            with closing(db()) as c:
                rows = c.execute("SELECT title,description,category,tags,price FROM products "
                                 "WHERE price IS NOT NULL AND price > 0").fetchall()
            try:
                return self._send(200, train_price_model([dict(r) for r in rows]))
            except ValueError as e:
                raise ApiError(400, str(e))

        # ---- ARTISAN: products ----
        if method == "POST" and path == "/api/artisan/products":
            self._require(user, "artisan")
            fields, files = self._multipart()
            f = files.get("image")
            if not f or not f["content"]:
                raise ApiError(400, "Please choose a product image")
            image_path = save_image(f["content"], f["filename"])
            price = None
            if fields.get("price"):
                try:
                    price = float(fields["price"])
                except ValueError:
                    price = None
            with closing(db()) as c:
                cur = c.execute("INSERT INTO products(artisan_id,title,description,category,tags,price,image_path,status,created_at) "
                                "VALUES(?,?,?,?,?,?,?,?,?)",
                                (user["id"], (fields.get("title") or "Untitled").strip(),
                                 fields.get("description", ""), fields.get("category") or "Other",
                                 fields.get("tags", ""), price, image_path, "draft", now()))
                pid = cur.lastrowid
            return self._send(200, {"id": pid, "message": "Product saved as draft"})

        if method == "GET" and path == "/api/artisan/products":
            self._require(user, "artisan")
            with closing(db()) as c:
                rows = c.execute("SELECT p.*, u.name AS artisan_name FROM products p "
                                 "JOIN users u ON u.id=p.artisan_id WHERE p.artisan_id=? "
                                 "ORDER BY p.created_at DESC", (user["id"],)).fetchall()
            return self._send(200, [product_json(r) for r in rows])

        m = re.match(r"^/api/artisan/products/(\d+)$", path)
        if m and method == "PUT":
            self._require(user, "artisan")
            b, pid = self._json_body(), int(m.group(1))
            with closing(db()) as c:
                p = c.execute("SELECT * FROM products WHERE id=? AND artisan_id=?", (pid, user["id"])).fetchone()
                if not p:
                    raise ApiError(404, "Product not found")
                c.execute("UPDATE products SET title=?, description=?, category=?, tags=?, price=? WHERE id=?",
                          (b.get("title") or p["title"], b.get("description", p["description"]),
                           b.get("category") or p["category"], b.get("tags", p["tags"]),
                           b.get("price") if b.get("price") is not None else p["price"], pid))
            return self._send(200, {"message": "Product updated"})

        m = re.match(r"^/api/artisan/products/(\d+)/publish$", path)
        if m and method == "POST":
            self._require(user, "artisan")
            pid = int(m.group(1))
            with closing(db()) as c:
                p = c.execute("SELECT * FROM products WHERE id=? AND artisan_id=?", (pid, user["id"])).fetchone()
                if not p:
                    raise ApiError(404, "Product not found")
                if not p["price"]:
                    raise ApiError(400, "Set a price first (use the AI price suggestion button)")
                c.execute("UPDATE products SET status='published' WHERE id=?", (pid,))
            return self._send(200, {"message": "Product published to marketplace"})

        m = re.match(r"^/api/artisan/products/(\d+)$", path)
        if m and method == "DELETE":
            self._require(user, "artisan")
            pid = int(m.group(1))
            with closing(db()) as c:
                p = c.execute("SELECT * FROM products WHERE id=? AND artisan_id=?", (pid, user["id"])).fetchone()
                if not p:
                    raise ApiError(404, "Product not found")
                c.execute("DELETE FROM products WHERE id=?", (pid,))
            return self._send(200, {"message": "Product deleted"})

        # ---- ARTISAN: orders ----
        if method == "GET" and path == "/api/artisan/orders":
            self._require(user, "artisan")
            with closing(db()) as c:
                rows = c.execute("SELECT o.*, p.title AS product_title, p.image_path AS product_image, "
                                 "u.name AS customer_name FROM orders o "
                                 "JOIN products p ON p.id=o.product_id "
                                 "JOIN users u ON u.id=o.customer_id "
                                 "WHERE p.artisan_id=? ORDER BY o.created_at DESC", (user["id"],)).fetchall()
            return self._send(200, [order_json(r) for r in rows])

        m = re.match(r"^/api/artisan/orders/(\d+)/status$", path)
        if m and method == "POST":
            self._require(user, "artisan")
            b, oid = self._json_body(), int(m.group(1))
            if b.get("status") not in ("placed", "shipped", "delivered", "cancelled"):
                raise ApiError(400, "Invalid status")
            with closing(db()) as c:
                row = c.execute("SELECT o.id FROM orders o JOIN products p ON p.id=o.product_id "
                                "WHERE o.id=? AND p.artisan_id=?", (oid, user["id"])).fetchone()
                if not row:
                    raise ApiError(404, "Order not found")
                c.execute("UPDATE orders SET status=? WHERE id=?", (b["status"], oid))
            return self._send(200, {"message": "Order status updated"})

        # ---- CUSTOMER: marketplace ----
        if method == "GET" and path == "/api/products":
            sql = ("SELECT p.*, u.name AS artisan_name FROM products p "
                   "JOIN users u ON u.id=p.artisan_id WHERE p.status='published'")
            args = []
            if query.get("q"):
                sql += " AND (p.title LIKE ? OR p.description LIKE ? OR p.tags LIKE ?)"
                args += [f"%{query['q']}%"] * 3
            if query.get("category"):
                sql += " AND p.category=?"
                args.append(query["category"])
            with closing(db()) as c:
                rows = c.execute(sql + " ORDER BY p.created_at DESC", args).fetchall()
            return self._send(200, [product_json(r) for r in rows])

        m = re.match(r"^/api/products/(\d+)$", path)
        if m and method == "GET":
            with closing(db()) as c:
                r = c.execute("SELECT p.*, u.name AS artisan_name FROM products p "
                              "JOIN users u ON u.id=p.artisan_id WHERE p.id=?", (int(m.group(1)),)).fetchone()
            if not r or (r["status"] != "published" and (not user or user["id"] != r["artisan_id"])):
                raise ApiError(404, "Product not found")
            return self._send(200, product_json(r))

        # ---- CUSTOMER: orders ----
        if method == "POST" and path == "/api/orders":
            self._require(user, "customer")
            items = self._json_body().get("items", [])
            if not items:
                raise ApiError(400, "Cart is empty")
            ids = []
            with closing(db()) as c:
                c.execute("BEGIN")
                try:
                    for it in items:
                        p = c.execute("SELECT * FROM products WHERE id=? AND status='published'",
                                      (it.get("product_id"),)).fetchone()
                        if not p:
                            raise ApiError(400, f"Product {it.get('product_id')} is no longer available")
                        qty = max(1, int(it.get("quantity", 1)))
                        cur = c.execute("INSERT INTO orders(customer_id,product_id,quantity,total,status,created_at) "
                                        "VALUES(?,?,?,?,?,?)",
                                        (user["id"], p["id"], qty, (p["price"] or 0) * qty, "placed", now()))
                        ids.append(cur.lastrowid)
                    c.execute("COMMIT")
                except Exception:
                    c.execute("ROLLBACK")
                    raise
            return self._send(200, {"order_ids": ids, "message": "Order placed successfully"})

        if method == "GET" and path == "/api/customer/orders":
            self._require(user, "customer")
            with closing(db()) as c:
                rows = c.execute("SELECT o.*, p.title AS product_title, p.image_path AS product_image, "
                                 "p.price AS unit_price, a.name AS artisan_name FROM orders o "
                                 "JOIN products p ON p.id=o.product_id "
                                 "JOIN users a ON a.id=p.artisan_id "
                                 "WHERE o.customer_id=? ORDER BY o.created_at DESC", (user["id"],)).fetchall()
            return self._send(200, [order_json(r) for r in rows])

        raise ApiError(404, "API endpoint not found")

if __name__ == "__main__":
    init_db()
    print("=" * 60)
    print("  SMART ARTISAN PLATFORM (SAP) - zero-package edition")
    print(f"  Open     : http://localhost:{PORT}")
    print("  Artisan  : artisan@demo.com  / demo1234")
    print("  Customer : customer@demo.com / demo1234")
    print("  Optional : install Ollama (ollama.ai) + run 'ollama pull llama3.2'")
    print("             for real AI catalog generation and translation.")
    print("=" * 60)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()