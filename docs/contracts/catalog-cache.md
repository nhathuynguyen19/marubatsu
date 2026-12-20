# Catalog / cache contract (stage 0)
Postgres is source of truth; RAM CatalogCache and client cache are
replicas. Every content mutation bumps edited_at monotonically,
updates RAM write-through, and appears in delta. Counts are dynamic.
Hard-delete tombstones are process-local: after restart, count
comparison must force full reload. Guest lookup/study must refresh
from delta without manual cache clearing.
