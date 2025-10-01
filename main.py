from fastapi import FastAPI, File, UploadFile, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
import os
import shutil
from datetime import datetime
from typing import List
from contextlib import asynccontextmanager

from database import get_db, create_tables
from models import FileUpload, Task, FileType, TaskStatus
from schemas import (
    FileUploadResponse, 
    TaskCreateRequest, 
    TaskResponse,
    DetailedTaskResult
)
from config import DATABASE_URL, UPLOAD_DIR

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    create_tables()
    yield
    # Shutdown (if needed)

app = FastAPI(title="CV Analyzer API", version="1.0.0", lifespan=lifespan)

# Allowed file extensions
ALLOWED_EXTENSIONS = {".pdf", ".txt", ".docx"}

def get_file_type(filename: str) -> FileType:
    """Determine file type from filename extension."""
    ext = os.path.splitext(filename)[1].lower()
    if ext == ".pdf":
        return FileType.PDF
    elif ext == ".txt":
        return FileType.TXT
    elif ext == ".docx":
        return FileType.DOCX
    else:
        raise ValueError(f"Unsupported file type: {ext}")

@app.post("/upload", response_model=FileUploadResponse)
async def upload_files(
    cv_file: UploadFile = File(..., description="CV file (PDF, TXT, DOCX)"),
    project_file: UploadFile = File(..., description="Project report/portfolio file (PDF, TXT, DOCX)"),
    db: Session = Depends(get_db)
):
    """Upload both CV and project report files (both required)."""
    
    files_to_process = [
        ("cv", cv_file),
        ("project", project_file)
    ]
    
    # Validate both files
    for file_type, file in files_to_process:
        file_ext = os.path.splitext(file.filename)[1].lower()
        if file_ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"{file_type.upper()} file type {file_ext} not allowed. Supported types: {', '.join(ALLOWED_EXTENSIONS)}"
            )
    
    try:
        # Process both files and prepare data
        file_data = {}
        file_paths = []
        
        for file_type, file in files_to_process:
            # Generate unique filename
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{timestamp}_{file_type}_{file.filename}"
            file_path = os.path.join(UPLOAD_DIR, filename)
            file_paths.append(file_path)
            
            # Save file to disk
            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)
            
            # Get file size and type
            file_size = os.path.getsize(file_path)
            file_type_enum = get_file_type(file.filename)
            
            # Store file data
            file_data[file_type] = {
                'filename': file.filename,
                'file_path': file_path,
                'file_type': file_type_enum,
                'file_size': file_size
            }
        
        # Create single FileUpload record with both files
        file_upload = FileUpload(
            cv_filename=file_data['cv']['filename'],
            cv_file_path=file_data['cv']['file_path'],
            cv_file_type=file_data['cv']['file_type'],
            cv_file_size=file_data['cv']['file_size'],
            project_filename=file_data['project']['filename'],
            project_file_path=file_data['project']['file_path'],
            project_file_type=file_data['project']['file_type'],
            project_file_size=file_data['project']['file_size']
        )
        
        db.add(file_upload)
        db.commit()
        db.refresh(file_upload)
        
        return file_upload
        
    except Exception as e:
        # Clean up files if database operation fails
        for file_path in file_paths:
            if os.path.exists(file_path):
                os.remove(file_path)
        raise HTTPException(status_code=500, detail=f"Error uploading files: {str(e)}")

@app.post("/evaluate", response_model=TaskResponse)
async def create_evaluation_task(
    request: TaskCreateRequest,
    db: Session = Depends(get_db)
):
    """Create an evaluation task for an uploaded file record (both CV and project files)."""
    
    # Get the file upload record
    file_upload = db.query(FileUpload).filter(FileUpload.id == request.file_upload_id).first()
    
    if not file_upload:
        raise HTTPException(status_code=404, detail="File upload record not found")
    
    # Check if files still exist on disk
    if not os.path.exists(file_upload.cv_file_path):
        raise HTTPException(status_code=404, detail="CV file not found on disk")
    if not os.path.exists(file_upload.project_file_path):
        raise HTTPException(status_code=404, detail="Project file not found on disk")
    
    try:
        # Create task entry in database - Celery worker will pick it up automatically
        db_task = Task(
            file_upload_id=request.file_upload_id,
            status=TaskStatus.QUEUED
        )
        db.add(db_task)
        db.commit()
        db.refresh(db_task)
        
        # No need to call Celery directly - the periodic task will pick this up
        # The process_pending_tasks function runs every second and will process this task
        
        return db_task
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating task: {str(e)}")

@app.get("/task/{task_id}", response_model=TaskResponse)
async def get_task_status(task_id: int, db: Session = Depends(get_db)):
    """Get the status of an evaluation task."""
    
    db_task = db.query(Task).filter(Task.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # Parse the result if it's a JSON string and the task is completed
    if db_task.result and db_task.status == TaskStatus.COMPLETED:
        try:
            import json
            result_data = json.loads(db_task.result)
            
            # Extract data from the complex JSON structure
            overall_eval = result_data.get('overall_evaluation', {})
            comparison = result_data.get('comparison', {})
            scores = comparison.get('scores', {})
            component_scores = overall_eval.get('component_scores', {})
            
            # Get detailed matching information from the new data structure
            cv_match_scores = scores.get('cv_match', {})
            
            # Extract individual scores from the new structure
            technical_skills_data = cv_match_scores.get('technical_skills', {})
            experience_data = cv_match_scores.get('experience_level', {})
            achievements_data = cv_match_scores.get('relevant_achievements', {})
            culture_fit_data = cv_match_scores.get('culture_fit', {})
            
            # Convert 1-5 scores to percentages using the same formula as calculate_overall_scores
            technical_skills_score = ((technical_skills_data.get('score', 1) - 1) / 4) * 100
            experience_score = ((experience_data.get('score', 1) - 1) / 4) * 100
            achievements_score = ((achievements_data.get('score', 1) - 1) / 4) * 100
            culture_fit_score = ((culture_fit_data.get('score', 1) - 1) / 4) * 100
            
            # Map the existing structure to the new format - use values directly as percentages
            cv_match_rate = overall_eval.get('cv_match_rate', 0.0)  # Keep as percentage
            
            # Create detailed CV feedback with narrative explanation
            cv_feedback_parts = []
            cv_feedback_parts.append(f"Your CV achieved a {overall_eval.get('cv_match_rate', 0.0):.1f}% match rate. Here's the breakdown:")
            
            # Technical skills analysis
            technical_evidence = technical_skills_data.get('evidence', [])
            if technical_evidence and technical_skills_score > 50:
                cv_feedback_parts.append(f"✓ Strong technical skills match ({technical_skills_score:.1f}%): Key evidence includes relevant experience and technologies.")
            else:
                cv_feedback_parts.append(f"⚠ Limited technical skills alignment ({technical_skills_score:.1f}%). Consider highlighting more relevant technical skills.")
            
            # Experience analysis
            experience_evidence = experience_data.get('evidence', [])
            if experience_evidence and experience_score > 50:
                cv_feedback_parts.append(f"✓ Excellent experience relevance ({experience_score:.1f}%): Strong background alignment with role requirements.")
            else:
                cv_feedback_parts.append(f"⚠ Experience could be more relevant ({experience_score:.1f}%). Focus on highlighting experience that directly relates to the role.")
            
            # Achievements analysis
            achievements_evidence = achievements_data.get('evidence', [])
            if achievements_evidence and achievements_score > 50:
                cv_feedback_parts.append(f"✓ Strong achievements demonstrated ({achievements_score:.1f}%): Quantifiable results and impact shown.")
            else:
                cv_feedback_parts.append(f"⚠ Limited measurable achievements ({achievements_score:.1f}%). Include more specific, quantifiable accomplishments.")
            
            # Culture fit analysis
            culture_evidence = culture_fit_data.get('evidence', [])
            if culture_evidence and culture_fit_score > 50:
                cv_feedback_parts.append(f"✓ Good cultural alignment indicators ({culture_fit_score:.1f}%): Evidence of teamwork and collaboration.")
            else:
                cv_feedback_parts.append(f"⚠ Limited cultural fit evidence ({culture_fit_score:.1f}%). Highlight teamwork, leadership, and collaborative experiences.")
            
            cv_feedback = " ".join(cv_feedback_parts)
            
            # Create detailed project feedback with narrative - use values directly as percentages
            project_score = overall_eval.get('project_score', 0.0)  # Keep as percentage
            project_relevance_percent = overall_eval.get('project_score', 0.0)
            
            # Get project deliverable scores from the new data structure
            project_deliverable_scores = scores.get('project_deliverable', {})
            
            project_feedback_parts = []
            project_feedback_parts.append(f"Your project portfolio scored {project_relevance_percent:.1f}% relevance.")
            
            # Analyze project deliverable components
            if project_deliverable_scores:
                # Extract individual project scores using the correct field names from cv_analyzer.py
                correctness = project_deliverable_scores.get('correctness', {})
                code_quality = project_deliverable_scores.get('code_quality', {})
                resilience = project_deliverable_scores.get('resilience', {})
                documentation = project_deliverable_scores.get('documentation', {})
                creativity = project_deliverable_scores.get('creativity', {})
                
                # Convert 1-5 scores to percentages
                correctness_score = ((correctness.get('score', 1) - 1) / 4) * 100
                quality_score = ((code_quality.get('score', 1) - 1) / 4) * 100
                resilience_score = ((resilience.get('score', 1) - 1) / 4) * 100
                documentation_score = ((documentation.get('score', 1) - 1) / 4) * 100
                creativity_score = ((creativity.get('score', 1) - 1) / 4) * 100
                
                # Provide detailed breakdown using the actual criteria
                if correctness_score > 50:
                    project_feedback_parts.append(f"✓ Strong correctness and functionality ({correctness_score:.1f}%): Code works as intended with proper logic flow.")
                else:
                    project_feedback_parts.append(f"⚠ Correctness needs improvement ({correctness_score:.1f}%). Ensure code functionality and logic are properly implemented.")
                
                if quality_score > 50:
                    project_feedback_parts.append(f"✓ Excellent code quality ({quality_score:.1f}%): Well-structured, maintainable, and follows best practices.")
                else:
                    project_feedback_parts.append(f"⚠ Code quality could be enhanced ({quality_score:.1f}%). Focus on clean, well-organized code structure.")
                
                if resilience_score > 50:
                    project_feedback_parts.append(f"✓ Good error handling and resilience ({resilience_score:.1f}%): Robust and production-ready implementation.")
                else:
                    project_feedback_parts.append(f"⚠ Error handling needs attention ({resilience_score:.1f}%). Add proper error handling and edge case management.")
                
                if documentation_score > 50:
                    project_feedback_parts.append(f"✓ Well-documented project ({documentation_score:.1f}%): Clear explanations and comprehensive documentation.")
                else:
                    project_feedback_parts.append(f"⚠ Documentation could be improved ({documentation_score:.1f}%). Add detailed explanations and project documentation.")
                
                if creativity_score > 50:
                    project_feedback_parts.append(f"✓ Creative and innovative approach ({creativity_score:.1f}%): Shows original thinking and bonus features.")
                else:
                    project_feedback_parts.append(f"⚠ Limited creativity shown ({creativity_score:.1f}%). Consider adding innovative features or unique approaches.")
            else:
                # Fallback for general project feedback
                if project_relevance_percent >= 70:
                    project_feedback_parts.append("Excellent alignment! Your projects demonstrate strong relevance to the role requirements.")
                elif project_relevance_percent >= 50:
                    project_feedback_parts.append("Good foundation with moderate relevance. Consider highlighting specific technologies and methodologies used.")
                elif project_relevance_percent >= 30:
                    project_feedback_parts.append("Some relevance identified, but there's room for improvement. Focus on projects that better showcase the required skills.")
                else:
                    project_feedback_parts.append("Limited relevance detected. Consider including projects that more directly demonstrate the technical skills and experience needed for this role.")
            
            project_feedback_parts.append("To improve: Include detailed descriptions of technologies used, challenges solved, and outcomes achieved in your most relevant projects.")
            
            project_feedback = " ".join(project_feedback_parts)
            
            # Use the actual LLM-generated summary from the analysis result
            overall_summary = result_data.get('overall_summary', 'Analysis completed successfully.')
            
            # Add improvement suggestions based on scores if summary is generic
            if overall_summary == 'Analysis completed successfully.' or 'No summary available' in overall_summary:
                if cv_match_rate >= 90 and project_score >= 90:
                    overall_summary = "Excellent candidate profile with strong technical skills and relevant project experience. Your CV and projects demonstrate high competency for this role."
                elif cv_match_rate >= 75 or project_score >= 75:
                    overall_summary = "Strong candidate profile with good alignment to role requirements. Consider highlighting specific achievements and technical implementations to further strengthen your application."
                else:
                    overall_summary = "Moderate alignment with role requirements. Focus on strengthening areas with lower scores and showcasing more relevant technical experience to improve your candidacy."
            
            # Create a DetailedTaskResult from the parsed JSON
            detailed_result = DetailedTaskResult(
                cv_match_rate=cv_match_rate,
                cv_feedback=cv_feedback,
                project_score=project_score,
                project_feedback=project_feedback,
                overall_summary=overall_summary
            )
            
            # Create response with structured result
            response = TaskResponse(
                id=db_task.id,
                file_upload_id=db_task.file_upload_id,
                status=db_task.status,
                created_at=db_task.created_at,
                started_at=db_task.started_at,
                completed_at=db_task.completed_at,
                result=detailed_result,
                error_message=db_task.error_message
            )
            return response
        except (json.JSONDecodeError, KeyError, TypeError):
            # If JSON parsing fails, return the raw result
            pass
    
    return db_task
@app.get("/files", response_model=List[FileUploadResponse])
async def list_files(db: Session = Depends(get_db)):
    """List all uploaded file records."""
    return db.query(FileUpload).all()

@app.get("/tasks", response_model=List[TaskResponse])
async def list_tasks(db: Session = Depends(get_db)):
    """List all tasks."""
    return db.query(Task).all()

@app.get("/")
async def root():
    return {"message": "CV Analyzer API is running"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)