from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, Enum
from sqlalchemy.orm import relationship
from datetime import datetime
import enum
from database import Base

class FileType(enum.Enum):
    PDF = "pdf"
    TXT = "txt"
    DOCX = "docx"

class TaskStatus(enum.Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"

class FileUpload(Base):
    __tablename__ = "file_uploads"
    
    id = Column(Integer, primary_key=True, index=True)
    upload_date = Column(DateTime, default=datetime.utcnow)
    
    # CV file information
    cv_filename = Column(String, nullable=False)
    cv_file_path = Column(String, nullable=False)
    cv_file_type = Column(Enum(FileType), nullable=False)
    cv_file_size = Column(Integer, nullable=False)
    
    # Project file information
    project_filename = Column(String, nullable=False)
    project_file_path = Column(String, nullable=False)
    project_file_type = Column(Enum(FileType), nullable=False)
    project_file_size = Column(Integer, nullable=False)
    
    # Relationships
    tasks = relationship("Task", back_populates="file_upload")

class Task(Base):
    __tablename__ = "tasks"
    
    id = Column(Integer, primary_key=True, index=True)
    file_upload_id = Column(Integer, ForeignKey("file_uploads.id"), nullable=False)
    status = Column(Enum(TaskStatus), default=TaskStatus.QUEUED)
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    result = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    
    # Relationship with file upload
    file_upload = relationship("FileUpload", back_populates="tasks")