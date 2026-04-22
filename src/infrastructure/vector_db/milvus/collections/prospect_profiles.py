from __future__ import annotations
from pymilvus import Collection, utility
from src.infrastructure.vector_db.milvus.collections.lead_profiles import get_schema, create_indexes

COLLECTION_NAME = "prospect_profiles"


def create_collection() -> Collection:
    """
    Create or load the prospect_profiles collection.

    Uses the same schema as lead_profiles (including sparse_embedding field)
    since both collections store category-based intelligence report chunks
    with identical field structure.
    """
    if utility.has_collection(COLLECTION_NAME):
        return Collection(COLLECTION_NAME)

    schema = get_schema()
    collection = Collection(
        name=COLLECTION_NAME,
        schema=schema,
        description="Prospect intelligence category embeddings",
    )
    create_indexes(collection)
    collection.load()
    return collection
