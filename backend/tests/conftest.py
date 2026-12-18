import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Tests must never touch the real database, even when backend/.env has the keys.
os.environ["SUPABASE_URL"] = os.environ["SUPABASE_SERVICE_KEY"] = ""

SAMPLE_RESUME = """Alex Rivera
alex.rivera@example.com | (480) 555-0142 | linkedin.com/in/alex-rivera-sample | github.com/alex-sample

Education
Master of Science in Computer Science, State University — May 2027
Bachelor of Engineering in Computer Science — Apr 2023

Experience
AI Systems Intern, Sample Org — Aug 2026 – Present
• Built a retrieval-augmented chatbot in Python with a REST API backend that answers questions over 500 documents
• Trained a PyTorch image classifier on 12,000 labeled images, reaching 91% validation accuracy
• Worked on SQL queries for the reporting dashboard

Projects
Movie Recommender
• Developed a recommendation model with scikit-learn and Pandas, improving hit rate by 18%
• Helped deploy the demo with Git and GitHub Actions

Skills
Languages: Python, SQL, Java
ML: PyTorch, scikit-learn, LLMs, RAG
Tools: Git, Pandas, Docker
"""

SAMPLE_JD = """Machine Learning Engineer

Requirements
- Bachelor's degree in Computer Science
- 0-2 years of experience building machine learning systems
- Strong Python and SQL
- Experience with PyTorch
- Experience deploying models with Docker on AWS

Nice to have
- Kubernetes, MLflow
"""


@pytest.fixture
def resume_text():
    return SAMPLE_RESUME


@pytest.fixture
def jd_text():
    return SAMPLE_JD
