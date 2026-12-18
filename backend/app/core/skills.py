"""Skills taxonomy with synonyms.

Each canonical skill maps to the phrases that count as that skill.
Add to this list as you see new skills in job descriptions.
"""

from __future__ import annotations

import re

SKILLS: dict[str, list[str]] = {
    # Languages
    "Python": ["python"],
    "SQL": ["sql", "mysql", "postgresql", "postgres", "sqlite", "t-sql"],
    "Java": ["java"],
    "JavaScript": ["javascript", "js", "es6"],
    "TypeScript": ["typescript", "ts"],
    "C++": ["c++", "cpp"],
    "Go": ["golang"],
    "R": ["r programming", "rstudio"],
    "Scala": ["scala"],
    "Bash": ["bash", "shell scripting"],
    # ML / AI
    "Machine Learning": ["machine learning", "ml"],
    "Deep Learning": ["deep learning"],
    "PyTorch": ["pytorch", "torch"],
    "TensorFlow": ["tensorflow", "keras"],
    "scikit-learn": ["scikit-learn", "sklearn", "scikit learn"],
    "LLMs": ["llm", "llms", "large language model", "large language models", "gpt", "claude"],
    "RAG": ["rag", "retrieval-augmented", "retrieval augmented"],
    "NLP": ["nlp", "natural language processing"],
    "Computer Vision": ["computer vision", "opencv", "image classification"],
    "LangChain": ["langchain", "llamaindex"],
    "Hugging Face": ["hugging face", "huggingface", "transformers"],
    "MLflow": ["mlflow"],
    "Feature Engineering": ["feature engineering"],
    # Data
    "Pandas": ["pandas"],
    "NumPy": ["numpy"],
    "Spark": ["spark", "pyspark"],
    "Airflow": ["airflow"],
    "dbt": ["dbt"],
    "Tableau": ["tableau"],
    "Power BI": ["power bi", "powerbi"],
    "Data Visualization": ["data visualization", "matplotlib", "seaborn", "plotly", "d3"],
    "ETL": ["etl", "data pipeline", "data pipelines"],
    # Backend / web
    "REST APIs": ["rest", "rest api", "rest apis", "restful apis", "restful", "api development"],
    "FastAPI": ["fastapi"],
    "Flask": ["flask"],
    "Django": ["django"],
    "Node.js": ["node.js", "nodejs", "node"],
    "React": ["react", "react.js", "reactjs"],
    "Next.js": ["next.js", "nextjs"],
    "GraphQL": ["graphql"],
    # Cloud / infra
    "AWS": ["aws", "amazon web services", "s3", "ec2", "lambda", "sagemaker"],
    "GCP": ["gcp", "google cloud", "bigquery", "vertex ai"],
    "Azure": ["azure"],
    "Docker": ["docker", "containers", "containerization"],
    "Kubernetes": ["kubernetes", "k8s"],
    "CI/CD": ["ci/cd", "ci cd", "github actions", "jenkins", "continuous integration"],
    "Terraform": ["terraform"],
    "Linux": ["linux", "unix"],
    "Git": ["git", "github", "gitlab", "version control"],
    # Databases
    "MongoDB": ["mongodb", "mongo"],
    "Redis": ["redis"],
    "Vector Databases": ["vector database", "vector databases", "vector db", "pinecone", "weaviate", "faiss", "pgvector", "chroma"],
    # Practices
    "Agile": ["agile", "scrum"],
    "Unit Testing": ["unit testing", "pytest", "unittest", "test-driven"],
    "System Design": ["system design", "distributed systems"],
}

# Short aliases are risky ("go", "r", "ts", "node", "rest"): only match them as whole
# tokens, and for the riskiest ones require a nearby tech context.
_AMBIGUOUS = {"js", "ts", "node", "rest", "ml", "torch", "s3", "lambda", "rag", "gpt", "claude"}


_ALIASES = [(alias, skill) for skill, aliases in SKILLS.items() for alias in aliases]
_WORD = frozenset("abcdefghijklmnopqrstuvwxyz0123456789")


def _count(alias: str, text: str, lower: str) -> int:
    """How often the alias stands on its own. Plain text search: this runs on thousands of job posts."""
    n, size = 0, len(alias)
    tech_only = alias in _AMBIGUOUS and alias not in {"ml", "s3", "js", "ts"}
    i = lower.find(alias)
    while i >= 0:
        end = i + size
        if (i and lower[i - 1] in _WORD) or (end < len(lower) and lower[end] in _WORD):
            i = lower.find(alias, i + 1)
            continue
        # "rest" and "node" are common English words; require them to be
        # written the way tech writing usually writes them.
        if not tech_only or text[i:end] != lower[i:end]:
            n += 1
        i = lower.find(alias, end)
    return n


def _lower(text: str) -> str:
    """Lowercase, one letter for one letter, so positions match the original text."""
    low = text.lower()
    return low if len(low) == len(text) else "".join(c if len(c.lower()) != 1 else c.lower() for c in text)


def aliases_in(text: str) -> list[tuple[str, str]]:
    """Skill names that appear somewhere in the text. Pass them on when looking at its lines one by one."""
    lower = _lower(text)
    return [(a, s) for a, s in _ALIASES if a in lower]


def extract_skills(text: str, among: list[tuple[str, str]] | None = None) -> dict[str, int]:
    """Return {canonical_skill: mention_count} found in text."""
    found: dict[str, int] = {}
    if not text:
        return found
    lower = _lower(text)
    for alias, skill in _ALIASES if among is None else among:
        if alias in lower:
            n = _count(alias, text, lower)
            if n:
                found[skill] = found.get(skill, 0) + n
    return found
