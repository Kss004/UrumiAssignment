from typing import Optional
from sqlmodel import Field, SQLModel
from datetime import datetime, timezone

class StoreBase(SQLModel):
    name: str
    type: str = "medusa"

class Store(StoreBase, table=True):
    id: Optional[str] = Field(default=None, primary_key=True)
    release_name: str
    namespace: str
    status: str = "Provisioning" # Provisioning, Ready, Failed
    url: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    error_message: Optional[str] = None

class StoreCreate(StoreBase):
    pass

class StoreRead(StoreBase):
    id: str
    status: str
    url: Optional[str]
    created_at: datetime
    error_message: Optional[str]

class ActivityLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    store_id: Optional[str] = None
    store_name: Optional[str] = None
    action: str  # create, delete, status_change, error
    detail: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ActivityLogRead(SQLModel):
    id: int
    store_id: Optional[str]
    store_name: Optional[str]
    action: str
    detail: str
    timestamp: datetime
