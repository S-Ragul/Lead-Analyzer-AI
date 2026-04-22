from src.infrastructure.vector_db.milvus.collections.lead_profiles import create_collection as create_lead_profiles
from src.infrastructure.vector_db.milvus.collections.prospect_profiles import create_collection as create_prospect_profiles
from src.infrastructure.vector_db.milvus.collections.jd_embeddings import create_collection as create_jd_embeddings
from src.infrastructure.vector_db.milvus.collections.engagement_docs import create_collection as create_engagement_docs
from src.infrastructure.vector_db.milvus.collections.company_profiles import create_collection as create_company_profiles


def initialize_all_collections() -> None:
    """Create all 5 Milvus collections if they don't exist. Called at app startup."""
    create_lead_profiles()
    create_prospect_profiles()
    create_jd_embeddings()
    create_engagement_docs()
    create_company_profiles()
