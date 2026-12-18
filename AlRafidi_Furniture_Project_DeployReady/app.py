# -*- coding: utf-8 -*-
import os, sqlite3, secrets
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, make_response
from werkzeug.security import generate_password_hash, check_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "store.db")
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "CHANGE-THIS-TO-A-LONG-RANDOM-SECRET")

SITE_NAME = "شركة الرافدين للمفروشات"
SITE_URL = os.environ.get("SITE_URL", "https://example.com").rstrip("/")
WHATSAPP = "07766271230"
CATEGORIES = ["جلسات عربية", "منادر", "مراتب ومخدات", "أقمشة ومفروشات", "أثاث منزلي"]

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS products(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, category TEXT,
            price TEXT, description TEXT, image TEXT, active INTEGER DEFAULT 1,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP)""")
        con.execute("""CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT, customer TEXT, phone TEXT,
            product TEXT, details TEXT, status TEXT DEFAULT 'جديد',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP)""")
        con.execute("""CREATE TABLE IF NOT EXISTS admins(
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password TEXT)""")
        if not con.execute("SELECT id FROM admins LIMIT 1").fetchone():
            con.execute("INSERT INTO admins(username,password) VALUES(?,?)",
                        ("admin", generate_password_hash("ChangeMe123!")))
        if not con.execute("SELECT id FROM products LIMIT 1").fetchone():
            con.execute("INSERT INTO products(name,category,price,description,active) VALUES(?,?,?,?,1)",
                        ("جلسة عربية حسب الطلب", "جلسات عربية", "حسب التفصيل",
                         "تواصل معنا لتحديد المقاسات والأقمشة والتفاصيل المناسبة."))

def admin_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapped

@app.context_processor
def common():
    return {"site_name": SITE_NAME, "whatsapp": WHATSAPP, "site_url": SITE_URL}

@app.route("/")
def home():
    with db() as con:
        products = con.execute("SELECT * FROM products WHERE active=1 ORDER BY id DESC").fetchall()
    return render_template("home.html", products=products)

@app.route("/product/<int:product_id>")
def product(product_id):
    with db() as con:
        item = con.execute("SELECT * FROM products WHERE id=? AND active=1", (product_id,)).fetchone()
    if not item:
        return "المنتج غير موجود", 404
    return render_template("product.html", item=item)

@app.route("/order", methods=["POST"])
def order():
    customer = request.form.get("customer","").strip()
    phone = request.form.get("phone","").strip()
    product_name = request.form.get("product","").strip()
    details = request.form.get("details","").strip()
    if not customer or not phone or not product_name:
        flash("يرجى إدخال الاسم ورقم الهاتف والمنتج.")
        return redirect(request.referrer or url_for("home"))
    with db() as con:
        con.execute("INSERT INTO orders(customer,phone,product,details) VALUES(?,?,?,?)",
                    (customer, phone, product_name, details))
    return render_template("order_success.html", customer=customer)

@app.route("/admin/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        with db() as con:
            row = con.execute("SELECT * FROM admins WHERE username=?", (request.form.get("username",""),)).fetchone()
        if row and check_password_hash(row["password"], request.form.get("password","")):
            session["admin"] = row["username"]
            return redirect(url_for("dashboard"))
        flash("بيانات الدخول غير صحيحة.")
    return render_template("login.html")

@app.route("/admin/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/admin")
@admin_required
def dashboard():
    with db() as con:
        products = con.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
        orders = con.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 100").fetchall()
    return render_template("dashboard.html", products=products, orders=orders)

@app.route("/admin/product/save", methods=["POST"])
@admin_required
def save_product():
    pid = request.form.get("id")
    values = (request.form.get("name","").strip(), request.form.get("category",""),
              request.form.get("price",""), request.form.get("description",""),
              request.form.get("image","").strip(), 1 if request.form.get("active") else 0)
    if not values[0]:
        flash("اسم المنتج مطلوب.")
        return redirect(url_for("dashboard"))
    with db() as con:
        if pid:
            con.execute("UPDATE products SET name=?,category=?,price=?,description=?,image=?,active=? WHERE id=?",
                        values + (pid,))
        else:
            con.execute("INSERT INTO products(name,category,price,description,image,active) VALUES(?,?,?,?,?,?)", values)
    flash("تم حفظ المنتج.")
    return redirect(url_for("dashboard"))

@app.route("/admin/product/delete/<int:pid>", methods=["POST"])
@admin_required
def delete_product(pid):
    with db() as con:
        con.execute("DELETE FROM products WHERE id=?", (pid,))
    flash("تم حذف المنتج.")
    return redirect(url_for("dashboard"))

@app.route("/admin/order/status/<int:oid>", methods=["POST"])
@admin_required
def order_status(oid):
    with db() as con:
        con.execute("UPDATE orders SET status=? WHERE id=?", (request.form.get("status","قيد المتابعة"), oid))
    return redirect(url_for("dashboard"))

@app.route("/robots.txt")
def robots():
    body = f"""User-agent: *
Allow: /
Disallow: /admin
Disallow: /order
Sitemap: {SITE_URL}/sitemap.xml
"""
    return make_response(body, 200, {"Content-Type":"text/plain; charset=utf-8"})

@app.route("/sitemap.xml")
def sitemap():
    with db() as con:
        products = con.execute("SELECT id,created_at FROM products WHERE active=1").fetchall()
    urls = [f"<url><loc>{SITE_URL}/</loc></url>"]
    for p in products:
        urls.append(f"<url><loc>{SITE_URL}/product/{p['id']}</loc></url>")
    xml = '<?xml version="1.0" encoding="UTF-8"?>' + '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + ''.join(urls) + '</urlset>'
    return make_response(xml, 200, {"Content-Type":"application/xml; charset=utf-8"})

@app.route("/llms.txt")
def llms():
    text = f"""# {SITE_NAME}
> متجر عراقي للمفروشات والجلسات العربية والمنادر والمراتب والمخدات والأقمشة.
- الاسم: {SITE_NAME}
- الاسم الإنجليزي: Al-Rafidi Furniture
- واتساب: {WHATSAPP}
- التوصيل: جميع محافظات العراق
- الصفحة الرئيسية: {SITE_URL}/
- المنتجات: {SITE_URL}/
المعلومات المنشورة في صفحات المنتجات هي المرجع المعتمد للأسعار والتفاصيل. يرجى التواصل مع الشركة لتأكيد التوفر والسعر النهائي.
"""
    return make_response(text, 200, {"Content-Type":"text/plain; charset=utf-8"})

@app.route("/manifest.webmanifest")
def manifest():
    return jsonify({"name":"Al-Rafidi Furniture","short_name":"الرافدين","start_url":"/","display":"standalone",
                    "background_color":"#ffffff","theme_color":"#f36b16",
                    "icons":[{"src":"/static/icon.svg","sizes":"any","type":"image/svg+xml","purpose":"any maskable"}]})

@app.route("/service-worker.js")
def sw():
    response = make_response("const CACHE='rafidi-v1'; self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(['/','/static/style.css'])))); self.addEventListener('fetch',e=>{if(e.request.method==='GET')e.respondWith(caches.match(e.request).then(r=>r||fetch(e.request)));});")
    response.headers["Content-Type"] = "application/javascript"
    response.headers["Service-Worker-Allowed"] = "/"
    return response

@app.route("/health")
def health():
    return jsonify({"status":"ok"})

init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
