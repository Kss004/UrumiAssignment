from sqlmodel import Session, select
from typing import List, Optional
from models import Store, StoreCreate
from datetime import datetime, timezone

class StoreService:
    def __init__(self, session: Session):
        self.session = session

    def create_store(self, store_create: StoreCreate, store_id: str, release_name: str, namespace: str) -> Store:
        db_store = Store(
            id=store_id,
            name=store_create.name,
            type=store_create.type,
            release_name=release_name,
            namespace=namespace,
            status="Provisioning",
            created_at=datetime.now(timezone.utc)
        )
        self.session.add(db_store)
        self.session.commit()
        self.session.refresh(db_store)
        return db_store

    def get_store(self, store_id: str) -> Optional[Store]:
        return self.session.get(Store, store_id)

    def get_all_stores(self) -> List[Store]:
        statement = select(Store)
        return self.session.exec(statement).all()

    def update_store_status(self, store_id: str, status: str, url: Optional[str] = None, error: Optional[str] = None):
        store = self.get_store(store_id)
        if store:
            store.status = status
            if url:
                store.url = url
            if error:
                store.error_message = error
            self.session.add(store)
            self.session.commit()
            self.session.refresh(store)
        return store

    def delete_store(self, store_id: str):
        store = self.get_store(store_id)
        if store:
            self.session.delete(store)
            self.session.commit()
