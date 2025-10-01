import os
import json
import uuid
import chromadb
from chromadb.config import Settings
import google.generativeai as genai
from pathlib import Path
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer
from typing import Dict, List, Any

# Load environment variables
load_dotenv()

class JobDescriptionExtractor:
    def __init__(self, chroma_db_path: str = "./chroma_db"):
        """Initialize the job description extractor with Gemini API and ChromaDB configuration."""
        self.api_key = os.getenv('GEMINI_API_KEY')
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY not found in environment variables")
        
        # Configure Gemini
        genai.configure(api_key=self.api_key)
        self.model = genai.GenerativeModel('gemini-flash-latest')
        
        # Initialize ChromaDB
        self.chroma_db_path = chroma_db_path
        self.chroma_client = chromadb.PersistentClient(path=chroma_db_path)
        
        # Initialize embedding model
        self.embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
        
        # Create or get collection for job descriptions
        self.collection_name = "job_descriptions"
        try:
            self.collection = self.chroma_client.get_collection(name=self.collection_name)
            print(f"Using existing ChromaDB collection: {self.collection_name}")
        except ValueError:
            # Collection doesn't exist, create it
            self.collection = self.chroma_client.create_collection(
                name=self.collection_name,
                metadata={"description": "Job descriptions for CV comparison"}
            )
            print(f"Created new ChromaDB collection: {self.collection_name}")
        
    def extract_text_from_file(self, file_path: str) -> str:
        """
        Extract text content from the job description file.
        
        Args:
            file_path (str): Path to the job description text file
            
        Returns:
            str: The extracted text content
        """
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                content = file.read()
            return content.strip()
        except FileNotFoundError:
            raise FileNotFoundError(f"Job description file not found: {file_path}")
        except Exception as e:
            raise Exception(f"Error reading file {file_path}: {str(e)}")
    
    def create_extraction_prompt(self, jd_text: str, job_id: str = "backend_engineer_2025") -> str:
        """
        Create the prompt for Gemini LLM to extract job information.
        
        Args:
            jd_text (str): The job description text
            job_id (str): Unique identifier for the job
            
        Returns:
            str: The formatted prompt
        """
        prompt = f"""From the following Job Description text, extract a compact facet map used for evaluating CVs. 
Return ONLY JSON with keys: 
{{ 
  "job_id": "{job_id}", 
  "role": "string", 
  "skills_must": ["..."], 
  "skills_nice": ["..."], 
  "experience_signals": ["..."], 
  "collab_signals": ["..."], 
  "jd_key_sentences": {{ 
      "skills": "one or two sentences best describing skills/RAG/LLM", 
      "resilience": "one sentence on retries/async/safeguards if present", 
      "collaboration": "one sentence on collaboration/ways of working" 
  }} 
}} 

JD: 
--- 
{jd_text} 
---"""
        return prompt
    
    def call_gemini_llm(self, prompt: str) -> dict:
        """
        Call Gemini LLM with the extraction prompt.
        
        Args:
            prompt (str): The formatted prompt
            
        Returns:
            dict: The extracted job information as JSON
        """
        try:
            response = self.model.generate_content(prompt)
            
            # Extract JSON from response
            response_text = response.text.strip()
            
            # Remove markdown code blocks if present
            if response_text.startswith('```json'):
                response_text = response_text[7:]
            if response_text.startswith('```'):
                response_text = response_text[3:]
            if response_text.endswith('```'):
                response_text = response_text[:-3]
            
            # Parse JSON
            try:
                result = json.loads(response_text.strip())
                return result
            except json.JSONDecodeError as e:
                print(f"JSON parsing error: {e}")
                print(f"Raw response: {response_text}")
                raise ValueError(f"Failed to parse JSON response: {e}")
                
        except Exception as e:
            raise Exception(f"Error calling Gemini LLM: {str(e)}")
    
    def process_job_description(self, file_path: str, output_path: str = "extracted_job_info.json", 
                              store_in_db: bool = True, job_id: str = "backend_engineer_2025") -> dict:
        """
        Complete pipeline to process job description and extract information.
        
        Args:
            file_path (str): Path to the job description file
            output_path (str): Path to save the output JSON file
            store_in_db (bool): Whether to store in ChromaDB (default: True)
            job_id (str): Unique identifier for the job
            
        Returns:
            dict: The extracted job information with ChromaDB ID if stored
        """
        try:
            print("Starting job description processing...")
            
            # Step 1: Extract text from file
            print("1. Extracting text from file...")
            jd_text = self.extract_text_from_file(file_path)
            
            # Step 2: Create prompt and call LLM
            print("2. Processing with Gemini LLM...")
            prompt = self.create_extraction_prompt(jd_text, job_id)
            result = self.call_gemini_llm(prompt)
            
            # Step 3: Store in ChromaDB if requested
            if store_in_db:
                print("3. Storing in ChromaDB...")
                chromadb_id = self.store_in_chromadb(result, job_id)
                result['chromadb_id'] = chromadb_id
            
            # Step 4: Save results to JSON file
            print("4. Saving results to JSON file...")
            self.save_result(result, output_path)
            
            print("Job description processing completed successfully!")
            return result
            
        except Exception as e:
            print(f"Error in processing: {str(e)}")
            raise
    
    def save_result(self, result: dict, output_path: str = "extracted_job_info.json"):
        """
        Save the extracted job information to a JSON file.
        
        Args:
            result (dict): The extracted job information
            output_path (str): Path to save the output file
        """
        try:
            with open(output_path, 'w', encoding='utf-8') as file:
                json.dump(result, file, indent=2, ensure_ascii=False)
            print(f"Results saved to: {output_path}")
        except Exception as e:
            raise Exception(f"Error saving results: {str(e)}")
    
    def create_embeddings(self, text_data: Dict[str, Any]) -> List[float]:
        """
        Create embeddings for job description data using sentence transformers.
        
        Args:
            text_data (Dict[str, Any]): The extracted job information
            
        Returns:
            List[float]: The embedding vector
        """
        # Combine relevant text fields for embedding
        combined_text = f"""
        Role: {text_data.get('role', '')}
        Must-have skills: {', '.join(text_data.get('skills_must', []))}
        Nice-to-have skills: {', '.join(text_data.get('skills_nice', []))}
        Experience signals: {', '.join(text_data.get('experience_signals', []))}
        Collaboration signals: {', '.join(text_data.get('collab_signals', []))}
        Key skills description: {text_data.get('jd_key_sentences', {}).get('skills', '')}
        Resilience requirements: {text_data.get('jd_key_sentences', {}).get('resilience', '')}
        Collaboration style: {text_data.get('jd_key_sentences', {}).get('collaboration', '')}
        """.strip()
        
        # Generate embedding
        embedding = self.embedding_model.encode(combined_text)
        return embedding.tolist()
    
    def store_in_chromadb(self, job_data: Dict[str, Any], job_id: str = None) -> str:
        """
        Store the extracted job information in ChromaDB with embeddings.
        
        Args:
            job_data (Dict[str, Any]): The extracted job information
            job_id (str): Optional job ID, will generate UUID if not provided
            
        Returns:
            str: The document ID used in ChromaDB
        """
        try:
            # Generate unique ID if not provided
            if not job_id:
                job_id = str(uuid.uuid4())
            
            # Create embeddings
            embeddings = self.create_embeddings(job_data)
            
            # Prepare metadata (flatten nested structures for ChromaDB)
            metadata = {
                "job_id": job_data.get("job_id", job_id),
                "role": job_data.get("role", ""),
                "skills_must_count": len(job_data.get("skills_must", [])),
                "skills_nice_count": len(job_data.get("skills_nice", [])),
                "experience_signals_count": len(job_data.get("experience_signals", [])),
                "collab_signals_count": len(job_data.get("collab_signals", [])),
                "created_at": str(pd.Timestamp.now()) if 'pd' in globals() else str(uuid.uuid4())[:8]
            }
            
            # Create document text for storage (searchable content)
            document_text = f"""
            Job ID: {job_data.get('job_id', job_id)}
            Role: {job_data.get('role', '')}
            
            Must-have Skills:
            {chr(10).join(f"- {skill}" for skill in job_data.get('skills_must', []))}
            
            Nice-to-have Skills:
            {chr(10).join(f"- {skill}" for skill in job_data.get('skills_nice', []))}
            
            Experience Signals:
            {chr(10).join(f"- {signal}" for signal in job_data.get('experience_signals', []))}
            
            Collaboration Signals:
            {chr(10).join(f"- {signal}" for signal in job_data.get('collab_signals', []))}
            
            Key Sentences:
            Skills: {job_data.get('jd_key_sentences', {}).get('skills', '')}
            Resilience: {job_data.get('jd_key_sentences', {}).get('resilience', '')}
            Collaboration: {job_data.get('jd_key_sentences', {}).get('collaboration', '')}
            """.strip()
            
            # Store in ChromaDB
            self.collection.add(
                documents=[document_text],
                embeddings=[embeddings],
                metadatas=[metadata],
                ids=[job_id]
            )
            
            print(f"Job description stored in ChromaDB with ID: {job_id}")
            return job_id
            
        except Exception as e:
            raise Exception(f"Error storing in ChromaDB: {str(e)}")
    
    def query_similar_jobs(self, query_text: str, n_results: int = 5) -> Dict[str, Any]:
        """
        Query ChromaDB for similar job descriptions.
        
        Args:
            query_text (str): Text to search for similar jobs
            n_results (int): Number of results to return
            
        Returns:
            Dict[str, Any]: Query results from ChromaDB
        """
        try:
            # Create embedding for query
            query_embedding = self.embedding_model.encode(query_text).tolist()
            
            # Query ChromaDB
            results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=n_results,
                include=["documents", "metadatas", "distances"]
            )
            
            return results
            
        except Exception as e:
            raise Exception(f"Error querying ChromaDB: {str(e)}")
    
    def get_job_by_id(self, job_id: str) -> Dict[str, Any]:
        """
        Retrieve a specific job description by ID from ChromaDB.
        
        Args:
            job_id (str): The job ID to retrieve
            
        Returns:
            Dict[str, Any]: The job data if found
        """
        try:
            results = self.collection.get(
                ids=[job_id],
                include=["documents", "metadatas"]
            )
            
            if results['ids']:
                return {
                    'id': results['ids'][0],
                    'document': results['documents'][0],
                    'metadata': results['metadatas'][0]
                }
            else:
                return None
                
        except Exception as e:
            raise Exception(f"Error retrieving job from ChromaDB: {str(e)}")


def main():
    """
    Main function to demonstrate the job description extraction and ChromaDB storage.
    """
    try:
        # Initialize the extractor
        extractor = JobDescriptionExtractor()
        
        # Process the job description file
        file_path = "job_description.txt"
        result = extractor.process_job_description(
            file_path=file_path,
            output_path="extracted_job_info.json",
            store_in_db=True,
            job_id="backend_engineer_2025"
        )
        
        print("\n" + "="*50)
        print("EXTRACTION RESULTS:")
        print("="*50)
        print(f"Job ID: {result.get('job_id', 'N/A')}")
        print(f"Role: {result.get('role', 'N/A')}")
        print(f"Must-have skills: {len(result.get('skills_must', []))} items")
        print(f"Nice-to-have skills: {len(result.get('skills_nice', []))} items")
        print(f"ChromaDB ID: {result.get('chromadb_id', 'Not stored')}")
        
        # Demonstrate querying functionality
        print("\n" + "="*50)
        print("TESTING CHROMADB QUERY:")
        print("="*50)
        
        # Query for similar jobs
        query_results = extractor.query_similar_jobs("Python backend developer", n_results=3)
        print(f"Found {len(query_results['ids'][0])} similar jobs")
        
        # Retrieve specific job by ID
        job_data = extractor.get_job_by_id(result.get('chromadb_id', ''))
        if job_data:
            print(f"Successfully retrieved job by ID: {job_data['id']}")
        
    except Exception as e:
        print(f"Error in main execution: {str(e)}")


if __name__ == "__main__":
    main()