from __future__ import annotations
from pymilvus import CollectionSchema, FieldSchema, DataType, Collection, utility

COLLECTION_NAME = "company_profiles"


def get_schema() -> CollectionSchema:
    fields = [
        FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
        FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=1024),
        FieldSchema(name="chunk_text", dtype=DataType.VARCHAR, max_length=65535),
        FieldSchema(name="domain", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="company_name", dtype=DataType.VARCHAR, max_length=512),
        FieldSchema(name="page_url", dtype=DataType.VARCHAR, max_length=2048),
        FieldSchema(name="section_heading", dtype=DataType.VARCHAR, max_length=512),
        FieldSchema(name="industry", dtype=DataType.VARCHAR, max_length=128),
        FieldSchema(name="company_size_range", dtype=DataType.VARCHAR, max_length=32),
        FieldSchema(name="region", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="scraped_at", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="chunk_index", dtype=DataType.INT64),
    ]
    return CollectionSchema(fields=fields, description="Scraped company website section chunks")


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
    for field in ["domain", "industry", "company_size_range", "region"]:
        collection.create_index(field_name=field)
    collection.load()
    return collection
