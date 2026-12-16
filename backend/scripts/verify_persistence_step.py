"""
Milestone 8.4.2: Infrastructure Persistence Verification Helper.

Supports two actions:
--write: Writes canary records to PostgreSQL and Redis.
--verify: Verifies canary records survived container restart, then drops/deletes them.
"""

import argparse
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
ENV_INFRA_PATH = ROOT_DIR / ".env.infrastructure"


def load_env():
    env_vars = {}
    if ENV_INFRA_PATH.exists():
        with open(ENV_INFRA_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env_vars[k.strip()] = v.strip().strip("'\"")
    return env_vars


def stage_write():
    import psycopg
    import redis

    env = load_env()

    # PostgreSQL write
    pg_host = "127.0.0.1"
    pg_port = int(env.get("INFRA_POSTGRES_PORT", 5432))
    pg_user = env.get("INFRA_POSTGRES_USER", "travelmate_dev")
    pg_pass = env.get("INFRA_POSTGRES_PASSWORD", "")
    pg_db = env.get("INFRA_POSTGRES_DB", "travelmate_infra_dev")

    conn_str = f"host={pg_host} port={pg_port} user={pg_user} password={pg_pass} dbname={pg_db}"
    with psycopg.connect(conn_str) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS _infra_persistence_check (
                    id serial primary key,
                    canary_name text not null,
                    secret_token text not null,
                    created_at timestamp default now()
                );
            """)
            cur.execute("""
                INSERT INTO _infra_persistence_check (canary_name, secret_token)
                VALUES ('docker_infra_volume_test', 'token_abc123_persist');
            """)
        conn.commit()
    print("[+] PostgreSQL persistence canary written to table _infra_persistence_check")

    # Redis write
    r_host = "127.0.0.1"
    r_port = int(env.get("INFRA_REDIS_PORT", 6379))
    r_pass = env.get("INFRA_REDIS_PASSWORD", None)

    r = redis.Redis(host=r_host, port=r_port, password=r_pass, decode_responses=True)
    r.set("_infra_redis_persistence_key", "canary_redis_aof_test")
    val = r.get("_infra_redis_persistence_key")
    assert val == "canary_redis_aof_test", f"Redis write failed: {val}"
    r.close()
    print("[+] Redis persistence canary written to key _infra_redis_persistence_key")


def stage_verify():
    import psycopg
    import redis

    env = load_env()

    # PostgreSQL verify
    pg_host = "127.0.0.1"
    pg_port = int(env.get("INFRA_POSTGRES_PORT", 5432))
    pg_user = env.get("INFRA_POSTGRES_USER", "travelmate_dev")
    pg_pass = env.get("INFRA_POSTGRES_PASSWORD", "")
    pg_db = env.get("INFRA_POSTGRES_DB", "travelmate_infra_dev")

    conn_str = f"host={pg_host} port={pg_port} user={pg_user} password={pg_pass} dbname={pg_db}"
    with psycopg.connect(conn_str) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT canary_name, secret_token FROM _infra_persistence_check;")
            rows = cur.fetchall()
            assert len(rows) == 1, f"Expected 1 persisted row, got {len(rows)}"
            assert rows[0][0] == "docker_infra_volume_test", f"Name mismatch: {rows[0][0]}"
            assert rows[0][1] == "token_abc123_persist", f"Token mismatch: {rows[0][1]}"
            print(f"[+] PostgreSQL Data Persistence VERIFIED across restart: {rows[0]}")

            # Clean up
            cur.execute("DROP TABLE _infra_persistence_check;")
        conn.commit()
    print("[+] PostgreSQL temporary test table cleaned up")

    # Redis verify
    r_host = "127.0.0.1"
    r_port = int(env.get("INFRA_REDIS_PORT", 6379))
    r_pass = env.get("INFRA_REDIS_PASSWORD", None)

    r = redis.Redis(host=r_host, port=r_port, password=r_pass, decode_responses=True)
    val = r.get("_infra_redis_persistence_key")
    assert val == "canary_redis_aof_test", f"Redis persistence failed: {val}"
    print(f"[+] Redis Data Persistence VERIFIED across restart: '{val}'")

    # Clean up
    r.delete("_infra_redis_persistence_key")
    r.close()
    print("[+] Redis temporary persistence key cleaned up")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()

    if args.write:
        stage_write()
    elif args.verify:
        stage_verify()
    else:
        print("Specify --write or --verify")
        sys.exit(1)
