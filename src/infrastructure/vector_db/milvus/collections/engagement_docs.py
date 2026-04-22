from __future__ import annotations
from pymilvus import CollectionSchema, FieldSchema, DataType, Collection, utility

COLLECTION_NAME = "engagement_docs"


def get_schema() -> CollectionSchema:
    fields = [
        FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
        FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=1024),
        FieldSchema(name="chunk_text", dtype=DataType.VARCHAR, max_length=65535),
        FieldSchema(name="lead_id", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="prospect_id", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="domain", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="company_name", dtype=DataType.VARCHAR, max_length=512),
        FieldSchema(name="doc_type", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="doc_date", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="participants", dtype=DataType.VARCHAR, max_length=512),
        FieldSchema(name="sentiment", dtype=DataType.VARCHAR, max_length=32),
        FieldSchema(name="outcome", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="chunk_index", dtype=DataType.INT64),
        FieldSchema(name="chunk_total", dtype=DataType.INT64),
    ]
    return CollectionSchema(fields=fields, description="Engagement document sliding-window chunks")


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
    for field in ["lead_id", "prospect_id", "domain", "doc_type", "sentiment", "outcome"]:
        collection.create_index(field_name=field)
    collection.load()
    return collection
