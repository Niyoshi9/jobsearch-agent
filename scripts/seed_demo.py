"""Seed ~20 synthetic jobs so the app runs without network access to job boards.
Usage: python -m scripts.seed_demo"""
from app import db
from app.ingest.normalize import RawJob
from app.ingest.pipeline import embed_pending, ingest_jobs

J = [
    ("Backend Engineer Intern", "Acme AI", "Bangalore, India", False, "Python FastAPI PostgreSQL internship. Stipend INR 40000/month. Build REST APIs, write SQL, ship to production with Docker."),
    ("Junior Python Developer", "Kiwi Labs", "Remote - India", True, "0-1 years experience. Python, Django, REST APIs, PostgreSQL. Fully remote team, paid, mentorship."),
    ("Unpaid Backend Intern", "Shady Co", "Remote", True, "Unpaid internship for exposure. Python scripting and basic backend tasks."),
    ("Senior Backend Engineer", "ScaleUp", "Bangalore, India", False, "7+ years. Go, Kafka, Kubernetes, distributed systems. Lead a team of five."),
    ("ML Engineer Intern", "Vector Works", "Gurugram, India", False, "Embeddings, RAG pipelines, LLM evals, Python, PyTorch. Paid internship, on-site or remote."),
    ("Staff Frontend Engineer", "PixelForge", "Remote - Worldwide", True, "React, TypeScript, Next.js. 8+ years of experience. Design systems."),
    ("Data Engineer", "DataNest", "Hyderabad, India", False, "Spark, Airflow, SQL, Python, dbt. 2-4 years experience. Build batch pipelines on AWS."),
    ("Software Development Engineer Intern", "CloudCart", "Gurugram, India", False, "Java or Python, SQL, REST APIs, AWS. 2 month paid internship with PPO."),
    ("Backend Developer (Python)", "Remotely Inc", "Remote - Worldwide", True, "Python, FastAPI, Redis, PostgreSQL, Docker. 1-3 years. Remote-first, salary 40000-60000 USD."),
    ("DevOps Engineer", "InfraHub", "Pune, India", False, "Terraform, Kubernetes, AWS, CI/CD, Linux. 3+ years."),
    ("Android Developer", "AppWave", "Bangalore, India", False, "Kotlin, Android SDK, REST APIs. 2+ years."),
    ("AI Engineer - LLM Agents", "AgentCo", "Remote - Worldwide", True, "Build LLM agents with tool use, RAG, embeddings, Python, evals. 2+ years. Salary 90000-130000 USD."),
    ("Product Designer", "PixelForge", "Remote - Worldwide", True, "Figma, user research, prototyping. 3+ years."),
    ("Junior Data Analyst", "Insightly", "Mumbai, India", False, "SQL, Python, pandas, dashboards. 0-2 years. Paid, on-site."),
    ("Full Stack Intern", "LaunchPad", "Remote - India", True, "React, Node.js, PostgreSQL, TypeScript. Paid internship, 3 months."),
    ("Backend Engineer", "FinTrust", "Bangalore, India", False, "Java, Spring, MySQL, Kafka. 3-5 years in payments."),
    ("Search Engineer", "FindIt", "Remote - Worldwide", True, "Elasticsearch, ranking, embeddings, Python, relevance evaluation. 3+ years. Salary 100000-150000 USD."),
    ("Graduate Software Engineer", "Kiwi Labs", "Bangalore, India", False, "New grad role. Python or Go, SQL, Docker, AWS. 0-1 years. Hybrid."),
    ("Security Engineer", "SafeNet", "Delhi, India", False, "Pen testing, Linux, Python scripting. 3+ years."),
    ("Prompt Engineering Intern", "AgentCo", "Remote - India", True, "LLM prompting, structured outputs, Python, evals. Paid internship, 2 months."),
]

if __name__ == "__main__":
    db.init_db()
    raws = [RawJob("demo", str(i), t, co, d, loc, rem, f"https://example.com/jobs/{i}") for i, (t, co, loc, rem, d) in enumerate(J, 1)]
    print(ingest_jobs("demo", raws), "embedded:", embed_pending())
