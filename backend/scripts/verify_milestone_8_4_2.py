"""
Milestone 8.4.2: Infrastructure Functional Verification Script.

Tests:
1. PostgreSQL 16 connectivity, PostGIS 3.4 spatial queries, and pgvector operations.
2. Redis 7.2 connectivity, auth, basic key-value, Pub/Sub, and Streams.
3. Protected database safety invariant checks.

All test artifacts created in databases/caches are explicitly cleaned up.
"""

import hashlib
import json
import os
import sys
import time
from pathlib import Path

# Paths
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
ENV_INFRA_PATH = ROOT_DIR / ".env.infrastructure"
PROTECTED_DB_PATH = BACKEND_DIR / "travelmate_dev.db"

EXPECTED_DB_SHA256 = "fc21c630aac202972a564961dafe0dc64cacb3d3793e80f7fa8d810d4f9629a6"
EXPECTED_DB_SIZE = 200704


def verify_protected_db() -> bool:
    if not PROTECTED_DB_PATH.exists():
        print("[-] Protected DB does not exist!")
        return False
    size = PROTECTED_DB_PATH.stat().st_size
    h = hashlib.sha256()
    with open(PROTECTED_DB_PATH, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    actual_sha = h.hexdigest().lower()

    if size != EXPECTED_DB_SIZE:
        print(f"[-] PROTECTED DB SIZE MISMATCH: expected {EXPECTED_DB_SIZE}, got {size}")
        return False
    if actual_sha != EXPECTED_DB_SHA256:
        print(f"[-] PROTECTED DB SHA256 MISMATCH: expected {EXPECTED_DB_SHA256}, got {actual_sha}")
        return False

    print(f"[+] Protected DB Invariant PASS: size={size} bytes, sha256={actual_sha}")
    return True


def load_env_infra():
    env_vars = {}
    if ENV_INFRA_PATH.exists():
        with open(ENV_INFRA_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env_vars[k.strip()] = v.strip().strip("'\"")
    return env_vars


def test_redis():
    print("\n--- Phase 6: Redis Functional Verification ---")
    import redis

    env = load_env_infra()
    host = "127.0.0.1"
    port = int(env.get("INFRA_REDIS_PORT", 6379))
    password = env.get("INFRA_REDIS_PASSWORD", None)

    r = redis.Redis(host=host, port=port, password=password, decode_responses=True)

    # 1. Ping
    pong = r.ping()
    assert pong is True, f"Ping failed: {pong}"
    print("[+] Redis PING: PASS (received PONG)")

    # Info version
    info = r.info("server")
    redis_version = info.get("redis_version", "unknown")
    print(f"[+] Redis Version: {redis_version}")
    assert redis_version.startswith("7.2"), f"Expected Redis 7.2.x, got {redis_version}"

    # 2. Key-Value & Expiry
    k = "infra_test:kv_test"
    r.set(k, "travelmate_redis_val")
    val = r.get(k)
    assert val == "travelmate_redis_val", f"GET mismatch: {val}"
    r.expire(k, 100)
    ttl = r.ttl(k)
    assert ttl > 0, f"TTL failed: {ttl}"

    cnt_k = "infra_test:counter"
    r.set(cnt_k, 0)
    c1 = r.incr(cnt_k)
    c2 = r.incr(cnt_k)
    assert c1 == 1 and c2 == 2, f"INCR failed: {c1}, {c2}"
    print("[+] Redis SET / GET / EXPIRE / INCR: PASS")

    # 3. Pub/Sub Multi-Client
    channel_name = "infra_test:channel"
    sub_client = redis.Redis(host=host, port=port, password=password, decode_responses=True)
    pubsub = sub_client.pubsub()
    pubsub.subscribe(channel_name)

    # Wait for subscription confirmation
    sub_confirmed = False
    for _ in range(10):
        msg = pubsub.get_message(timeout=1.0)
        if msg and msg["type"] == "subscribe":
            sub_confirmed = True
            break
        time.sleep(0.1)
    assert sub_confirmed, "Subscription confirmation failed"

    test_payload = json.dumps({"event": "WAR_ROOM_ACTION", "action": "VOTE_CAST", "trip_id": "test-123"})
    r.publish(channel_name, test_payload)

    received_msg = None
    for _ in range(10):
        msg = pubsub.get_message(timeout=1.0)
        if msg and msg["type"] == "message":
            received_msg = msg["data"]
            break
        time.sleep(0.1)

    assert received_msg == test_payload, f"PubSub message mismatch: {received_msg}"
    pubsub.unsubscribe(channel_name)
    pubsub.close()
    sub_client.close()
    print("[+] Redis Pub/Sub Two-Client Broadcast: PASS (verified message round-trip)")

    # 4. Redis Streams (XADD / XREAD / XLEN)
    stream_k = "infra_test:stream"
    id1 = r.xadd(stream_k, {"event": "SESSION_JOIN", "user": "leader"})
    id2 = r.xadd(stream_k, {"event": "SESSION_LEAVE", "user": "leader"})
    stream_len = r.xlen(stream_k)
    assert stream_len == 2, f"Stream length mismatch: {stream_len}"

    entries = r.xread({stream_k: "0-0"}, count=5)
    assert len(entries) == 1 and len(entries[0][1]) == 2, f"XREAD failed: {entries}"
    print(f"[+] Redis Streams (XADD, XLEN, XREAD): PASS ({stream_len} entries processed)")

    # Cleanup test keys
    r.delete(k, cnt_k, stream_k)
    r.close()
    print("[+] Redis Test Keys Cleanup: PASS")
    return True


def test_postgres():
    print("\n--- Phase 5: PostgreSQL, PostGIS & pgvector Verification ---")
    import psycopg

    env = load_env_infra()
    host = "127.0.0.1"
    port = int(env.get("INFRA_POSTGRES_PORT", 5432))
    user = env.get("INFRA_POSTGRES_USER", "travelmate_dev")
    password = env.get("INFRA_POSTGRES_PASSWORD", "")
    dbname = env.get("INFRA_POSTGRES_DB", "travelmate_infra_dev")

    conn_str = f"host={host} port={port} user={user} password={password} dbname={dbname}"
    with psycopg.connect(conn_str) as conn:
        with conn.cursor() as cur:
            # 1. Version check
            cur.execute("SELECT version();")
            ver = cur.fetchone()[0]
            print(f"[+] PostgreSQL Version: {ver.split(',')[0]}")
            assert "PostgreSQL 16" in ver, f"Expected PostgreSQL 16, got {ver}"

            # 2. Extensions check
            cur.execute("SELECT extname, extversion FROM pg_extension ORDER BY extname;")
            extensions = {row[0]: row[1] for row in cur.fetchall()}
            print(f"[+] Installed extensions: {list(extensions.keys())}")
            assert "postgis" in extensions, "postgis extension missing!"
            assert "vector" in extensions, "vector extension missing!"
            print(f"    - PostGIS version: {extensions['postgis']}")
            print(f"    - pgvector version: {extensions['vector']}")

            # 3. PostGIS spatial functions
            cur.execute("""
                SELECT
                    ST_Distance(
                        ST_SetSRID(ST_MakePoint(-9.1393, 38.7223), 4326)::geography,
                        ST_SetSRID(ST_MakePoint(-9.2160, 38.6916), 4326)::geography
                    ) AS distance_meters,
                    ST_DWithin(
                        ST_SetSRID(ST_MakePoint(-9.1393, 38.7223), 4326)::geography,
                        ST_SetSRID(ST_MakePoint(-9.2160, 38.6916), 4326)::geography,
                        10000
                    ) AS within_10km;
            """)
            dist, within = cur.fetchone()
            print(f"[+] PostGIS Distance (Lisbon - Belem): {dist:.2f} m, Within 10km: {within}")
            assert 7400 < dist < 7600, f"Unexpected distance: {dist}"
            assert within is True, "Expected within 10km to be True"

            # 4. pgvector vector operations & indexing
            cur.execute("""
                SELECT
                    ('[1,2,3]'::vector <=> '[1,2,4]'::vector) AS cosine_dist,
                    ('[1,2,3]'::vector <-> '[1,2,4]'::vector) AS l2_dist,
                    ('[1,2,3]'::vector <#> '[1,2,4]'::vector) AS inner_prod;
            """)
            c_dist, l2, ip = cur.fetchone()
            print(f"[+] pgvector Operators: cosine={c_dist:.6f}, L2={l2:.1f}, InnerProd={ip:.1f}")
            assert abs(l2 - 1.0) < 1e-5, f"L2 mismatch: {l2}"

            # 5. Schema test with GIST + HNSW
            cur.execute("BEGIN;")
            cur.execute("""
                CREATE TEMPORARY TABLE _infra_verify_tbl (
                    id uuid primary key default uuid_generate_v4(),
                    geom geometry(Point, 4326),
                    vec vector(3)
                );
                CREATE INDEX _idx_geom ON _infra_verify_tbl USING GIST (geom);
                CREATE INDEX _idx_vec ON _infra_verify_tbl USING hnsw (vec vector_cosine_ops);
                INSERT INTO _infra_verify_tbl (geom, vec)
                VALUES (ST_SetSRID(ST_MakePoint(-9.1393, 38.7138), 4326), '[0.1, 0.2, 0.3]');
            """)
            cur.execute("SELECT id, ST_AsText(geom), vec FROM _infra_verify_tbl;")
            row = cur.fetchone()
            assert row is not None, "Failed to query temporary schema table"
            print(f"[+] PostGIS GIST + pgvector HNSW Indexing in Transaction: PASS (ID: {row[0]})")
            cur.execute("ROLLBACK;")

    print("[+] PostgreSQL, PostGIS & pgvector Functional Verification: 100% PASS")
    return True


if __name__ == "__main__":
    assert verify_protected_db(), "Safety check failed!"
    test_postgres()
    test_redis()
    assert verify_protected_db(), "Post-verification safety check failed!"
    print("\n=======================================================")
    print("ALL INFRASTRUCTURE FUNCTIONAL TESTS COMPLETED AND PASSED")
    print("=======================================================")
