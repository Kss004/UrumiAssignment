from fastapi import FastAPI, HTTPException, BackgroundTasks, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from typing import List
from sqlmodel import Session, select
import asyncio
import os
import uuid
import json
import threading
import logging
from datetime import datetime, timezone

from database import create_db_and_tables, get_session
from models import Store, StoreCreate, StoreRead, ActivityLog, ActivityLogRead
from services.store_service import StoreService
from services.k8s_service import K8sService

# --- Structured Logging ---
class JSONFormatter(logging.Formatter):
    def format(self, record):
        log_entry = {
            "timestamp": self.formatTime(record),
            "level": record.levelname,
            "message": record.getMessage(),
            "module": record.module,
        }
        if hasattr(record, "store_id"):
            log_entry["store_id"] = record.store_id
        return json.dumps(log_entry)

logger = logging.getLogger("orchestrator")
handler = logging.StreamHandler()
handler.setFormatter(JSONFormatter())
logger.addHandler(handler)
logger.setLevel(logging.INFO)

# --- Configuration ---
MOCK_MODE = os.getenv("MOCK_MODE", "false").lower() == "true"
MAX_STORES = int(os.getenv("MAX_STORES", "10"))
MAX_CONCURRENT_PROVISIONS = int(os.getenv("MAX_CONCURRENT_PROVISIONS", "10"))

k8s_service = K8sService(mock_mode=MOCK_MODE)
provision_semaphore = threading.Semaphore(MAX_CONCURRENT_PROVISIONS)

# --- Rate Limiting ---
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

limiter = Limiter(key_func=get_remote_address, enabled=os.getenv("TEST_MODE") != "true")

# --- Activity Logging Helper ---
def log_activity(session: Session, store_id: str | None, store_name: str | None, action: str, detail: str):
    entry = ActivityLog(store_id=store_id, store_name=store_name, action=action, detail=detail)
    session.add(entry)
    session.commit()

# --- App Lifecycle ---
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    if os.getenv("TEST_MODE") != "true":
        asyncio.create_task(monitor_stores())
    yield

app = FastAPI(title="Kubernetes Store Orchestrator", lifespan=lifespan)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Background Monitor ---
async def monitor_stores():
    """Background loop to check store status"""
    while True:
        try:
            from database import engine
            with Session(engine) as session:
                store_service = StoreService(session)
                stores = store_service.get_all_stores()

                for store in stores:
                    if store.status == "Provisioning":
                        created_at = store.created_at.replace(tzinfo=timezone.utc) if store.created_at.tzinfo is None else store.created_at
                        elapsed = (datetime.now(timezone.utc) - created_at).total_seconds()
                        if elapsed > 600:
                            logger.warning(f"Store {store.name} timed out after {elapsed:.0f}s", extra={"store_id": store.id})
                            store_service.update_store_status(store.id, "Failed", error="Provisioning timed out after 10 minutes")
                            log_activity(session, store.id, store.name, "error", f"Provisioning timed out after {elapsed:.0f}s")
                            continue

                        new_status = await asyncio.to_thread(
                            k8s_service.check_status, store.namespace, store.release_name
                        )
                        if new_status != store.status:
                            old_status = store.status
                            logger.info(f"Store {store.name} status: {old_status} -> {new_status}", extra={"store_id": store.id})
                            store_service.update_store_status(store.id, new_status)
                            log_activity(session, store.id, store.name, "status_change", f"Status changed: {old_status} -> {new_status}")
        except Exception as e:
            logger.error(f"Monitor error: {e}")

        await asyncio.sleep(10)

# --- Background Tasks ---
def provision_task(store_id: str, store_name: str, release_name: str, namespace: str, domain: str, env: str = "local"):
    """Background task to run helm install with concurrency control"""
    acquired = provision_semaphore.acquire(timeout=300)
    if not acquired:
        logger.error(f"Provisioning queue timeout for {store_id}", extra={"store_id": store_id})
        from database import engine
        with Session(engine) as session:
            store_service = StoreService(session)
            store_service.update_store_status(store_id, "Failed", error="Provisioning queue full — try again later")
            log_activity(session, store_id, store_name, "error", "Provisioning queue timeout — could not acquire slot")
        return
    try:
        k8s_service.provision_store(release_name, namespace, domain, env)
    except Exception as e:
        logger.error(f"Provisioning failed for {store_id}: {e}", extra={"store_id": store_id})
        from database import engine
        with Session(engine) as session:
            store_service = StoreService(session)
            store_service.update_store_status(store_id, "Failed", error=str(e))
            log_activity(session, store_id, store_name, "error", f"Provisioning failed: {e}")
    finally:
        provision_semaphore.release()

def delete_task(store_id: str, store_name: str, release_name: str, namespace: str):
    try:
        k8s_service.delete_store(release_name, namespace)
        from database import engine
        with Session(engine) as session:
            store_service = StoreService(session)
            store_service.delete_store(store_id)
            log_activity(session, store_id, store_name, "delete", f"Store '{store_name}' deleted successfully")
        logger.info(f"Store {store_name} deleted", extra={"store_id": store_id})
    except Exception as e:
        logger.error(f"Deletion failed for {store_id}: {e}", extra={"store_id": store_id})
        from database import engine
        with Session(engine) as session:
            log_activity(session, store_id, store_name, "error", f"Deletion failed: {e}")

# --- API Endpoints ---
@app.post("/stores", response_model=StoreRead)
@limiter.limit("5/minute")
def create_store(request: Request, store: StoreCreate, background_tasks: BackgroundTasks, session: Session = Depends(get_session)):
    store_service = StoreService(session)

    # Max stores check
    total_stores = len(store_service.get_all_stores())
    if total_stores >= MAX_STORES:
        raise HTTPException(status_code=429, detail=f"Maximum store limit ({MAX_STORES}) reached")

    # Idempotency check
    existing_store = session.exec(select(Store).where(Store.name == store.name)).first()
    if existing_store:
        return existing_store

    store_id = str(uuid.uuid4())[:8]
    release_name = f"store-{store_id}"
    namespace = f"store-{store_id}"

    safe_name = "".join(c for c in store.name if c.isalnum() or c == "-").lower()
    domain = f"{safe_name}-{store_id}.127.0.0.1.nip.io"

    new_store = store_service.create_store(store, store_id, release_name, namespace)
    new_store.url = f"http://{domain}"
    session.add(new_store)
    session.commit()

    log_activity(session, store_id, store.name, "create", f"Store '{store.name}' creation started")
    logger.info(f"Store '{store.name}' creation started", extra={"store_id": store_id})

    env = os.getenv("APP_ENV", "local")
    background_tasks.add_task(provision_task, store_id, store.name, release_name, namespace, domain, env)

    return new_store

@app.get("/stores", response_model=List[StoreRead])
def list_stores(session: Session = Depends(get_session)):
    store_service = StoreService(session)
    return store_service.get_all_stores()

@app.delete("/stores/{store_id}")
@limiter.limit("10/minute")
def delete_store(request: Request, store_id: str, background_tasks: BackgroundTasks, session: Session = Depends(get_session)):
    store_service = StoreService(session)
    store = store_service.get_store(store_id)
    if not store:
        raise HTTPException(status_code=404, detail="Store not found")

    store_name = store.name
    log_activity(session, store_id, store_name, "delete", f"Store '{store_name}' deletion initiated")
    logger.info(f"Store '{store_name}' deletion initiated", extra={"store_id": store_id})

    background_tasks.add_task(delete_task, store_id, store_name, store.release_name, store.namespace)

    return {"status": "Deletion started"}

# --- Activity Log ---
@app.get("/activity", response_model=List[ActivityLogRead])
def get_activity(limit: int = 50, session: Session = Depends(get_session)):
    statement = select(ActivityLog).order_by(ActivityLog.timestamp.desc()).limit(limit)
    return session.exec(statement).all()

# --- Metrics ---
@app.get("/metrics")
def get_metrics(session: Session = Depends(get_session)):
    store_service = StoreService(session)
    stores = store_service.get_all_stores()
    return {
        "total_stores": len(stores),
        "max_stores": MAX_STORES,
        "provisioning": len([s for s in stores if s.status == "Provisioning"]),
        "ready": len([s for s in stores if s.status == "Ready"]),
        "failed": len([s for s in stores if s.status == "Failed"]),
        "max_concurrent_provisions": MAX_CONCURRENT_PROVISIONS,
    }

# --- Helm History / Rollback ---
@app.get("/stores/{store_id}/history")
def get_store_history(store_id: str, session: Session = Depends(get_session)):
    store_service = StoreService(session)
    store = store_service.get_store(store_id)
    if not store:
        raise HTTPException(status_code=404, detail="Store not found")
    history = k8s_service.get_helm_history(store.release_name, store.namespace)
    return json.loads(history) if history else []

@app.post("/stores/{store_id}/rollback")
def rollback_store(store_id: str, revision: int, session: Session = Depends(get_session)):
    store_service = StoreService(session)
    store = store_service.get_store(store_id)
    if not store:
        raise HTTPException(status_code=404, detail="Store not found")
    k8s_service.rollback_store(store.release_name, store.namespace, revision)
    from database import engine
    with Session(engine) as sess:
        log_activity(sess, store_id, store.name, "rollback", f"Rolled back to revision {revision}")
    return {"status": "Rollback initiated", "revision": revision}
