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
