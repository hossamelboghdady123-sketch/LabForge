from sqlalchemy import Column, String, DateTime
from app.database import Base


class Environment(Base):
    __tablename__ = "environments"

    id = Column(String(36), primary_key=True, index=True)
    name = Column(String(50), nullable=False)
    environment_type = Column(String(20), nullable=False)
    owner = Column(String(100), nullable=False)
    status = Column(String(30), nullable=False, default="requested")
    created_at = Column(DateTime(timezone=True), nullable=False)
