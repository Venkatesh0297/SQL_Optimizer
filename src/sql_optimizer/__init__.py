"""AI-powered SQL optimizer for Snowflake.

Pipeline stages:
    extract  -> pull slow queries from QUERY_HISTORY into S3
    analyze  -> LLM (AWS Bedrock) diagnoses each query and proposes a fix
    test     -> rewritten queries are validated for correctness + speed
    track    -> results and credits saved are written back to Snowflake
"""

__version__ = "1.0.0"
