# CV Analyzer API

A FastAPI application that analyzes CVs and project portfolios using AI to provide detailed matching scores and feedback.

## Features

- **File Upload**: Upload CV and project files (PDF, TXT, DOCX)
- **AI Analysis**: Uses Google Gemini LLM for intelligent CV and project evaluation
- **Job Description Processing**: Extract and store job requirements for enhanced CV matching
- **Detailed Scoring**: Provides CV match rates and project deliverable scores
- **Background Processing**: Asynchronous task processing
- **Comprehensive Feedback**: Detailed feedback on technical skills, experience, and project quality

## Quick Start

### Prerequisites
- Python 3.8+
- Google Gemini API key (set as `GEMINI_API_KEY` in environment)

### Installation

1. **Clone and setup**:
```bash
git clone https://github.com/syawqy/cv-analyzer.git
cd cv-analyzer
python -m venv venv
venv\Scripts\activate  # Windows
pip install -r requirements.txt
```

2. **Configure environment**:
Create `.env` file:
```env
GEMINI_API_KEY=your_gemini_api_key_here
DATABASE_URL=sqlite:///./cv_analyzer.db
UPLOAD_DIR=./uploads
```

3. **Setup job description (optional)**:
```bash
# Extract and store job description for better CV matching
python job_desc_extractor.py
```

4. **Run the application**:
```bash
# Start the worker (in one terminal)
python celery_worker.py

# Start the API server (in another terminal)
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

## API Endpoints

### 1. Upload Files
**POST** `/upload`
- Upload CV and project files
- **Form Data**: `cv_file`, `project_file`
- **Returns**: File upload record with ID

### 2. Create Evaluation Task
**POST** `/evaluate`
- Start analysis of uploaded files
- **Body**: `{"file_upload_id": 1}`
- **Returns**: Task with status tracking

### 3. Get Results
**GET** `/task/{task_id}`
- Get analysis results and status
- **Returns**: Detailed scores and feedback

### 4. List Files & Tasks
- **GET** `/files` - List all uploaded files
- **GET** `/tasks` - List all tasks

## Analysis Results

The API provides:

- **CV Match Rate**: Overall CV alignment with job requirements (0-100%)
- **Project Score**: Project deliverable quality assessment (0-100%)
- **Detailed Feedback**: Specific recommendations for improvement
- **Component Scores**: Breakdown by technical skills, experience, code quality, etc.

## Example Usage

```bash
# 1. Upload files
curl -X POST "http://localhost:8000/upload" \
  -F "cv_file=@cv.pdf" \
  -F "project_file=@project.pdf"

# 2. Start evaluation
curl -X POST "http://localhost:8000/evaluate" \
  -H "Content-Type: application/json" \
  -d '{"file_upload_id": 1}'

# 3. Check results
curl "http://localhost:8000/task/1"
```

## Project Structure

```
cv-analyzer-2/
├── main.py              # FastAPI application
├── cv_analyzer.py       # Core analysis logic
├── job_desc_extractor.py # Job description processing and storage
├── celery_worker.py     # Background task processor
├── models.py            # Database models
├── schemas.py           # API schemas
├── database.py          # Database configuration
├── config.py            # Settings
├── requirements.txt     # Dependencies
└── test_samples/        # Sample files for testing
```

## Development

- **API Documentation**: Visit `http://localhost:8000/docs` when server is running
- **Database**: SQLite database (`cv_analyzer.db`)
- **File Storage**: Local uploads in `./uploads/` directory

## Notes

- Both CV and project files are required
- Supported formats: PDF, TXT, DOCX
- Processing is asynchronous - check task status for results
- Analysis uses Google Gemini AI for intelligent evaluation
- Job description extraction creates a ChromaDB vector database for enhanced matching
- Place your job description in `job_description.txt` before running the extractor