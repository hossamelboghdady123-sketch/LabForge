from sqlalchemy import (
    Column,
    String,
    DateTime,
    Integer,
    Text,
    ForeignKey,
    func
)
from app.database import Base


class Environment(Base):
    __tablename__ = "environments"

    id = Column(String(36), primary_key=True, index=True)
    name = Column(String(50), nullable=False)
    environment_type = Column(String(20), nullable=False)
    owner = Column(String(100), nullable=False)
    status = Column(String(30), nullable=False, default="requested")
    created_at = Column(DateTime(timezone=True), nullable=False)


class ProvisioningJob(Base):
    __tablename__ = "provisioning_jobs"

    id = Column(String(36), primary_key=True, index=True)

    environment_id = Column(
        String(36),
        ForeignKey("environments.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    status = Column(
        String(20),
        nullable=False,
        default="pending",
        index=True
    )

    attempts = Column(Integer, nullable=False, default=0)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    started_at = Column(DateTime(timezone=True), nullable=True)

    lease_expires_at = Column(
        DateTime(timezone=True),
        nullable=True
    )

    lease_owner = Column(
        String(36),
        nullable=True
    )

    finished_at = Column(DateTime(timezone=True), nullable=True)

    error_message = Column(Text, nullable=True)


class EnvironmentActivityLog(Base):
    __tablename__ = "environment_activity_logs"

    id = Column(String(36), primary_key=True, index=True)

    environment_id = Column(
        String(36),
        ForeignKey("environments.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    action = Column(String(50), nullable=False)
    status = Column(String(20), nullable=False, default="accepted")
    message = Column(Text, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True
    )
