"""
Patch Management Agent - point d'entree conforme a AGENT_INTEGRATION_CONTRACT v1.0.

Routes obligatoires : /health, /tenant/activate, /tenant/deactivate,
/tenant/{tenant_id}/status, /config-schema. Toute reponse (succes ET erreur)
respecte l'enveloppe {status, data, error}.

Lancement local :
    pip install -r requirements.txt
    uvicorn main:app --port 8080
"""
import json
import logging
import os
import sqlite3
import time
from contextlib import contextmanager

import httpx
from fastapi import FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

# --- Configuration (jamais de secret en dur : variables d'environnement) ---
NOYAU_URL = os.getenv("NOYAU_URL", "http://localhost:8000")
DATA_DIR = os.getenv("DATA_DIR", "./data")
DB_PATH = os.path.join(DATA_DIR, "agent.db")

app = FastAPI(title="Patch Management Agent")
demarre_le = time.time()
log = logging.getLogger("patch-agent")


# --- Enveloppe standard : meme les erreurs doivent la respecter ---
def ok(data: dict | None = None) -> dict:
    return {"status": "ok", "data": data or {}, "error": None}


def err(message: str, code: int) -> JSONResponse:
    return JSONResponse(
        status_code=code,
        content={"status": "error", "data": None, "error": message},
    )


@app.exception_handler(StarletteHTTPException)
async def http_error(_: Request, exc: StarletteHTTPException):
    return err(str(exc.detail), exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    return err("Requete invalide", 422)


@app.exception_handler(Exception)
async def unhandled_error(_: Request, exc: Exception):
    log.exception("Erreur interne")  # pas de donnees sensibles dans les logs
    return err("Erreur interne", 500)


# --- Stockage SQLite : TOUTE table porte une colonne tenant_id ---
@contextmanager
def db():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with db() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS tenants (
                   tenant_id TEXT PRIMARY KEY,
                   api_key TEXT,
                   config_json TEXT NOT NULL,
                   activated_at REAL NOT NULL)"""
        )
        # Exemple de table metier : a remplacer/etendre (inventaire, plans, rapports...)
        c.execute(
            """CREATE TABLE IF NOT EXISTS events (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   tenant_id TEXT NOT NULL,
                   ts REAL NOT NULL,
                   event_type TEXT NOT NULL,
                   severity TEXT NOT NULL,
                   data_json TEXT)"""
        )
        c.execute("CREATE INDEX IF NOT EXISTS idx_events_tenant ON events(tenant_id)")


# Toutes les tables qui contiennent des donnees d'un tenant (pour la purge).
TENANT_TABLES = ["events", "tenants"]

init_db()


def require_tenant(x_tenant_id: str | None) -> str:
    if not x_tenant_id:
        raise StarletteHTTPException(400, "X-Tenant-Id manquant")
    return x_tenant_id


# --- Les 5 endpoints obligatoires ---
@app.get("/health")
def health():
    return ok({"uptime_seconds": int(time.time() - demarre_le)})


@app.post("/tenant/activate")
def activate(
    body: dict,
    authorization: str | None = Header(None),
    x_tenant_id: str | None = Header(None, alias="X-Tenant-Id"),
):
    tenant_id = require_tenant(x_tenant_id)
    api_key = None
    if authorization and authorization.lower().startswith("bearer "):
        api_key = authorization[7:]
    config = body.get("config", {}) or {}
    with db() as c:
        c.execute(
            "INSERT OR REPLACE INTO tenants(tenant_id, api_key, config_json, activated_at)"
            " VALUES (?, ?, ?, ?)",
            (tenant_id, api_key, json.dumps(config), time.time()),
        )
    return ok({"activated": True})


@app.post("/tenant/deactivate")
def deactivate(x_tenant_id: str | None = Header(None, alias="X-Tenant-Id")):
    tenant_id = require_tenant(x_tenant_id)
    with db() as c:
        for table in TENANT_TABLES:
            c.execute(f"DELETE FROM {table} WHERE tenant_id = ?", (tenant_id,))
    # TODO: purger aussi tout fichier/rapport/checkpoint du tenant (hors SQLite)
    return ok({"deactivated": True, "data_purged": True})


@app.get("/tenant/{tenant_id}/status")
def tenant_status(
    tenant_id: str,
    x_tenant_id: str | None = Header(None, alias="X-Tenant-Id"),
):
    if require_tenant(x_tenant_id) != tenant_id:
        raise StarletteHTTPException(403, "Tenant non autorise")
    with db() as c:
        row = c.execute(
            "SELECT activated_at FROM tenants WHERE tenant_id = ?", (tenant_id,)
        ).fetchone()
        if not row:
            raise StarletteHTTPException(404, "Tenant non active")
        n_events = c.execute(
            "SELECT COUNT(*) FROM events WHERE tenant_id = ?", (tenant_id,)
        ).fetchone()[0]
    return ok({"state": "running", "events_count": n_events})


@app.get("/config-schema")
def config_schema():
    # A adapter aux vrais parametres du workflow de patching.
    return ok(
        {
            "type": "object",
            "properties": {
                "min_severity": {
                    "type": "string",
                    "enum": ["low", "medium", "high", "critical"],
                    "default": "high",
                    "description": "Severite minimale pour proposer un patch",
                },
                "canary_first": {
                    "type": "boolean",
                    "default": True,
                    "description": "Deployer d'abord sur la machine canary",
                },
            },
        }
    )


# Optionnel : produces/consumes sont vides, donc le noyau n'appellera jamais cette route.
@app.post("/exchange/notify")
def exchange_notify(body: dict):
    return ok({"processed": False})


# --- Alertes vers le noyau (webhook, contrat section 5) ---
async def send_alert(tenant_id: str, event_type: str, severity: str, data: dict) -> None:
    """severity: info | low | medium | high | critical"""
    with db() as c:
        row = c.execute(
            "SELECT api_key FROM tenants WHERE tenant_id = ?", (tenant_id,)
        ).fetchone()
        if not row:
            return
        api_key = row["api_key"]
        c.execute(
            "INSERT INTO events(tenant_id, ts, event_type, severity, data_json)"
            " VALUES (?, ?, ?, ?, ?)",
            (tenant_id, time.time(), event_type, severity, json.dumps(data)),
        )
    if not api_key:
        # The event is kept locally; there is no key to authenticate a callback yet.
        log.warning("Alerte stockee mais non envoyee au noyau (tenant=%s): aucune cle API", tenant_id)
        return
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            await client.post(
                f"{NOYAU_URL}/webhooks/agent-events",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "X-Tenant-Id": tenant_id,
                },
                json={"event_type": event_type, "severity": severity, "data": data},
            )
    except httpx.HTTPError:
        log.warning("Alerte non envoyee au noyau (tenant=%s)", tenant_id)
