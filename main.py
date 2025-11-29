# main.py – Versión FINAL con persistencia SQLite y QR CODE

import os
import re
import hashlib
from datetime import datetime
from typing import Optional, List, Dict, Any

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

# IMPORTACIONES NECESARIAS PARA BASE DE DATOS Y JSON
import sqlite3
import json 
import qrcode
from collections import defaultdict


# ============================================================
#   CONFIGURACIÓN GENERAL
# ============================================================

app = FastAPI()

# Carpetas estáticas
os.makedirs("static/qrcodes", exist_ok=True)
templates = Jinja2Templates(directory="templates")

# Configuraciones de Base de Datos
DATABASE = "ordenes.db"

# Montar estáticos
app.mount("/static", StaticFiles(directory="static"), name="static")


# ============================================================
#   FUNCIONES AUXILIARES Y DB
# ============================================================

def get_db_connection():
    """Establece y devuelve una conexión a la base de datos."""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row  # Permite acceder a las columnas por nombre
    return conn

def init_db():
    """Inicializa la base de datos y crea la tabla si no existe."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ordenes (
            numero_orden TEXT PRIMARY KEY,
            cliente TEXT,
            localidad TEXT,
            id_pedido TEXT,
            monto_total REAL,
            mail TEXT,
            fecha_alta TEXT,
            fecha_promesa TEXT,
            productos_json TEXT,  -- Almacena los productos
            raw_data_json TEXT,   -- Almacena el JSON completo recibido
            received_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

# Llamar a la inicialización al comienzo de la aplicación
init_db()

def guardar_orden_en_db(data: Dict[str, Any]):
    """Procesa el JSON de la orden y lo guarda en la base de datos."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Extracción de campos clave (simplificada, adaptada a tu lógica de api_order)
    numero_orden = extraer_numero_orden_from_log(data)
    cliente = (data.get("nombre") or "") + (" " + data.get("apellido") if data.get("apellido") else "")
    localidad = data.get("localidad") or data.get("direccion", {}).get("localidad") or ""
    id_pedido = data.get("informacion_interna", {}).get("order_id") or data.get("order_id") or data.get("id")
    monto_total = data.get("monto") or data.get("monto_total") or data.get("total")
    mail = data.get("email") or data.get("mail") or ""
    fecha_alta = data.get("fecha_alta") or data.get("created_at")
    fecha_promesa = data.get("ultimo_envio", {}).get("envio_fechas", {}).get("fecha_promesa_entrega")
    productos_raw = (data.get("pedido_productos") or data.get("items") or data.get("productos") or data.get("products") or [])
    
    # Almacenamiento
    raw_data_json = json.dumps(data)
    productos_json = json.dumps(productos_raw)
    
    if not numero_orden:
        # Si no hay número de orden, no podemos usarlo como clave primaria, 
        # así que descartamos o usamos otro mecanismo (aquí se descarta para simplificar)
        print("Advertencia: Orden recibida sin número de orden válido. Descartada.")
        return

    # Usamos INSERT OR REPLACE para actualizar si ya existe la orden
    cursor.execute("""
        INSERT OR REPLACE INTO ordenes 
        (numero_orden, cliente, localidad, id_pedido, monto_total, mail, fecha_alta, fecha_promesa, productos_json, raw_data_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (numero_orden, cliente, localidad, id_pedido, monto_total, mail, fecha_alta, fecha_promesa, productos_json, raw_data_json))
    
    conn.commit()
    conn.close()


def extraer_numero_orden_from_log(data: dict) -> Optional[str]:
    """Extrae id_externo o cualquier secuencia >=4 dígitos."""
    # ... (Tu función original sin cambios)
    val = (
        data.get("id_externo")
        or data.get("idExtern")
        or data.get("idExternal")
    )

    if not val:
        info_int = data.get("informacion_interna", {})
        val = info_int.get("order_id") or val

    if val is None:
        text = str(data)
        m = re.compile(r"(\d{4,})").search(text)
        return m.group(1) if m else None

    s = str(val)
    m = re.compile(r"(\d{4,})").search(s)
    return m.group(1) if m else None


# ============================================================
#   GENERACIÓN DE CÓDIGO QR
# ============================================================

def guardar_qr_email(content: str, filename: str) -> str:
    """
    Genera un código QR que contiene el email.
    Guarda el PNG dentro de static/qrcodes/
    Devuelve la ruta pública.
    """
    # ... (Tu función original sin cambios)
    folder = "static/qrcodes"
    os.makedirs(folder, exist_ok=True)

    filepath_no_ext = os.path.join(folder, filename)
    fullpath = filepath_no_ext + ".png"

    if not os.path.exists(fullpath):
        qr = qrcode.QRCode(
            version=1, 
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        
        qr.add_data(content)
        qr.make(fit=True)

        img = qr.make_image(fill_color="black", back_color="white")
        img.save(fullpath)

    return f"/static/qrcodes/{filename}.png"


# ============================================================
#   ENDPOINTS
# ============================================================

@app.post("/webhook")
async def webhook_receiver(request: Request):
    """
    Recibe el JSON del webhook y GUARDA la orden en la BD.
    Ya no usa ALL_LOGS ni ORDERS_INDEX.
    """
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="JSON inválido")

    numero_orden = extraer_numero_orden_from_log(data)

    if not numero_orden:
        # Si no se puede identificar la orden, se acepta y se descarta el guardado (pero responde 200)
        return {"status": "ok", "message": "Orden sin número válido, ignorada."}

    try:
        # Llamamos a la función de guardado
        guardar_orden_en_db(data) 
    except Exception as e:
        print(f"Error al guardar orden {numero_orden} en DB: {e}")
        # Es crucial responder 200 OK para que el servicio de webhook no reintente agresivamente.
        # Pero si falla, logueamos el error.
        # Si quieres que reintente, usa 500, pero es arriesgado.
        return {"status": "error_db", "numero_orden": numero_orden}, 200 # Respondemos 200 para no causar bucle

    # Generar QR (opcionalmente, puedes hacerlo aquí o solo en /api/order)
    mail = data.get("email") or data.get("mail") or data.get("Email")
    qr_text = mail if mail else None
    qr_path = None

    if qr_text:
        filename = numero_orden or hashlib.md5(mail.encode()).hexdigest()
        qr_path = guardar_qr_email(qr_text, filename)

    return {
        "status": "recibido y guardado",
        "numero_orden": numero_orden,
        "qr_path": qr_path
    }


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/api/logs")
async def api_logs():
    """Devuelve últimos logs (órdenes) de la base de datos."""
    conn = get_db_connection()
    
    # Seleccionamos las 50 órdenes más recientes
    rows = conn.execute("SELECT numero_orden, cliente, mail, id_pedido, received_at FROM ordenes ORDER BY received_at DESC LIMIT 50").fetchall()
    conn.close()

    items = []
    for row in rows:
        items.append({
            "received_at": row["received_at"],
            "numero_orden": row["numero_orden"],
            "cliente": row["cliente"],
            "id_pedido": row["id_pedido"],
            "mail": row["mail"],
        })

    return {"items": items}


@app.get("/api/order/{numero}")
async def api_order(numero: str):
    """Devuelve datos completos de la orden desde la base de datos."""
    conn = get_db_connection()
    row = conn.execute("SELECT * FROM ordenes WHERE numero_orden = ?", (numero,)).fetchone()
    conn.close()

    if not row:
        raise HTTPException(status_code=404, detail="Orden no encontrada")

    # Reconstruir los datos desde la fila de la DB
    data = dict(row)
    
    # Procesar productos (que están guardados como JSON)
    productos_raw = json.loads(data.get('productos_json', '[]'))
    
    # Usar la lógica de tu código para agrupar productos por SKU
    productos = []
    sku_map = defaultdict(list)

    for p in productos_raw:
        prod = p.get("producto") if isinstance(p, dict) and p.get("producto") else p
        if not isinstance(prod, dict):
            continue

        sku = str(prod.get("sku") or prod.get("SKU") or prod.get("id") or "")
        nombre = prod.get("nombre") or prod.get("name") or prod.get("titulo") or ""

        sku_map[sku].append(nombre)

    for sku, names in sku_map.items():
        productos.append({
            "sku": sku,
            "nombre": " / ".join(sorted(set(filter(None, names))))
        })

    # Generar QR
    qr_text = data["mail"] if data.get("mail") else None
    qr_path = None

    if qr_text:
        # Usamos el número de orden como nombre de archivo
        qr_path = guardar_qr_email(qr_text, numero)
    
    return {
        "numero_orden": data["numero_orden"],
        "cliente": data["cliente"],
        "localidad": data["localidad"],
        "id_pedido": data["id_pedido"],
        "monto_total": data["monto_total"],
        "fecha_alta": data["fecha_alta"],
        "fecha_promesa": data["fecha_promesa"],
        "mail": data["mail"],
        "qr_content": qr_text,
        "barcode_path": qr_path, 
        "productos": productos
    }