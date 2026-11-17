-- Enable PostGIS and pgvector extensions for TravelMate AI
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS postgis;
-- pgvector is enabled when available in the image
DO $$
BEGIN
    CREATE EXTENSION IF NOT EXISTS vector;
EXCEPTION
    WHEN OTHERS THEN
        RAISE NOTICE 'pgvector extension not pre-installed in base image; skipping automatic creation.';
END
$$;
