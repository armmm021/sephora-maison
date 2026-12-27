"""FastAPI backend for Sephora Maison de Beauté."""

import os
import smtplib
from email.message import EmailMessage
from pathlib import Path
from typing import Dict, List, Optional
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

app = FastAPI(title="Sephora Maison de Beauté API")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

PRODUCTS = [
    {"id": 0, "brand": "Saie", "name": "Glowy Super Gel", "category": "Makeup", "price": 28.0, "shade": "#E6C5B5", "shades": ["#E6C5B5", "#D4A38C", "#B87D64"], "desc": "Weightless water-based illuminator for an effortless glass-skin finish."},
    {"id": 1, "brand": "Ultra Violette", "name": "Supreme Screen SPF 50+", "category": "Skincare", "price": 36.0, "shade": "#E8D5B7", "shades": ["#E8D5B7", "#DEC39B"], "desc": "Invisible daily UV protection powered by bemotrizinol."},
    {"id": 2, "brand": "Charlotte Tilbury", "name": "Airbrush Setting Spray", "category": "Makeup", "price": 38.0, "shade": "#D9B8C0", "shades": ["#D9B8C0"], "desc": "Weightless 16-hour complexion lock with a soft-focus finish."},
    {"id": 3, "brand": "Carolina Herrera", "name": "Good Girl Eau de Parfum", "category": "Fragrance", "price": 132.0, "shade": "#2B2433", "shades": ["#2B2433", "#6B2D3E"], "desc": "Sensual tuberose, jasmine sambac, and roasted tonka bean."},
    {"id": 4, "brand": "K18 Biomimetic", "name": "Molecular Repair Mask", "category": "Hair", "price": 75.0, "shade": "#C8D6D8", "shades": ["#C8D6D8"], "desc": "Reverses hair damage at the molecular level in 4 minutes."},
    {"id": 5, "brand": "Glow Recipe", "name": "Watermelon Niacinamide Dew", "category": "Skincare", "price": 35.0, "shade": "#E8B7BE", "shades": ["#E8B7BE"], "desc": "Hyaluronic & niacinamide serum for instant luminosity."},
    {"id": 6, "brand": "NARS", "name": "Light Reflecting Foundation", "category": "Makeup", "price": 52.0, "shade": "#D4B89E", "shades": ["#F2DFCE", "#D4B89E", "#A67C5B", "#6E4B34"], "desc": "Skincare-infused foundation that blurs and illuminates."},
    {"id": 7, "brand": "Kérastase", "name": "Première Repairing Bath", "category": "Hair", "price": 42.0, "shade": "#D2C8B8", "shades": ["#D2C8B8"], "desc": "Decalcifying shampoo that restores strength and mirror shine."},
]

# In-memory bag & staff state
BAG: Dict[int, int] = {}
VIP_SUBSCRIBERS: List[str] = []
STAFF: List[dict] = [
    {"id": 1, "name": "Camille Laurent", "role": "Lead Beauty Advisor", "specialty": "Korean Skincare", "email": "camille@sephora-maison.com"},
    {"id": 2, "name": "Julien Moreau", "role": "Fragrance Specialist", "specialty": "Haute Parfumerie", "email": "julien@sephora-maison.com"},
]


class ProductCreate(BaseModel):
    brand: str
    name: str
    category: str
    price: float
    shade: str = "#D4AF7A"
    desc: str = ""


class StaffCreate(BaseModel):
    name: str
    role: str
    specialty: str = ""
    email: str = ""


class BagItemRequest(BaseModel):
    product_id: int
    delta: int = 1


class NewsletterRequest(BaseModel):
    email: str


@app.get("/api/products")
def list_products(category: Optional[str] = None, q: Optional[str] = None):
    items = PRODUCTS
    if category and category != "All":
        items = [p for p in items if p["category"].lower() == category.lower()]
    if q:
        ql = q.lower()
        items = [p for p in items if ql in p["name"].lower() or ql in p["brand"].lower()]
    return {"products": items}


@app.get("/api/bag")
def get_bag():
    items = []
    subtotal = 0.0
    for pid, qty in BAG.items():
        prod = next((p for p in PRODUCTS if p["id"] == pid), None)
        if prod and qty > 0:
            items.append({**prod, "qty": qty})
            subtotal += prod["price"] * qty
    return {"items": items, "count": sum(BAG.values()), "subtotal": round(subtotal, 2)}


@app.post("/api/bag")
def update_bag(req: BagItemRequest):
    prod = next((p for p in PRODUCTS if p["id"] == req.product_id), None)
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found")
    new_qty = BAG.get(req.product_id, 0) + req.delta
    if new_qty <= 0:
        BAG.pop(req.product_id, None)
    else:
        BAG[req.product_id] = new_qty
    return get_bag()


class CheckoutRequest(BaseModel):
    full_name: str
    email: str
    address: str
    city: str
    promo_code: Optional[str] = None


def send_confirmation_email(to_email: str, full_name: str, order_id: str, total: float, items: list) -> bool:
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_pass = os.getenv("SMTP_PASS")
    if not smtp_user or not smtp_pass:
        return False

    lines = [f"- {i['brand']} {i['name']} x{i['qty']} (${i['price'] * i['qty']:.2f})" for i in items]
    body = (
        f"Bonjour {full_name},\n\n"
        f"Thank you for shopping at SEPHORA Maison de Beauté.\n"
        f"Order ID: {order_id}\n\n"
        f"Items:\n" + "\n".join(lines) + f"\n\nTotal Paid (TEST): ${total:.2f}\n"
    )
    msg = EmailMessage()
    msg["Subject"] = f"SEPHORA Order Confirmation — {order_id}"
    msg["From"] = os.getenv("FROM_EMAIL", smtp_user)
    msg["To"] = to_email
    msg.set_content(body)

    with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
        server.starttls()
        server.login(smtp_user, smtp_pass)
        server.send_message(msg)
    return True


@app.post("/api/checkout")
def checkout(req: Optional[CheckoutRequest] = None):
    if not BAG:
        raise HTTPException(status_code=400, detail="Bag is empty")
    bag_data = get_bag()
    subtotal = bag_data["subtotal"]
    discount = round(subtotal * 0.20, 2) if (req and req.promo_code and req.promo_code.strip().upper() == "ENJOY20") else 0.0
    total = round(subtotal - discount, 2)
    items = bag_data["items"]
    order_id = "SPH-2027-8841"
    BAG.clear()

    email_sent = False
    if req and req.email:
        try:
            email_sent = send_confirmation_email(req.email, req.full_name, order_id, total, items)
        except Exception:
            email_sent = False

    return {
        "status": "confirmed",
        "order_id": order_id,
        "subtotal": subtotal,
        "discount": discount,
        "total": total,
        "items": items,
        "email_sent": email_sent,
        "message": "TEST Order confirmed. Thank you for shopping Sephora.",
    }


@app.post("/api/newsletter")
def subscribe(req: NewsletterRequest):
    if "@" not in req.email:
        raise HTTPException(status_code=400, detail="Invalid email")
    VIP_SUBSCRIBERS.append(req.email)
    return {"status": "subscribed", "code": "ENJOY20"}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def serve_home():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/products")
def create_product(req: ProductCreate):
    next_id = max((p["id"] for p in PRODUCTS), default=-1) + 1
    new_prod = {
        "id": next_id,
        "brand": req.brand,
        "name": req.name,
        "category": req.category,
        "price": req.price,
        "shade": req.shade,
        "shades": [req.shade],
        "desc": req.desc or f"Curated {req.category.lower()} formulation by {req.brand}.",
    }
    PRODUCTS.append(new_prod)
    return {"status": "created", "product": new_prod}


@app.delete("/api/products/{product_id}")
def delete_product(product_id: int):
    global PRODUCTS
    PRODUCTS = [p for p in PRODUCTS if p["id"] != product_id]
    BAG.pop(product_id, None)
    return {"status": "deleted"}


@app.get("/api/staff")
def list_staff():
    return {"staff": STAFF}


@app.post("/api/staff")
def create_staff(req: StaffCreate):
    next_id = max((s["id"] for s in STAFF), default=0) + 1
    member = {
        "id": next_id,
        "name": req.name,
        "role": req.role,
        "specialty": req.specialty,
        "email": req.email,
    }
    STAFF.append(member)
    return {"status": "created", "member": member}


@app.delete("/api/staff/{staff_id}")
def delete_staff(staff_id: int):
    global STAFF
    STAFF = [s for s in STAFF if s["id"] != staff_id]
    return {"status": "deleted"}


@app.get("/admin")
def serve_admin():
    return FileResponse(STATIC_DIR / "admin.html")


@app.get("/checkout")
def serve_checkout():
    return FileResponse(STATIC_DIR / "checkout.html")
