# CV Analyzer API

A FastAPI application for analyzing CVs and project reports/portfolios using Celery for background processing.

## Features

- **Dual File Upload**: Upload both CV and project report/portfolio files (both required)
- **File Support**: PDF, TXT, and DOCX formats
- **Background Processing**: Celery workers for asynchronous file evaluation
- **Task Management**: Track evaluation tasks with status (queued → running → completed/failed)
- **SQLite Database**: Lightweight database for both main app and Celery
- **RESTful API**: Clean API endpoints for all operations

## Task Status Flow

1. **QUEUED**: Task created and waiting for processing
2. **RUNNING**: Task is currently being processed by a worker
3. **COMPLETED**: Task finished successfully with results
4. **FAILED**: Task encountered an error during processing

## Prerequisites

- Python 3.8+
- SQLite (included with Python)

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd cv-analyzer-2
```

2. Create a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Configure environment variables:
```bash
cp .env.example .env
# Edit .env file with your configurations
```

## Running the Application

### 1. Start the Celery Worker

```bash
celery -A celery_app worker --loglevel=info
```

### 2. Start the FastAPI Server

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at `http://localhost:8000`

## API Endpoints

### Upload Files (CV + Project Report)
- **POST** `/upload`
- **Description**: Upload both CV and project report files
- **Form Data**: 
  - `cv_file`: CV file (PDF, TXT, or DOCX)
  - `project_file`: Project report/portfolio file (PDF, TXT, or DOCX)

**Example Request:**
```bash
curl -X POST "http://localhost:8000/upload" \
  -F "cv_file=@path/to/cv.pdf" \
  -F "project_file=@path/to/project.pdf"
```

**Example Response:**
```json
{
  "session_id": 1,
  "cv_file": {
    "id": 1,
    "filename": "cv.pdf",
    "file_type": "PDF",
    "file_path": "./uploads/cv_1_20231201_123456.pdf",
    "uploaded_at": "2023-12-01T12:34:56"
  },
  "project_file": {
    "id": 2,
    "filename": "project.pdf",
    "file_type": "PDF",
    "file_path": "./uploads/project_2_20231201_123456.pdf",
    "uploaded_at": "2023-12-01T12:34:56"
  },
  "created_at": "2023-12-01T12:34:56"
}
```

### Create Evaluation Task
- **POST** `/evaluate`
- **Description**: Create an evaluation task for uploaded files

**Example Request:**
```bash
curl -X POST "http://localhost:8000/evaluate" \
  -H "Content-Type: application/json" \
  -d '{"session_id": 1}'
```

**Example Response:**
```json
{
  "id": 1,
  "session_id": 1,
  "status": "QUEUED",
  "result": null,
  "created_at": "2023-12-01T12:35:00",
  "updated_at": "2023-12-01T12:35:00"
}
```

### Get Task Status
- **GET** `/task/{task_id}`
- **Description**: Get the status and results of a specific task

**Example Request:**
```bash
curl "http://localhost:8000/task/1"
```

**Example Response (Completed):**
```json
{
  "id": 1,
  "session_id": 1,
  "status": "COMPLETED",
  "result": "{'cv_analysis': {'filename': 'cv.pdf', 'score': 85, 'strengths': ['Good experience', 'Clear formatting']}, 'project_analysis': {'filename': 'project.pdf', 'score': 78, 'strengths': ['Good documentation']}, 'overall_score': 81.5}",
  "created_at": "2023-12-01T12:35:00",
  "updated_at": "2023-12-01T12:35:05"
}
```

### List All Upload Sessions
- **GET** `/files`
- **Description**: Get all uploaded file sessions

### List All Tasks
- **GET** `/tasks`
- **Description**: Get all evaluation tasks

## Configuration

The application uses environment variables defined in `.env`:

```env
# Database configuration (SQLite)
DATABASE_URL=sqlite:///./cv_analyzer.db

# Celery configuration (SQLite)
CELERY_BROKER_URL=sqlite:///./celery_broker.db
CELERY_RESULT_BACKEND=sqlite:///./celery_results.db

# File upload directory
UPLOAD_DIR=./uploads
```

### Supported File Types

- **PDF**: `.pdf` files
- **Text**: `.txt` files  
- **Word**: `.docx` files

## Development

## Project Structure

```
cv-analyzer-2/
├── main.py              # FastAPI application
├── models.py            # SQLAlchemy database models
├── schemas.py           # Pydantic models for API
├── database.py          # Database configuration
├── config.py            # Configuration settings
├── celery_app.py        # Celery application setup
├── celery_worker.py     # Celery task definitions
├── requirements.txt     # Python dependencies
├── .env                 # Environment variables
├── README.md           # This file
└── uploads/            # File upload directory
```

## Development

### API Documentation

Once the server is running, visit:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

### Database

The application uses SQLite databases:
- `cv_analyzer.db`: Main application data
- `celery_broker.db`: Celery message broker
- `celery_results.db`: Celery task results

### Adding Evaluation Logic

The current Celery worker (`celery_worker.py`) contains a placeholder that:
1. Simulates 5 seconds of processing time
2. Returns mock evaluation results for both CV and project files
3. Provides an overall score and recommendation

Replace the mock logic in `process_file_evaluation` function with your actual evaluation algorithms.

## Notes

- Both CV and project report files are required for upload
- Files are stored locally in the `uploads/` directory
- Task processing is handled asynchronously by Celery workers
- The application uses SQLite for simplicity and portability
- All timestamps are in UTC