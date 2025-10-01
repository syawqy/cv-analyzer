from database import create_tables
from models import FileUpload, Task  # Import models to register them with Base

if __name__ == "__main__":
    create_tables()
    print("Database tables created successfully")