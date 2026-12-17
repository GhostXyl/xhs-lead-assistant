import json
import os
import platform
import time
import uuid
from pathlib import Path

import psycopg


ROOT = Path(__file__).resolve().parents[1]


def database_name(url: str) -> str:
    return url.rsplit("/", 1)[-1].split("?", 1)[0]


def main() -> None:
    url = os.getenv("DATABASE_URL", "")
    if "capacity" not in database_name(url):
        raise SystemExit("Capacity checks require a dedicated *capacity* database")
    connection_url = url.replace("postgresql+psycopg://", "postgresql://")
    started = time.perf_counter()
    with psycopg.connect(connection_url) as connection:
        with connection.cursor() as cursor:
            ids = {key: str(uuid.uuid4()) for key in ("org", "user", "source", "batch")}
            cursor.execute(
                "INSERT INTO organizations (id,public_id,name,status,created_at) VALUES (%s,%s,%s,'active',now())",
                (ids["org"], ids["org"], "Capacity synthetic org"),
            )
            cursor.execute(
                "INSERT INTO users (id,org_id,email,password_hash,role,status,version,created_at,updated_at) VALUES (%s,%s,%s,%s,'admin','active',1,now(),now())",
                (ids["user"], ids["org"], "capacity@example.invalid", "synthetic-not-usable"),
            )
            cursor.execute(
                """INSERT INTO data_sources (id,org_id,name,publisher,mode,source_type,acquisition_method,allowed_use,commercial_use,automation_allowed,personal_data,enabled,version,created_at,updated_at)
                VALUES (%s,%s,'Capacity fixture','AI Sales','demo','synthetic','generated','testing','allowed',false,'none',true,1,now(),now())""",
                (ids["source"], ids["org"]),
            )
            cursor.execute(
                """INSERT INTO import_batches (id,org_id,source_id,created_by,original_filename,storage_path,media_type,file_sha256,mapping,status,counts,errors,version,created_at,updated_at)
                VALUES (%s,%s,%s,%s,'capacity.csv','capacity.csv','text/csv',%s,'{}','completed','{}','[]',1,now(),now())""",
                (ids["batch"], ids["org"], ids["source"], ids["user"], uuid.uuid4().hex + uuid.uuid4().hex),
            )
            cursor.execute(
                """INSERT INTO companies (id,org_id,legal_name,normalized_name,country_code,region,website,status,version,created_at,updated_at)
                SELECT gen_random_uuid(),%s,'容量企业_'||g,'容量企业_'||g,'CN',CASE WHEN g%%2=0 THEN '北京市' ELSE '上海市' END,NULL,'active',1,now(),now() FROM generate_series(1,50000) g""",
                (ids["org"],),
            )
            cursor.execute(
                """INSERT INTO raw_records (id,batch_id,source_record_key,payload,payload_sha256,acquired_at,location)
                SELECT gen_random_uuid(),%s,'CAP-'||g,jsonb_build_object('sequence',g),repeat(md5(g::text),2),now(),jsonb_build_object('row',g) FROM generate_series(1,200000) g""",
                (ids["batch"],),
            )
            cursor.execute(
                """WITH numbered AS (SELECT id,row_number() OVER (ORDER BY created_at) rn FROM companies WHERE org_id=%s)
                INSERT INTO leads (id,org_id,company_id,origin,status,version,created_at,updated_at)
                SELECT gen_random_uuid(),%s,c.id,'prospecting','candidate',1,now(),now() FROM generate_series(1,100000) g JOIN numbered c ON c.rn=(g%%50000)+1""",
                (ids["org"], ids["org"]),
            )
            cursor.execute(
                """WITH numbered AS (SELECT id,company_id,row_number() OVER (ORDER BY created_at) rn FROM leads WHERE org_id=%s)
                INSERT INTO interactions (id,org_id,lead_id,company_id,type,direction,metadata_safe,occurred_at)
                SELECT gen_random_uuid(),%s,l.id,l.company_id,'note','internal','{}',now() FROM generate_series(1,200000) g JOIN numbered l ON l.rn=(g%%100000)+1""",
                (ids["org"], ids["org"]),
            )
            timings = []
            for _ in range(30):
                query_started = time.perf_counter()
                cursor.execute("SELECT id FROM companies WHERE org_id=%s AND status='active' ORDER BY created_at DESC LIMIT 50", (ids["org"],))
                cursor.fetchall()
                timings.append((time.perf_counter() - query_started) * 1000)
            counts = {}
            for table, expected in (("companies", 50000), ("raw_records", 200000), ("leads", 100000), ("interactions", 200000)):
                cursor.execute(f"SELECT count(*) FROM {table}")
                actual = cursor.fetchone()[0]
                if actual != expected:
                    raise RuntimeError(f"{table}: expected {expected}, got {actual}")
                counts[table] = actual
        connection.commit()
    timings.sort()
    report = {
        "counts": counts,
        "query_p95_ms": round(timings[int(len(timings) * 0.95) - 1], 3),
        "total_elapsed_seconds": round(time.perf_counter() - started, 3),
        "hardware": {"platform": platform.platform(), "machine": platform.machine(), "cpu_count": os.cpu_count(), "python": platform.python_version()},
    }
    (ROOT / "var").mkdir(exist_ok=True)
    (ROOT / "var" / "capacity.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
