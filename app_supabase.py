from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask import jsonify
from datetime import datetime
import sqlite3
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
from decimal import Decimal, InvalidOperation
from contextlib import closing
from zoneinfo import ZoneInfo
import os
import secrets
import json
from werkzeug.utils import secure_filename
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from pathlib import Path
load_dotenv()
app = Flask(__name__)
def get_secret_key():
    configured = os.environ.get("SECRET_KEY")
    if configured:
        return configured
    folder = Path(app.instance_path)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    key_path = folder / "secret_key"
    if not key_path.exists():
        try:
            with os.fdopen(os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
                f.write(secrets.token_hex(32))
        except FileExistsError:
            pass
    return key_path.read_text().strip()

app.secret_key = get_secret_key()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1")

PRODUCTS = [
    ('Beras 1Kg', 15000, 'beras.jpg'),
    ('Gula 1Kg', 18000, 'gula.jpeg'),
    ('Minyak Goreng 1L', 19000, 'minyak.jpeg'),
    ('Telur 1Kg', 28000, 'telur.jpeg'),
    ('Tepung Terigu 1Kg', 12000, 'tepung.jpeg'),
    ('Garam', 3000, 'garam.jpeg'),
    ('Mie Instan', 3500, 'mie.jpeg'),
    ('Roti', 5000, 'roti.jpeg'),
    ('Biskuit', 7000, 'biskuit.jpeg'),
    ('Air Mineral', 4000, 'air.jpeg'),
    ('Teh Kemasan', 5000, 'teh.jpeg'),
    ('Kopi Sachet', 2000, 'kopi.png'),
    ('Sabun Mandi', 4000, 'sabun.jpeg'),
    ('Sampo', 2000, 'sampo.jpeg'),
    ('Pasta Gigi', 5000, 'pasta gigi.jpeg'),
    ('Sikat Gigi', 5000, 'sikat gigi.jpeg'),
    ('Deterjen Sachet', 2000, 'deterjen.jpeg'),
    ('Sabun Cuci Piring', 5000, 'sabun cuci piring.jpeg'),
    ('Pewangi Pakaian', 3000, 'pewangi.jpg'),
    ('Kantong Plastik', 2000, 'kantong.jpeg'),
    ('Pulpen', 3000, 'pulpen.jpeg'),
    ('Buku Tulis', 5000, 'buku tulis.jpeg'),
    ('Baterai', 5000, 'baterai.jpeg'),
    ('Korek Api', 2000, 'korek.jpeg'),
    ('Tisu', 5000, 'tisu.jpeg'),
]
TAX_BP = 1000
METHODS = {"cash": "Tunai", "qris": "QRIS (Simulasi)", "ewallet": "E-Wallet (Simulasi)", "bank": "Transfer Bank (Simulasi)"}
WALLETS = ("DANA", "GoPay", "OVO", "ShopeePay", "LinkAja")
BANKS = ("BCA", "BRI", "BNI", "Mandiri", "BTN", "Bank lain")

@app.before_request
def session_identity():
    if request.endpoint not in ("login", "logout", "static") and "user_id" not in session:
        return redirect(url_for("login"))
    if "form_token" not in session:
        session["form_token"] = secrets.token_hex(24)
    session.permanent = True


def supabase_sign_in(email, password):
    """Verifikasi kredensial lewat Supabase Auth; password tidak disimpan."""
    base_url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    public_key = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "")
    if not base_url or not public_key:
        raise RuntimeError("SUPABASE_URL atau SUPABASE_PUBLISHABLE_KEY belum diatur di .env")
    payload = json.dumps({"email": email, "password": password}).encode("utf-8")
    req = Request(base_url + "/auth/v1/token?grant_type=password", data=payload,
                  headers={"apikey": public_key, "Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(req, timeout=15) as response:
            data = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8"))
            message = detail.get("msg") or detail.get("message") or "Email atau password salah."
        except Exception:
            message = "Login gagal. Periksa email dan password."
        raise ValueError(message)
    except URLError:
        raise RuntimeError("Tidak dapat terhubung ke Supabase. Periksa koneksi internet.")
    user = data.get("user") or {}
    if not user.get("id"):
        raise ValueError("Supabase tidak mengembalikan identitas akun.")
    return user["id"], user.get("email", email)


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("index"))
    if request.method == "POST":
        if not secrets.compare_digest(request.form.get("form_token", ""), session.get("form_token", "")):
            flash("Formulir kedaluwarsa. Muat ulang halaman lalu coba lagi.", "error")
            return redirect(url_for("login"))
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        if not email or not password:
            flash("Email dan password wajib diisi.", "error")
            return render_template("login.html", form_token=session["form_token"])
        try:
            user_id, user_email = supabase_sign_in(email, password)
        except (ValueError, RuntimeError) as exc:
            flash(str(exc), "error")
            return render_template("login.html", form_token=session["form_token"])
        session.clear()
        session["user_id"] = user_id
        session["user_email"] = user_email
        session["form_token"] = secrets.token_hex(24)
        session.permanent = True
        return redirect(url_for("index"))
    return render_template("login.html", form_token=session["form_token"])


@app.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

def now_wib():
    return datetime.now(ZoneInfo("Asia/Jakarta"))

def db():
    database_url = os.environ.get("DATABASE_URL")

    if not database_url:
        raise RuntimeError("DATABASE_URL belum ditemukan di file .env")

    conn = psycopg2.connect(
        database_url,
        cursor_factory=RealDictCursor,
        sslmode="require"
    )

    with conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS ledger (
                id BIGSERIAL PRIMARY KEY,
                owner TEXT NOT NULL,
                date TEXT NOT NULL,
                kind TEXT NOT NULL CHECK(kind IN ('in', 'out', 'noncash')),
                note TEXT NOT NULL,
                method TEXT NOT NULL,
                amount BIGINT NOT NULL CHECK(amount > 0),
                reference TEXT NOT NULL UNIQUE
            )
        """)

        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_ledger_owner
            ON ledger(owner, id)
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id BIGSERIAL PRIMARY KEY,
                owner TEXT NOT NULL,
                name TEXT NOT NULL,
                price BIGINT NOT NULL CHECK(price > 0),
                image TEXT NOT NULL DEFAULT '',
                active BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                UNIQUE(owner, name)
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_products_owner_active ON products(owner, active, id)")

    conn.commit()
    return conn

def ensure_owner_products(conn, owner):
    """Seed the original catalog once for each owner without overwriting edits."""
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM products WHERE owner=%s", (owner,))
        if cur.fetchone()["n"] == 0:
            cur.executemany(
                "INSERT INTO products(owner,name,price,image) VALUES(%s,%s,%s,%s) ON CONFLICT(owner,name) DO NOTHING",
                [(owner, name, price, image) for name, price, image in PRODUCTS]
            )
    conn.commit()

def get_products(owner, active_only=True):
    with closing(db()) as conn:
        ensure_owner_products(conn, owner)
        with conn.cursor() as cur:
            if active_only:
                cur.execute("SELECT id,name,price,image,active FROM products WHERE owner=%s AND active=TRUE ORDER BY id", (owner,))
            else:
                cur.execute("SELECT id,name,price,image,active FROM products WHERE owner=%s ORDER BY id", (owner,))
            return cur.fetchall()

def product_map(owner):
    return {row["name"]: row for row in get_products(owner)}

def ledger_totals(conn, owner):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT
                COALESCE(SUM(CASE WHEN kind='in' THEN amount ELSE 0 END), 0) AS incoming,
                COALESCE(SUM(CASE WHEN kind='out' THEN amount ELSE 0 END), 0) AS outgoing,
                COALESCE(SUM(CASE WHEN kind='noncash' THEN amount ELSE 0 END), 0) AS noncash
            FROM ledger
            WHERE owner = %s
        """, (owner,))
        row = cur.fetchone()

    totals = dict(row)
    totals["balance"] = totals["incoming"] - totals["outgoing"]
    return totals

def form_valid():
    return secrets.compare_digest(request.form.get("form_token", ""), session.get("form_token", ""))

def parse_money(raw):
    raw = raw.strip()
    if raw.startswith("Rp"):
        raw = raw[2:].strip()
    raw = raw.replace(".", "").replace(",", "").replace(" ", "")
    if not raw.isascii() or not raw.isdigit() or len(raw) > 11:
        raise ValueError("Masukkan nominal rupiah dalam angka.")
    return int(raw)

@app.get("/kas")
def ledger():
    owner = session["user_id"]

    with closing(db()) as conn:
        totals = ledger_totals(conn, owner)

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT *
                FROM ledger
                WHERE owner = %s
                ORDER BY id DESC
                LIMIT 100
                """,
                (owner,)
            )
            entries = cur.fetchall()

    return render_template(
        "ledger.html",
        totals=totals,
        entries=entries,
        entry_token=secrets.token_hex(16)
    )

@app.post("/kas")
def add_ledger():
    return "Pencatatan kas otomatis.", 405

def rupiah(amount):
    return "Rp " + f"{int(amount):,}".replace(",", ".")

@app.template_filter("rupiah")
def rupiah_filter(amount):
    return rupiah(amount)

def get_cart():
    return session.setdefault("cart", {})

def cart_summary():
    cart = get_cart()
    rows, total_qty, total = [], 0, 0
    catalog = product_map(session["user_id"])
    for name, qty in cart.items():
        if name not in catalog:
            continue
        product = catalog[name]
        price, image = int(product["price"]), product["image"]
        subtotal = price * int(qty)
        rows.append({"name": name, "qty": int(qty), "price": price,
                     "subtotal": subtotal, "image": image})
        total_qty += int(qty)
        total += subtotal
    return rows, total_qty, total

def parse_discount(raw):
    try:
        number = Decimal(str(raw).strip())
        if not number.is_finite() or not 0 <= number <= 100:
            raise ValueError
        bp = number * 100
        if bp != bp.to_integral_value():
            raise ValueError
        return int(bp)
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("Diskon harus 0–100% dengan maksimal dua angka desimal.")

def calculate_totals(subtotal, discount_bp, tax_bp):
    # Integer rupiah; half-up rounding on each adjustment.
    discount = (subtotal * discount_bp + 5000) // 10000
    base = subtotal - discount
    tax = (base * tax_bp + 5000) // 10000
    return {"subtotal": subtotal, "discount": discount, "after_discount": base,
            "tax": tax, "total": base + tax,
            "discount_rate": f"{discount_bp / 100:g}", "tax_rate": f"{tax_bp / 100:g}"}

def index_context():
    rows, total_qty, total = cart_summary()
    settings = session.get("payment_settings", {})
    method = settings.get("method", "cash")
    discount_bp = parse_discount(settings.get("discount", "0")) if method != "cash" else 0
    totals = calculate_totals(total, discount_bp, TAX_BP if method != "cash" else 0)
    if "checkout_token" not in session:
        session["checkout_token"] = secrets.token_hex(16)
    product_rows = get_products(session["user_id"])
    return {
        "products": [(p["name"], p["price"], p["image"]) for p in product_rows],
        "product_count": len(product_rows),
        "cart": rows,
        "total_qty": total_qty,
        "totals": totals,
        "wallets": WALLETS,
        "banks": BANKS,
        "tax_bp": TAX_BP,
        "payment_settings": session.get("payment_settings", {}),
    }

@app.get("/produk")
def manage_products():
    products = get_products(session["user_id"], active_only=False)
    return render_template("products.html", products=products, form_token=session["form_token"])

@app.post("/produk/tambah")
def create_product():
    if not form_valid():
        flash("Formulir kedaluwarsa. Muat ulang halaman.", "error")
        return redirect(url_for("manage_products"))
    name = request.form.get("name", "").strip()
    try:
        price = parse_money(request.form.get("price", ""))
        if not name or len(name) > 100 or price <= 0:
            raise ValueError
    except ValueError:
        flash("Nama produk dan harga yang valid wajib diisi.", "error")
        return redirect(url_for("manage_products"))
    image_name = ""
    upload = request.files.get("image")
    if upload and upload.filename:
        ext = Path(secure_filename(upload.filename)).suffix.lower()
        if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
            flash("Foto harus berformat JPG, PNG, atau WEBP.", "error")
            return redirect(url_for("manage_products"))
        image_name = "uploads/" + secrets.token_hex(12) + ext
        folder = Path(app.static_folder) / "uploads"
        folder.mkdir(parents=True, exist_ok=True)
        upload.save(folder / Path(image_name).name)
    try:
        with closing(db()) as conn, conn.cursor() as cur:
            ensure_owner_products(conn, session["user_id"])
            cur.execute("INSERT INTO products(owner,name,price,image) VALUES(%s,%s,%s,%s)",
                        (session["user_id"], name, price, image_name))
            conn.commit()
        flash("Produk berhasil ditambahkan.", "success")
    except psycopg2.IntegrityError:
        conn.rollback()
        flash("Nama produk tersebut sudah digunakan.", "error")
    return redirect(url_for("manage_products"))

@app.post("/produk/<int:product_id>/edit")
def edit_product(product_id):
    if not form_valid():
        flash("Formulir kedaluwarsa. Muat ulang halaman.", "error")
        return redirect(url_for("manage_products"))
    name = request.form.get("name", "").strip()
    try:
        price = parse_money(request.form.get("price", ""))
        if not name or len(name) > 100 or price <= 0:
            raise ValueError
    except ValueError:
        flash("Nama produk dan harga yang valid wajib diisi.", "error")
        return redirect(url_for("manage_products"))
    try:
        with closing(db()) as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE products SET name=%s,price=%s WHERE id=%s AND owner=%s",
                            (name, price, product_id, session["user_id"]))
            conn.commit()
        flash("Produk berhasil diperbarui.", "success")
    except psycopg2.IntegrityError:
        conn.rollback()
        flash("Nama produk tersebut sudah digunakan.", "error")
    return redirect(url_for("manage_products"))

@app.post("/produk/<int:product_id>/status")
def toggle_product(product_id):
    if not form_valid():
        flash("Formulir kedaluwarsa. Muat ulang halaman.", "error")
        return redirect(url_for("manage_products"))
    with closing(db()) as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE products SET active=NOT active WHERE id=%s AND owner=%s",
                        (product_id, session["user_id"]))
        conn.commit()
    session["cart"] = {}
    session.pop("checkout_token", None)
    flash("Status produk berhasil diubah.", "success")
    return redirect(url_for("manage_products"))

@app.get("/")
def index():
    return render_template("index.html", **index_context())

@app.post("/add")
def add():
    name = request.form.get("name", "")
    try:
        qty = int(request.form.get("qty", "1"))
        if name not in product_map(session["user_id"]) or qty < 1 or qty > 999:
            raise ValueError
    except ValueError:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"success": False, "message": "Produk atau jumlah tidak valid."}), 400
        flash("Produk atau jumlah tidak valid.", "error")
        return redirect(url_for("index"))

    cart = get_cart()
    cart[name] = min(int(cart.get(name, 0)) + qty, 999)
    session.modified = True
    session.pop("checkout_token", None)

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        page_html = render_template("index.html", **index_context())
        return jsonify({
            "success": True,
            "message": f"{name} ditambahkan ke keranjang.",
            "html": page_html,
        })

    flash(f"{name} ditambahkan ke keranjang.", "success")
    return redirect(url_for("index"))

@app.post("/update")
def update():
    cart = get_cart()
    for name in list(cart):
        try:
            qty = int(request.form.get("qty_" + name, cart[name]))
            if qty <= 0:
                cart.pop(name, None)
            else:
                cart[name] = min(qty, 999)
        except (ValueError, TypeError):
            pass
    session.modified = True
    session.pop("checkout_token", None)
    return redirect(url_for("index"))

@app.post("/remove/<path:name>")
def remove(name):
    cart = get_cart()
    cart.pop(name, None)
    session.modified = True
    session.pop("checkout_token", None)
    return redirect(url_for("index"))

@app.post("/clear")
def clear():
    session["cart"] = {}
    session.pop("payment_settings", None)
    session.pop("checkout_token", None)
    return redirect(url_for("index"))

@app.post("/checkout")
def checkout():
    rows, _, total = cart_summary()
    if not rows:
        flash("Keranjang masih kosong. Tambahkan produk terlebih dahulu.", "error")
        return redirect(url_for("index"))
    token = request.form.get("checkout_token", "")
    if not form_valid() or not token or not secrets.compare_digest(token, session.get("checkout_token", "")):
        flash("Formulir transaksi kedaluwarsa. Periksa ulang keranjang.", "error")
        return redirect(url_for("index"))
    method = request.form.get("method", "cash")
    wallet = request.form.get("wallet", "")
    bank = request.form.get("bank", "")
    if method not in METHODS or (method == "ewallet" and wallet not in WALLETS) or (method == "bank" and bank not in BANKS):
        flash("Pilih metode pembayaran yang valid.", "error")
        return redirect(url_for("index"))
    try:
        discount_bp = parse_discount(request.form.get("discount", "0")) if method != "cash" else 0
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    totals = calculate_totals(total, discount_bp, TAX_BP if method != "cash" else 0)
    session["payment_settings"] = {"method": method, "wallet": wallet, "bank": bank, "discount": totals["discount_rate"]}
    final_total = totals["total"]
    if method != "cash":
        if request.form.get("digital_confirm") != "yes":
            flash("Centang konfirmasi pembayaran simulasi terlebih dahulu.", "error")
            return redirect(url_for("index"))
        payment = final_total
    else:
        try:
            payment = parse_money(request.form.get("payment", ""))
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(url_for("index"))
        if payment < final_total:
            flash(f"Uang masih kurang {rupiah(final_total - payment)}.", "error")
            return redirect(url_for("index"))
    now = now_wib()
    method_label = (wallet + " (E-Wallet Simulasi)") if method == "ewallet" else (bank + " (Transfer Bank Simulasi)") if method == "bank" else METHODS[method]
    receipt = {
        "number": now.strftime("%Y%m%d%H%M%S") + "-" + secrets.token_hex(2).upper(),
        "date": now.strftime("%d-%m-%Y %H:%M:%S") + " WIB",
        "items": rows, **totals, "payment": payment, "change": payment-final_total,
        "method": method, "method_label": method_label
    }
    try:
        with closing(db()) as conn:
            with conn.cursor() as cur:
                if final_total > 0:
                    cur.execute(
                        """
                        INSERT INTO ledger
                        (owner, date, kind, note, method, amount, reference)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            session["user_id"],
                            receipt["date"],
                            "in" if method == "cash" else "noncash",
                            "Penjualan " + receipt["number"],
                            method_label,
                            payment if method == "cash" else final_total,
                            "sale-" + receipt["number"]
                        )
                    )

                if method == "cash" and payment > final_total:
                    cur.execute(
                        """
                        INSERT INTO ledger
                        (owner, date, kind, note, method, amount, reference)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            session["user_id"],
                            receipt["date"],
                            "out",
                            "Kembalian " + receipt["number"],
                            method_label,
                            payment - final_total,
                            "change-" + receipt["number"]
                        )
                    )

            conn.commit()

    except psycopg2.IntegrityError:
        conn.rollback()
        flash("Transaksi ini sudah tercatat. Periksa menu Kas.", "error")
        session["cart"] = {}
        session.pop("checkout_token", None)
        return redirect(url_for("ledger"))
    session.pop("checkout_token", None)
    session["cart"] = {}
    session.pop("payment_settings", None)
    return render_template("receipt.html", receipt=receipt)

if __name__ == "__main__":
    app.run()
