from __future__ import annotations
from pymilvus import CollectionSchema, FieldSchema, DataType, Collection, utility

COLLECTION_NAME = "jd_embeddings"


def get_schema() -> CollectionSchema:
    fields = [
        FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
        FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=1024),
        FieldSchema(name="chunk_text", dtype=DataType.VARCHAR, max_length=65535),
        FieldSchema(name="prospect_id", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="lead_id", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="domain", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="company_name", dtype=DataType.VARCHAR, max_length=512),
        FieldSchema(name="section", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="seniority", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="domain_area", dtype=DataType.VARCHAR, max_length=128),
        FieldSchema(name="tech_stack_tags", dtype=DataType.VARCHAR, max_length=1024),
        FieldSchema(name="urgency", dtype=DataType.BOOL),
        FieldSchema(name="created_at", dtype=DataType.VARCHAR, max_length=64),
    ]
    return CollectionSchema(fields=fields, description="Job description section embeddings")


def create_collection() -> Collection:
    if utility.has_collection(COLLECTION_NAME):
        return Collection(COLLECTION_NAME)

    schema = get_schema()
    collection = Collection(name=COLLECTION_NAME, schema=schema)
    # HNSW index on embedding vector
    collection.create_index(
        field_name="embedding",
        index_params={
            "metric_type": "IP",
            "index_type": "HNSW",
            "params": {"M": 16, "efConstruction": 200},
        },
    )
    # Scalar indexes for pre-filtering
    for field in ["prospect_id", "lead_id", "domain", "section", "seniority", "domain_area", "urgency"]:
        collection.create_index(field_name=field)
    collection.load()
    return collection
