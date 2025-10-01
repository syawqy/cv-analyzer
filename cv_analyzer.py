"""
CV Analyzer Module

This module provides functionality to analyze CVs and project files,
extracting relevant information and comparing them with job descriptions.
"""

import json
import os
import re
from typing import Dict, List, Any, Optional
import logging
import chromadb
import google.generativeai as genai
from sentence_transformers import SentenceTransformer
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

logger = logging.getLogger(__name__)


class CVAnalyzer:
    """
    A class to analyze CV and project files, extracting relevant information
    and comparing them with job descriptions using LLM and vector database.
    """
    
    def __init__(self, chroma_db_path: str = "./chroma_db"):
        """Initialize the CV Analyzer with Gemini API and ChromaDB configuration."""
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
        
        # Get job descriptions collection
        self.collection_name = "job_descriptions"
        try:
            self.collection = self.chroma_client.get_collection(name=self.collection_name)
            logger.info(f"Using existing ChromaDB collection: {self.collection_name}")
        except ValueError:
            logger.warning(f"ChromaDB collection '{self.collection_name}' not found. Please run job description extraction first.")
            self.collection = None
        
        self.job_description_data = None
        
    def extract_text_from_file(self, file_path: str) -> str:
        """
        Extract text content from various file formats (PDF, DOCX, TXT).
        
        Args:
            file_path (str): Path to the file to extract text from
            
        Returns:
            str: Extracted text content
        """
        try:
            if not os.path.exists(file_path):
                logger.error(f"File not found: {file_path}")
                return ""
                
            file_extension = os.path.splitext(file_path)[1].lower()
            
            if file_extension == '.txt':
                with open(file_path, 'r', encoding='utf-8') as file:
                    return file.read()
            elif file_extension == '.pdf':
                return self._extract_from_pdf(file_path)
            elif file_extension == '.docx':
                return self._extract_from_docx(file_path)
            else:
                logger.warning(f"Unsupported file format: {file_extension}")
                return ""
                
        except Exception as e:
            logger.error(f"Error extracting text from {file_path}: {str(e)}")
            return ""
    
    def _extract_from_pdf(self, file_path: str) -> str:
        """Extract text from PDF file."""
        try:
            import PyPDF2
            with open(file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                text = ""
                for page in pdf_reader.pages:
                    text += page.extract_text() + "\n"
                return text
        except ImportError:
            logger.warning("PyPDF2 not installed. Cannot extract PDF text.")
            return "PDF text extraction not available"
        except Exception as e:
            logger.error(f"Error extracting PDF text: {str(e)}")
            return "Error extracting PDF content"
    
    def _extract_from_docx(self, file_path: str) -> str:
        """Extract text from DOCX file."""
        try:
            import docx
            doc = docx.Document(file_path)
            text = ""
            for paragraph in doc.paragraphs:
                text += paragraph.text + "\n"
            return text
        except ImportError:
            logger.warning("python-docx not installed. Cannot extract DOCX text.")
            return "DOCX text extraction not available"
        except Exception as e:
            logger.error(f"Error extracting DOCX text: {str(e)}")
            return "Error extracting DOCX content"
    
    def extract_cv_data_with_llm(self, cv_text: str) -> Dict[str, Any]:
        """
        Extract structured CV data using Gemini LLM.
        
        Args:
            cv_text (str): Raw CV text content
            
        Returns:
            Dict[str, Any]: Structured CV data extracted by LLM
        """
        try:
            system_prompt = "You are a CV normalizer. Return JSON only."
            
            user_prompt = f"""Extract a structured JSON from the CV text. Use concise fields and copy only factual evidence. 
            Return ONLY JSON with keys: 
            {{ 
            "summary": "short paragraph", 
            "experience_years": <number>, 
            "roles": [{{"title": "", "company": "", "start": "YYYY-MM?", "end": "YYYY-MM|present?", "bullets": ["..."]}}], 
            "skills": [{{"name": "", "level": "basic|intermediate|advanced|expert", "evidence": ["..."]}}], 
            "ai_llm": {{"rag": true|false, "prompting": true|false, "llm_chaining": true|false, "tools": ["..."]}}, 
            "achievements": [{{"impact_type": "scaling|performance|adoption", "metric": "string", "magnitude": "string|number", "evidence": "..."}}], 
            "collaboration": {{"cross_functional": true|false, "mentoring": true|false, "examples": ["..."]}} 
            }} 

            CV: 
            --- 
            {cv_text} 
            ---"""

            # Call Gemini API
            response = self.model.generate_content(f"{system_prompt}\n\n{user_prompt}")
            
            # Parse JSON response
            response_text = response.text.strip()
            
            # Clean up response if it contains markdown code blocks
            if response_text.startswith('```json'):
                response_text = response_text[7:]
            if response_text.endswith('```'):
                response_text = response_text[:-3]
            response_text = response_text.strip()
            
            cv_data = json.loads(response_text)
            logger.info("Successfully extracted CV data using LLM")
            return cv_data
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM response as JSON: {str(e)}")
            logger.error(f"Raw response: {response.text}")
            return {"error": f"JSON parsing failed: {str(e)}", "raw_response": response.text}
        except Exception as e:
            logger.error(f"Error extracting CV data with LLM: {str(e)}")
            return {"error": f"LLM extraction failed: {str(e)}"}

    def extract_project_data_with_llm(self, project_text: str) -> Dict[str, Any]:
        """
        Extract structured project data using Gemini LLM.
        
        Args:
            project_text (str): Raw project text content
            
        Returns:
            Dict[str, Any]: Structured project data extracted by LLM
        """
        try:
            system_prompt = "You are a project analyzer. Return JSON only."
            
            user_prompt = f"""Extract a structured JSON from the project text. Focus on technical implementation and skills demonstrated.
            Return ONLY JSON with keys: 
            {{ 
            "summary": "short paragraph about the project", 
            "technologies": ["list of technologies used"], 
            "skills_demonstrated": [{{"name": "", "level": "basic|intermediate|advanced|expert", "evidence": ["..."]}}], 
            "architecture": "description of system architecture", 
            "complexity": "low|medium|high", 
            "ai_llm_features": {{"rag": true|false, "prompting": true|false, "llm_chaining": true|false, "tools": ["..."]}}, 
            "code_quality": {{"testing": true|false, "documentation": true|false, "error_handling": true|false}}, 
            "scalability": {{"async": true|false, "caching": true|false, "database_optimization": true|false}} 
            }} 

            Project: 
            --- 
            {project_text} 
            ---"""

            # Call Gemini API
            response = self.model.generate_content(f"{system_prompt}\n\n{user_prompt}")
            
            # Parse JSON response
            response_text = response.text.strip()
            
            # Clean up response if it contains markdown code blocks
            if response_text.startswith('```json'):
                response_text = response_text[7:]
            if response_text.endswith('```'):
                response_text = response_text[:-3]
            response_text = response_text.strip()
            
            project_data = json.loads(response_text)
            logger.info("Successfully extracted project data using LLM")
            return project_data
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM response as JSON: {str(e)}")
            logger.error(f"Raw response: {response.text}")
            return {"error": f"JSON parsing failed: {str(e)}", "raw_response": response.text}
        except Exception as e:
            logger.error(f"Error extracting project data with LLM: {str(e)}")
            return {"error": f"LLM extraction failed: {str(e)}"}

    def process_cv_data(self, cv_text: str) -> Dict[str, Any]:
        """
        Process CV text and extract structured information using LLM.
        
        Args:
            cv_text (str): Raw CV text content
            
        Returns:
            Dict[str, Any]: Structured CV data
        """
        return self.extract_cv_data_with_llm(cv_text)
    
    def get_job_description_data(self) -> Dict[str, Any]:
        """
        Get job description data from ChromaDB.
        
        Returns:
            Dict[str, Any]: Job description data from vector database
        """
        try:
            if not self.collection:
                logger.warning("ChromaDB collection not available. Using default job description.")
                return self._get_default_job_description()
            
            # Get all job descriptions from ChromaDB (assuming we want the first/latest one)
            results = self.collection.get(limit=1)
            
            if not results['documents'] or len(results['documents']) == 0:
                logger.warning("No job descriptions found in ChromaDB. Using default.")
                return self._get_default_job_description()
            
            # Parse the stored job description data
            jd_metadata = results['metadatas'][0] if results['metadatas'] else {}
            jd_document = results['documents'][0]
            
            # Try to parse the document as JSON (if it was stored as JSON string)
            try:
                jd_data = json.loads(jd_document)
            except json.JSONDecodeError:
                # If not JSON, create structure from metadata and document
                jd_data = {
                    "role": jd_metadata.get("role", "Backend Engineer"),
                    "skills_must": jd_metadata.get("skills_must", []).split(",") if jd_metadata.get("skills_must") else [],
                    "skills_nice": jd_metadata.get("skills_nice", []).split(",") if jd_metadata.get("skills_nice") else [],
                    "experience_signals": jd_metadata.get("experience_signals", []).split(",") if jd_metadata.get("experience_signals") else [],
                    "collab_signals": jd_metadata.get("collab_signals", []).split(",") if jd_metadata.get("collab_signals") else [],
                    "jd_key_sentences": jd_metadata.get("jd_key_sentences", {})
                }
            
            logger.info("Successfully retrieved job description from ChromaDB")
            return jd_data
            
        except Exception as e:
            logger.error(f"Error retrieving job description from ChromaDB: {str(e)}")
            return self._get_default_job_description()
    
    def _get_default_job_description(self) -> Dict[str, Any]:
        """
        Get default job description when ChromaDB is not available.
        
        Returns:
            Dict[str, Any]: Default job description data
        """
        return {
            "role": "Backend Engineer",
            "skills_must": [
                "Python programming",
                "Backend development experience", 
                "API development (REST/GraphQL)",
                "Database management (SQL/NoSQL)",
                "Git version control",
                "Software testing"
            ],
            "skills_nice": [
                "AI/LLM development experience",
                "Cloud technologies (AWS/GCP/Azure)", 
                "Docker containerization",
                "Redis caching",
                "MongoDB/PostgreSQL",
                "Celery task queues"
            ],
            "experience_signals": [
                "3+ years backend development",
                "Experience with scalable systems",
                "API design and implementation",
                "Database optimization"
            ],
            "collab_signals": [
                "Cross-functional team collaboration",
                "Code review participation", 
                "Agile development methodology",
                "Technical mentoring"
            ],
            "jd_key_sentences": {
                "skills": "Strong backend development skills with Python and modern frameworks",
                "resilience": "Ability to work in fast-paced startup environment with robust error handling",
                "collaboration": "Excellent communication and teamwork skills with cross-functional teams"
            }
        }
    
    def compare_cv_project_jd_with_llm(self, cv_data: Dict[str, Any], project_data: Dict[str, Any], jd_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Use Gemini LLM to compare CV, project, and job description data.
        
        Args:
            cv_data (Dict[str, Any]): Structured CV data from LLM extraction
            project_data (Dict[str, Any]): Structured project data from LLM extraction
            jd_data (Dict[str, Any]): Job description data from ChromaDB
            
        Returns:
            Dict[str, Any]: Comparison results with scores and summary
        """
        try:
            # Prepare evidence from JD
            jd_skills = []
            if 'skills_must' in jd_data:
                jd_skills.extend([f"• {skill} (must-have)" for skill in jd_data['skills_must']])
            if 'skills_nice' in jd_data:
                jd_skills.extend([f"• {skill} (nice-to-have)" for skill in jd_data['skills_nice']])
            if 'experience_signals' in jd_data:
                jd_skills.extend([f"• {signal} (experience)" for signal in jd_data['experience_signals']])
            if 'collab_signals' in jd_data:
                jd_skills.extend([f"• {signal} (collaboration)" for signal in jd_data['collab_signals']])
            
            jd_evidence = "\n".join(jd_skills) if jd_skills else "• Backend development skills required"
            
            # Prepare evidence from CV and projects
            cv_evidence = []
            
            # Add skills evidence
            if 'skills' in cv_data:
                for skill in cv_data['skills']:
                    evidence_text = ", ".join(skill.get('evidence', [])) if skill.get('evidence') else "mentioned"
                    cv_evidence.append(f"• {skill['name']} ({skill.get('level', 'unknown')} level): {evidence_text}")
            
            # Add experience evidence
            if 'roles' in cv_data:
                for role in cv_data['roles']:
                    bullets = ", ".join(role.get('bullets', [])) if role.get('bullets') else "no details"
                    cv_evidence.append(f"• {role.get('title', 'Unknown')} at {role.get('company', 'Unknown')}: {bullets}")
            
            # Add achievements evidence
            if 'achievements' in cv_data:
                for achievement in cv_data['achievements']:
                    cv_evidence.append(f"• {achievement.get('impact_type', 'Impact')}: {achievement.get('metric', 'N/A')} - {achievement.get('evidence', 'No details')}")
            
            # Add AI/LLM evidence
            if 'ai_llm' in cv_data:
                ai_skills = []
                if cv_data['ai_llm'].get('rag'): ai_skills.append("RAG")
                if cv_data['ai_llm'].get('prompting'): ai_skills.append("Prompting")
                if cv_data['ai_llm'].get('llm_chaining'): ai_skills.append("LLM Chaining")
                if cv_data['ai_llm'].get('tools'): ai_skills.extend(cv_data['ai_llm']['tools'])
                if ai_skills:
                    cv_evidence.append(f"• AI/LLM Skills: {', '.join(ai_skills)}")
            
            cv_evidence_text = "\n".join(cv_evidence) if cv_evidence else "• Limited evidence available"
            
            # Prepare project evidence separately
            project_evidence = []
            if project_data:
                project_evidence.append(f"• Project Summary: {project_data.get('summary', 'No summary available')}")
                
                if 'skills' in project_data:
                    project_skills = [skill['name'] for skill in project_data['skills']]
                    project_evidence.append(f"• Technologies Used: {', '.join(project_skills)}")
                
                if 'features' in project_data:
                    features = project_data['features'][:3]  # Limit to first 3 features
                    project_evidence.append(f"• Key Features: {', '.join(features)}")
                
                if 'architecture' in project_data:
                    project_evidence.append(f"• Architecture: {project_data['architecture']}")
                
                if 'complexity' in project_data:
                    project_evidence.append(f"• Complexity Level: {project_data['complexity']}")
                
                if 'code_quality_indicators' in project_data:
                    indicators = project_data['code_quality_indicators']
                    project_evidence.append(f"• Code Quality: {', '.join(indicators)}")
                
                if 'documentation_level' in project_data:
                    project_evidence.append(f"• Documentation: {project_data['documentation_level']}")
                
                if 'innovation_aspects' in project_data:
                    innovations = project_data['innovation_aspects']
                    project_evidence.append(f"• Innovation: {', '.join(innovations)}")
            
            project_evidence_text = "\n".join(project_evidence) if project_evidence else "• No project evidence available"
            
            # Create the comparison prompt
            role_name = jd_data.get('role', 'Backend Engineer')
            
            system_prompt = "You are an exacting evaluator. Use ONLY the provided evidence. Return VALID JSON matching the schema. Scores are integers 1..5. If evidence is missing, put \"missing evidence\" in the evidence list for that criterion."
            
            user_prompt = f"""ROLE: {role_name}

            CV Match (1–5 each):
            - Technical Skills (40%): 1=irrelevant, 3=partial match, 5=excellent incl. AI/LLM.
            - Experience Level (25%): 1=<1 yr / trivial, 3=2–3 yrs mid-scale, 5=5+ yrs / high-impact.
            - Relevant Achievements (20%): 1=none, 3=some measurable, 5=major measurable impact.
            - Cultural/Collaboration (15%): 1=not shown, 3=average, 5=excellent & well-demonstrated.

            Project Deliverable (1–5 each):
            - Correctness/Chaining (30%): 1=missing, 3=works partially, 5=fully correct + thoughtful.
            - Code Quality (25%): 1=poor, 3=decent, 5=excellent structure + strong tests.
            - Resilience/Error Handling (20%): 1=missing, 3=partial, 5=robust, production-ready.
            - Documentation (15%): 1=missing, 3=clear, 5=excellent + insightful.
            - Creativity/Bonus (10%): 1=none, 3=useful extras, 5=outstanding creativity.

            EVIDENCE_JD (skills):
            {jd_evidence}

            EVIDENCE_CV (skills) — top snippets:
            {cv_evidence_text}

            EVIDENCE_PROJECT (deliverable analysis):
            {project_evidence_text}

            OUTPUT_JSON_SCHEMA:
            {{
            "scores": {{
                "cv_match": {{
                "technical_skills": {{"score": 1, "evidence": ["..."]}},
                "experience_level": {{"score": 1, "evidence": ["..."]}},
                "relevant_achievements": {{"score": 1, "evidence": ["..."]}},
                "culture_fit": {{"score": 1, "evidence": ["..."]}}
                }},
                "project_deliverable": {{
                "correctness": {{"score": 1, "evidence": ["..."]}},
                "code_quality": {{"score": 1, "evidence": ["..."]}},
                "resilience": {{"score": 1, "evidence": ["..."]}},
                "documentation": {{"score": 1, "evidence": ["..."]}},
                "creativity": {{"score": 1, "evidence": ["..."]}}
                }}
            }},
            "summary": "3–5 sentences"
            }}"""

            # Call Gemini API
            response = self.model.generate_content([
                {"role": "user", "parts": [{"text": f"System: {system_prompt}\n\nUser: {user_prompt}"}]}
            ])
            
            # Parse the response
            response_text = response.text.strip()
            
            # Clean up the response (remove markdown formatting if present)
            if response_text.startswith("```json"):
                response_text = response_text[7:]
            if response_text.endswith("```"):
                response_text = response_text[:-3]
            
            result = json.loads(response_text)
            
            logger.info("Successfully generated LLM-based comparison")
            return result
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM response as JSON: {str(e)}")
            logger.error(f"Raw response: {response_text}")
            return self._get_fallback_comparison_result()
        except Exception as e:
            logger.error(f"Error in LLM comparison: {str(e)}")
            return self._get_fallback_comparison_result()
    
    def _get_fallback_comparison_result(self) -> Dict[str, Any]:
        """
        Get fallback comparison result when LLM fails.
        
        Returns:
            Dict[str, Any]: Default comparison result
        """
        return {
            "scores": {
                "cv_match": {
                    "technical_skills": {"score": 3, "evidence": ["LLM evaluation failed - using fallback"]},
                    "experience_level": {"score": 3, "evidence": ["LLM evaluation failed - using fallback"]},
                    "relevant_achievements": {"score": 3, "evidence": ["LLM evaluation failed - using fallback"]},
                    "culture_fit": {"score": 3, "evidence": ["LLM evaluation failed - using fallback"]}
                },
                "project_deliverable": {
                    "correctness": {"score": 3, "evidence": ["LLM evaluation failed - using fallback"]},
                    "code_quality": {"score": 3, "evidence": ["LLM evaluation failed - using fallback"]},
                    "resilience": {"score": 3, "evidence": ["LLM evaluation failed - using fallback"]},
                    "documentation": {"score": 3, "evidence": ["LLM evaluation failed - using fallback"]},
                    "creativity": {"score": 3, "evidence": ["LLM evaluation failed - using fallback"]}
                }
            },
            "summary": "Evaluation completed using fallback method due to LLM processing error. Manual review recommended for accurate assessment."
        }
    
    def calculate_overall_scores(self, comparison_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Calculate overall scores and ratings based on the comparison result.
        
        Args:
            comparison_result (Dict[str, Any]): The result from compare_cv_project_jd_with_llm
            
        Returns:
            Dict[str, Any]: Overall evaluation with scores and feedback
        """
        try:
            scores = comparison_result.get("scores", {})
            cv_match = scores.get("cv_match", {})
            project_deliverable = scores.get("project_deliverable", {})
            
            logger.info(f"Debug - CV match keys: {list(cv_match.keys())}")
            logger.info(f"Debug - Project deliverable keys: {list(project_deliverable.keys())}")
            
            # Log individual scores for debugging
            for key, value in cv_match.items():
                logger.info(f"Debug - CV {key}: score={value.get('score', 'N/A')}")
            for key, value in project_deliverable.items():
                logger.info(f"Debug - Project {key}: score={value.get('score', 'N/A')}")
            
            # Calculate CV match rate (weighted average)
            cv_weights = {
                "technical_skills": 0.40,
                "experience_level": 0.25,
                "relevant_achievements": 0.20,
                "culture_fit": 0.15
            }
            
            cv_weighted_sum = sum(cv_match.get(criterion, {}).get("score", 1) * weight 
                                  for criterion, weight in cv_weights.items())
            cv_total = sum(cv_weights.values())
            cv_weighted_average = cv_weighted_sum / cv_total if cv_total > 0 else 1
            cv_match_rate = ((cv_weighted_average - 1) / 4) * 100 if cv_total > 0 else 0
            
            logger.info(f"Debug - CV weighted sum: {cv_weighted_sum}, CV total: {cv_total}, CV weighted avg: {cv_weighted_average}, CV match rate: {cv_match_rate}")
            
            # Calculate project score (weighted average)
            project_weights = {
                "correctness": 0.30,
                "code_quality": 0.25,
                "resilience": 0.20,
                "documentation": 0.15,
                "creativity": 0.10
            }
            
            project_weighted_sum = sum(project_deliverable.get(criterion, {}).get("score", 1) * weight 
                                       for criterion, weight in project_weights.items())
            project_total = sum(project_weights.values())
            project_weighted_average = project_weighted_sum / project_total if project_total > 0 else 1
            project_score = ((project_weighted_average - 1) / 4) * 100 if project_total > 0 else 0
            
            logger.info(f"Debug - Project weighted sum: {project_weighted_sum}, Project total: {project_total}, Project weighted avg: {project_weighted_average}, Project score: {project_score}")
            
            # Generate feedback based on scores
            cv_feedback = self._generate_cv_feedback(cv_match, cv_match_rate)
            project_feedback = self._generate_project_feedback(project_deliverable, project_score)
            
            # Generate overall summary
            overall_summary = comparison_result.get("summary", "No summary available")
            
            return {
                "cv_match_rate": round(cv_match_rate, 1),
                "cv_feedback": cv_feedback,
                "project_score": round(project_score, 1),
                "project_feedback": project_feedback,
                "overall_summary": overall_summary
            }
            
        except Exception as e:
            logger.error(f"Error calculating overall scores: {str(e)}")
            return {
                "cv_match_rate": 60.0,
                "cv_feedback": "Unable to calculate detailed CV feedback due to processing error.",
                "project_score": 60.0,
                "project_feedback": "Unable to calculate detailed project feedback due to processing error.",
                "overall_summary": "Evaluation completed with errors. Manual review recommended."
            }
    
    def _generate_cv_feedback(self, cv_match: Dict[str, Any], cv_match_rate: float) -> str:
        """Generate feedback text for CV evaluation."""
        feedback_parts = []
        
        # Overall performance
        if cv_match_rate >= 80:
            feedback_parts.append("Excellent CV match with strong alignment to job requirements.")
        elif cv_match_rate >= 60:
            feedback_parts.append("Good CV match with reasonable alignment to job requirements.")
        else:
            feedback_parts.append("CV shows limited alignment with job requirements.")
        
        # Specific areas
        technical_score = cv_match.get("technical_skills", {}).get("score", 3)
        if technical_score >= 4:
            feedback_parts.append("Strong technical skills demonstrated.")
        elif technical_score <= 2:
            feedback_parts.append("Technical skills need improvement for this role.")
        
        experience_score = cv_match.get("experience_level", {}).get("score", 3)
        if experience_score >= 4:
            feedback_parts.append("Excellent relevant experience.")
        elif experience_score <= 2:
            feedback_parts.append("More relevant experience would be beneficial.")
        
        return " ".join(feedback_parts)
    
    def _generate_project_feedback(self, project_deliverable: Dict[str, Any], project_score: float) -> str:
        """Generate feedback text for project evaluation."""
        feedback_parts = []
        
        # Overall performance
        if project_score >= 80:
            feedback_parts.append("Outstanding project deliverable with excellent execution.")
        elif project_score >= 60:
            feedback_parts.append("Good project deliverable with solid implementation.")
        else:
            feedback_parts.append("Project deliverable needs significant improvement.")
        
        # Specific areas
        correctness_score = project_deliverable.get("correctness", {}).get("score", 3)
        if correctness_score >= 4:
            feedback_parts.append("Code correctness and logic are well-implemented.")
        elif correctness_score <= 2:
            feedback_parts.append("Code correctness and functionality need attention.")
        
        code_quality_score = project_deliverable.get("code_quality", {}).get("score", 3)
        if code_quality_score >= 4:
            feedback_parts.append("Excellent code quality and structure.")
        elif code_quality_score <= 2:
            feedback_parts.append("Code quality and organization could be improved.")
        
        return " ".join(feedback_parts)
    