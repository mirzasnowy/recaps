"""Read-only comparison of two quiescent Recaps databases and their referenced objects.

Run from apps/api with uv run python ../../scripts/verify-migration.py.
No record values, object names, credentials or hashes are printed.
"""

import hashlib
import os
from contextlib import closing

import psycopg
from psycopg import sql


def snapshot(db):
    db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
    db.execute("SET LOCAL row_security = off")
    db.execute("SET LOCAL TIME ZONE 'UTC'")
    db.execute("SET LOCAL DateStyle = 'ISO, YMD'")
    db.execute("SET LOCAL extra_float_digits = 3")
    db.execute("SET LOCAL search_path = pg_catalog")
    tables = {}
    for name, kind in db.execute(
        "SELECT relname, relkind FROM pg_class WHERE relnamespace = 'public'::regnamespace "
        "AND relkind IN ('r','S','p') ORDER BY relname"
    ).fetchall():
        identifier = sql.Identifier("public", name)
        if kind == "S":
            tables[name] = db.execute(
                sql.SQL("SELECT last_value, is_called FROM {}").format(identifier)
            ).fetchone()
            continue
        digest = hashlib.sha256()
        count = 0
        with db.cursor(name="verify_copy") as rows:
            rows.execute(
                sql.SQL(
                    "SELECT sha256(convert_to(row_to_json(r)::text, 'UTF8')) AS h FROM {} r ORDER BY h"
                ).format(identifier)
            )
            for (value,) in rows:
                digest.update(value)
                count += 1
        tables[name] = count, digest.digest()
    if (
        not {"alembic_version", "users", "meetings", "transcript_segments"}
        <= tables.keys()
    ):
        raise ValueError("incomplete schema")
    keys = db.execute(
        "SELECT audio_key FROM public.meetings WHERE audio_key IS NOT NULL "
        "UNION SELECT audio_key FROM public.cloud_notes WHERE audio_key IS NOT NULL "
        "UNION SELECT file_key FROM public.documents WHERE file_key IS NOT NULL"
    )
    return tables, {key for (key,) in keys}


def storage(prefix):
    import boto3
    from botocore.config import Config

    endpoint = os.environ[prefix + "_S3_ENDPOINT"]
    if not endpoint.startswith("https://"):
        raise ValueError("TLS required")
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name=os.environ[prefix + "_S3_REGION"],
        aws_access_key_id=os.environ[prefix + "_S3_ACCESS_KEY"],
        aws_secret_access_key=os.environ[prefix + "_S3_SECRET_KEY"],
        config=Config(signature_version="s3v4", retries={"max_attempts": 2}),
    ), os.environ[prefix + "_S3_BUCKET"]


def object_hash(store, key):
    client, bucket = store
    obj = client.get_object(Bucket=bucket, Key=key)
    digest = hashlib.sha256()
    length = 0
    with closing(obj["Body"]) as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
            length += len(block)
    if length != obj["ContentLength"] or length == 0:
        raise ValueError("truncated object")
    return digest.digest()


def main():
    with (
        psycopg.connect(os.environ["SOURCE_DSN"]) as src,
        psycopg.connect(os.environ["TARGET_DSN"]) as dst,
    ):
        # Different database names are required even when using two SSH tunnels.
        if src.info.dbname == dst.info.dbname:
            raise ValueError("use a separately named restore target")
        tables, keys = snapshot(src)
        if (tables, keys) != snapshot(dst):
            raise ValueError("database mismatch")
    if keys:
        source, target = storage("SOURCE"), storage("TARGET")
        for key in keys:
            if object_hash(source, key) != object_hash(target, key):
                raise ValueError("object mismatch")
    print(f"Matched {len(tables)} tables/sequences and {len(keys)} referenced objects")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - never print DSNs, SQL values or object keys
        raise SystemExit(
            f"STOP migration verification failed ({type(exc).__name__})"
        ) from None
