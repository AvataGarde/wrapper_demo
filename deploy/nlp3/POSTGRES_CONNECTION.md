# nlp3 PostgreSQL Connection

This database is local to the nlp3 deployment at:

```text
/LOCAL2/thz501/gatekeeper
```

Current connection values:

```text
host: 127.0.0.1
port: 55432
database: gatekeeper
user: thz501
password: <stored in /LOCAL2/thz501/gatekeeper/.env; do not commit plaintext>
```

The same values are stored in the remote `.env` file. The database is not
exposed through the public Streamlit/Cloudflare dashboard URL.

Important authentication note:

- The role password is set.
- The remote `db/postgres/pg_hba.conf` currently uses local `trust`
  authentication for loopback connections.
- Enforcing password authentication locally would require changing
  `pg_hba.conf` to `scram-sha-256` or `md5` and reloading PostgreSQL.

Important schema note:

- The conda PostgreSQL build on nlp3 does not include pgvector.
- The deployed `schema.sql` uses `double precision[]` instead of `vector(384)`.
- The original pgvector schema is preserved as `schema_pgvector_original.sql`.
- Ordinary run/source tables are initialized. DB embedding-cache writes that
  explicitly cast to `::vector` still need pgvector or a compatibility patch.

Public objects in the `public` schema:

```text
BASE TABLE	answers
BASE TABLE	batches
BASE TABLE	cited_sources
BASE TABLE	embedding_cache
BASE TABLE	metrics_run
BASE TABLE	metrics_weekly
BASE TABLE	queries
BASE TABLE	raw_responses
BASE TABLE	reasoning_steps
BASE TABLE	run_configs
BASE TABLE	runs
BASE TABLE	searched_sources
BASE TABLE	source_documents
BASE TABLE	source_embedding_2d
BASE TABLE	source_enrichments
BASE TABLE	source_metrics
BASE TABLE	source_occurrence_enrichments
BASE TABLE	source_occurrences
BASE TABLE	source_pool_metrics
BASE TABLE	source_relevance_metrics
BASE TABLE	source_selection_metrics
VIEW	v_run_qa
VIEW	v_run_sources
VIEW	v_source_enrichments
```
