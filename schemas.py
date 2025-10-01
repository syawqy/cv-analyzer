from pydantic import BaseModel
from datetime import datetime
from typing import Optional, Union
from models import FileType, TaskStatus

class FileUploadResponse(BaseModel):
    id: int
    upload_date: datetime
    cv_filename: str
    cv_file_path: str
    cv_file_type: FileType
    cv_file_size: int
    project_filename: str
    project_file_path: str
    project_file_type: FileType
    project_file_size: int
    
    class Config:
        from_attributes = True

class TaskCreateRequest(BaseModel):
    file_upload_id: int

class DetailedTaskResult(BaseModel):
    cv_match_rate: float
    cv_feedback: str
    project_score: float
    project_feedback: str
    overall_summary: str

class TaskResponse(BaseModel):
    id: int
    file_upload_id: int
    status: TaskStatus
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result: Optional[Union[DetailedTaskResult, str]] = None
    error_message: Optional[str] = None
    
    class Config:
        from_attributes = True