from __future__ import annotations
from pymilvus import (
    CollectionSchema,
    FieldSchema,
    DataType,
    Collection,
    utility,
)

COLLECTION_NAME = "lead_profiles"


def get_schema() -> CollectionSchema:
    fields = [
        FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
        FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=1024),
        FieldSchema(name="sparse_embedding", dtype=DataType.SPARSE_FLOAT_VECTOR),
        FieldSchema(name="chunk_text", dtype=DataType.VARCHAR, max_length=65535),
        FieldSchema(name="lead_id", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="prospect_id", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="category", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="domain", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="company_name", dtype=DataType.VARCHAR, max_length=512),
        FieldSchema(name="industry", dtype=DataType.VARCHAR, max_length=128),
        FieldSchema(name="company_size_range", dtype=DataType.VARCHAR, max_length=32),
        FieldSchema(name="region", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="country", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="stage", dtype=DataType.VARCHAR, max_length=32),
        FieldSchema(name="opportunity_score", dtype=DataType.INT64),
        FieldSchema(name="confidence", dtype=DataType.FLOAT),
        FieldSchema(name="has_jd", dtype=DataType.BOOL),
        FieldSchema(name="jd_domain_area", dtype=DataType.VARCHAR, max_length=128),
        FieldSchema(name="jd_seniority", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="tech_stack_tags", dtype=DataType.VARCHAR, max_length=1024),
        FieldSchema(name="data_sources", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="analyzed_at", dtype=DataType.VARCHAR, max_length=64),
    ]
    return CollectionSchema(fields=fields, description="Lead intelligence category embeddings")


def create_collection() -> Collection:
    if utility.has_collection(COLLECTION_NAME):
        return Collection(COLLECTION_NAME)

    schema = get_schema()
    collection = Collection(name=COLLECTION_NAME, schema=schema)
    create_indexes(collection)
    collection.load()
    return collection


def create_indexes(collection: Collection) -> None:
    # HNSW index on dense embedding vector
    collection.create_index(
        field_name="embedding",
        index_params={
            "metric_type": "IP",
            "index_type": "HNSW",
            "params": {"M": 16, "efConstruction": 200},
        },
    )
    # Sparse inverted index on sparse embedding vector
    collection.create_index(
        field_name="sparse_embedding",
        index_params={
            "metric_type": "IP",
            "index_type": "SPARSE_INVERTED_INDEX",
            "params": {"drop_ratio_build": 0.2},
        },
    )
    # Scalar indexes for pre-filtering
    for field in [
        "lead_id", "prospect_id", "category", "domain", "industry",
        "company_size_range", "region", "country", "stage",
        "has_jd", "jd_domain_area", "jd_seniority",
    ]:
        collection.create_index(field_name=field)
