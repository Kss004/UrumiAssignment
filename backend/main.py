from fastapi import FastAPI, HTTPException, BackgroundTasks, Depends
from fastapi.middleware.cors import CORSMiddleware
from typing import List
from sqlmodel import Session, select
import asyncio
import os
import uuid
from datetime import datetime, timezone

from database import create_db_and_tables, get_session
from models import Store, StoreCreate, StoreRead
from services.store_service import StoreService
from services.k8s_service import K8sService

MOCK_MODE = os.getenv("MOCK_MODE", "false").lower() == "true"
k8s_service = K8sService(mock_mode=MOCK_MODE)

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    # Start the background monitor only if not testing
    if os.getenv("TEST_MODE") != "true":
        asyncio.create_task(monitor_stores())
    yield

app = FastAPI(title="Kubernetes Store Orchestrator", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

async def monitor_stores():
    """Background loop to check store status"""
    while True:
        try:
            # We create a new session for each iteration to avoid stale data
            # Manually creating session since we are outside request context
            from database import engine
            with Session(engine) as session:
                store_service = StoreService(session)
                stores = store_service.get_all_stores()
                
                for store in stores:
                    if store.status == "Provisioning":
                        # Timeout check (10 minutes, matching helm --timeout)
                        # SQLite strips timezone info, so re-attach UTC before comparing
                        created_at = store.created_at.replace(tzinfo=timezone.utc) if store.created_at.tzinfo is None else store.created_at
                        elapsed = (datetime.now(timezone.utc) - created_at).total_seconds()
                        if elapsed > 600:
                             print(f"Store {store.name} timed out after {elapsed}s")
                             store_service.update_store_status(store.id, "Failed", error="Provisioning Timed Out")
                             continue

                        # Check K8s status (run in thread to avoid blocking event loop)
                        new_status = await asyncio.to_thread(
                            k8s_service.check_status, store.namespace, store.release_name
                        )
                        if new_status != store.status:
                            print(f"Store {store.name} status changed: {store.status} -> {new_status}")
                            store_service.update_store_status(store.id, new_status)
        except Exception as e:
            print(f"Monitor error: {e}")
        
        await asyncio.sleep(10) # Check every 10 seconds

def provision_task(store_id: str, release_name: str, namespace: str, domain: str, env: str = "local"):
    """Async task to run helm install"""
    try:
        # In a real app we might want to update status to "Installing" here
        k8s_service.provision_store(release_name, namespace, domain, env)
    except Exception as e:
        print(f"Provisioning failed for {store_id}: {e}")
        # Need to update DB to Failed
        from database import engine
        with Session(engine) as session:
             store_service = StoreService(session)
             store_service.update_store_status(store_id, "Failed", error=str(e))

def delete_task(store_id: str, release_name: str, namespace: str):
    try:
        k8s_service.delete_store(release_name, namespace)
        # Finally delete from DB
        from database import engine
        with Session(engine) as session:
             store_service = StoreService(session)
             store_service.delete_store(store_id)
    except Exception as e:
        print(f"Deletion failed for {store_id}: {e}")

@app.post("/stores", response_model=StoreRead)
def create_store(store: StoreCreate, background_tasks: BackgroundTasks, session: Session = Depends(get_session)):
    store_service = StoreService(session)
    # Idempotency check
    existing_store = session.exec(select(Store).where(Store.name == store.name)).first()
    if existing_store:
        # If it exists, return it (or throw error depending on spec)
        # The spec says: "Return the existing store, or Fail with a clear 'already exists' error"
        return existing_store

    store_id = str(uuid.uuid4())[:8]
    release_name = f"store-{store_id}"
    namespace = f"store-{store_id}"
    
    # Generate domain logic
    safe_name = "".join(c for c in store.name if c.isalnum() or c == "-").lower()
    domain = f"{safe_name}-{store_id}.127.0.0.1.nip.io"
    
    new_store = store_service.create_store(store, store_id, release_name, namespace)
    new_store.url = f"http://{domain}" # Optimistically set URL
    session.add(new_store)
    session.commit()

    # Determine environment, default to local
    env = os.getenv("APP_ENV", "local")
    background_tasks.add_task(provision_task, store_id, release_name, namespace, domain, env)
    
    return new_store

@app.get("/stores", response_model=List[StoreRead])
def list_stores(session: Session = Depends(get_session)):
    store_service = StoreService(session)
    return store_service.get_all_stores()

@app.delete("/stores/{store_id}")
def delete_store(store_id: str, background_tasks: BackgroundTasks, session: Session = Depends(get_session)):
    store_service = StoreService(session)
    store = store_service.get_store(store_id)
    if not store:
        raise HTTPException(status_code=404, detail="Store not found")
    
    # Mark as deleting? For now just trigger background delete
    # We could update status to "Deleting" but for now let's keep it simple
    background_tasks.add_task(delete_task, store_id, store.release_name, store.namespace)
    
    return {"status": "Deletion started"}
