"""
Self-Contained CV Analyzer Worker

This module contains a self-contained worker that periodically checks the database
for pending tasks and processes them one at a time, without requiring Celery beat scheduler.
"""

import os
import json
import logging
import threading
import time
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from database import SessionLocal
from models import Task, TaskStatus, FileUpload
from cv_analyzer import CVAnalyzer

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global lock to prevent overlapping task processing
_processing_lock = threading.Lock()
_worker_running = False
_worker_thread = None


def start_database_worker():
    """
    Start the database worker that periodically checks for pending tasks.
    """
    global _worker_running, _worker_thread
    
    if _worker_running:
        logger.info("Database worker is already running")
        return
    
    _worker_running = True
    _worker_thread = threading.Thread(target=_database_worker_loop, daemon=True)
    _worker_thread.start()
    logger.info("Database worker started")


def stop_database_worker():
    """
    Stop the database worker.
    """
    global _worker_running
    _worker_running = False
    logger.info("Database worker stop requested")


def _database_worker_loop():
    """
    Main worker loop that checks for pending tasks every second.
    """
    logger.info("Database worker loop started")
    
    while _worker_running:
        try:
            # Check for pending tasks
            process_pending_tasks()
            
            # Wait 1 second before next check
            time.sleep(1)
            
        except Exception as e:
            logger.error(f"Error in worker loop: {str(e)}")
            # Continue running even if there's an error
            time.sleep(1)
    
    logger.info("Database worker loop stopped")


def process_pending_tasks():
    """
    Check the database for pending tasks and process them one at a time.
    """
    # Use a lock to prevent overlapping executions
    if not _processing_lock.acquire(blocking=False):
        logger.debug("Previous task processing still in progress, skipping...")
        return "Skipped - previous processing still active"
    
    try:
        db = SessionLocal()
        
        try:
            # Find the oldest queued task
            task = db.query(Task).filter(
                Task.status == TaskStatus.QUEUED
            ).order_by(Task.created_at.asc()).first()
            
            if task:
                logger.info(f"Found pending task: {task.id}")
                
                # Update task status to RUNNING
                task.status = TaskStatus.RUNNING
                task.started_at = datetime.utcnow()
                db.commit()
                
                # Process the task
                result = process_file_evaluation_task(db, task)
                logger.info(f"Task {task.id} completed successfully")
                
                return f"Processed task {task.id}"
            else:
                logger.debug("No pending tasks found")
                return "No pending tasks"
                
        except Exception as e:
            logger.error(f"Error processing pending tasks: {str(e)}")
            return f"Error: {str(e)}"
        finally:
            db.close()
            
    finally:
        _processing_lock.release()

def process_file_evaluation_task(db: Session, task: Task) -> dict:
    """
    Process a file evaluation task using the CVAnalyzer.
    
    Args:
        db (Session): Database session
        task (Task): The task to process
        
    Returns:
        dict: The evaluation result
    """
    try:
        # Get the file upload information
        file_upload = db.query(FileUpload).filter(FileUpload.id == task.file_upload_id).first()
        
        if not file_upload:
            raise Exception(f"File upload {task.file_upload_id} not found")
        
        logger.info(f"Processing task {task.id} for file upload {task.file_upload_id}")
        
        # Check if files exist
        if not os.path.exists(file_upload.cv_file_path):
            raise Exception(f"CV file not found: {file_upload.cv_file_path}")
        
        if not os.path.exists(file_upload.project_file_path):
            raise Exception(f"Project file not found: {file_upload.project_file_path}")
        
        # Initialize CV Analyzer
        analyzer = CVAnalyzer()
        
        # Extract text from files
        logger.info(f"Extracting text from CV: {file_upload.cv_file_path}")
        cv_text = analyzer.extract_text_from_file(file_upload.cv_file_path)
        if not cv_text.strip():
            raise Exception("Could not extract text from CV file")
        
        logger.info(f"Extracting text from project: {file_upload.project_file_path}")
        project_text = analyzer.extract_text_from_file(file_upload.project_file_path)
        if not project_text.strip():
            raise Exception("Could not extract text from project file")
        
        # Process CV data
        logger.info("Processing CV data...")
        cv_data = analyzer.process_cv_data(cv_text)
        
        # Process project data
        logger.info("Processing project data...")
        project_data = analyzer.extract_project_data_with_llm(project_text)
        
        # Get job description data
        job_data = analyzer.get_job_description_data()
        
        # Compare CV with job requirements
        logger.info("Comparing CV with job requirements...")
        comparison_result = analyzer.compare_cv_project_jd_with_llm(cv_data, project_data, job_data)
        
        # Calculate overall scores
        logger.info("Calculating overall scores...")
        overall_result = analyzer.calculate_overall_scores(comparison_result)
        
        # Prepare final result
        evaluation_result = {
            "cv_data": cv_data,
            "job_requirements": job_data,
            "comparison": comparison_result,
            "overall_evaluation": overall_result,
            "processing_info": {
                "cv_file": file_upload.cv_file_path,
                "project_file": file_upload.project_file_path,
                "processed_at": datetime.utcnow().isoformat()
            }
        }
        
        # Update task with results (convert dict to JSON string)
        task.status = TaskStatus.COMPLETED
        task.completed_at = datetime.utcnow()
        task.result = json.dumps(evaluation_result, indent=2)
        db.commit()
        
        logger.info(f"Task {task.id} completed successfully")
        return evaluation_result
        
    except Exception as e:
        logger.error(f"Error processing task {task.id}: {str(e)}")
        
        # Update task with error
        task.status = TaskStatus.FAILED
        task.completed_at = datetime.utcnow()
        task.error_message = str(e)
        db.commit()
        
        raise e

# For backward compatibility with Celery (if needed)
try:
    from celery_app import celery_app
    from celery import current_task
    
    @celery_app.task(bind=True)
    def process_file_evaluation(self, cv_file_path: str, project_file_path: str):
        """
        Legacy Celery task for processing file evaluation.
        This is kept for backward compatibility.
        """
        logger.warning("Using legacy process_file_evaluation task. Consider using database-driven approach.")
        
        try:
            # Update task status
            current_task.update_state(state='PROGRESS', meta={'status': 'Processing files...'})
            
            # Check if files exist
            if not os.path.exists(cv_file_path):
                raise Exception(f"CV file not found: {cv_file_path}")
            
            if not os.path.exists(project_file_path):
                raise Exception(f"Project file not found: {project_file_path}")
            
            logger.info(f"Processing CV: {cv_file_path} against Project: {project_file_path}")
            
            # Simulate processing time
            time.sleep(2)
            
            result = {
                "cv_file": cv_file_path,
                "project_file": project_file_path,
                "analysis_result": "Analysis completed successfully",
                "score": 85,
                "processed_at": datetime.utcnow().isoformat()
            }
            
            return result
            
        except Exception as e:
            logger.error(f"Error processing files: {str(e)}")
            current_task.update_state(state='FAILURE', meta={'error': str(e)})
            raise
            
except ImportError:
    logger.info("Celery not available, running in standalone mode")


if __name__ == "__main__":
    """
    Run the worker as a standalone script.
    """
    logger.info("Starting CV Analyzer Database Worker...")
    
    try:
        start_database_worker()
        
        # Keep the main thread alive
        while True:
            time.sleep(1)
            
    except KeyboardInterrupt:
        logger.info("Shutdown requested...")
        stop_database_worker()
        logger.info("Worker stopped")