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


def _pattern(alias: str) -> re.Pattern[str]:
    # Word-ish boundaries that also work for c++, ci/cd, node.js
    escaped = re.escape(alias)
    return re.compile(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", re.IGNORECASE)


_COMPILED: dict[str, list[tuple[str, re.Pattern[str]]]] = {
    skill: [(a, _pattern(a)) for a in aliases] for skill, aliases in SKILLS.items()
}


def extract_skills(text: str) -> dict[str, int]:
    """Return {canonical_skill: mention_count} found in text."""
    found: dict[str, int] = {}
    if not text:
        return found
    lower = text.lower()
    for skill, pats in _COMPILED.items():
        count = 0
        for alias, pat in pats:
            if alias not in lower:  # plain substring check first: far cheaper than the regex
                continue
            hits = pat.findall(text)
            if not hits:
                continue
            if alias in _AMBIGUOUS:
                # "rest" and "node" are common English words; require them to be
                # written the way tech writing usually writes them.
                hits = [h for h in hits if h != h.lower() or alias in {"ml", "s3", "js", "ts"}]
            count += len(hits)
        if count:
            found[skill] = count
    return found
