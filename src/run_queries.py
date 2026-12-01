"""Run the sql/*.sql files against BigQuery and save each result to outputs/.

Every query reads the public GA4 sample export and is billed to your own
project (GCP_PROJECT_ID in .env). Each file is dry-run first to report the
bytes it will scan, and every real run carries a hard byte cap so a mistake
cannot run up a bill.

Usage:
    uv run python src/run_queries.py --dry-run          # estimate only
    uv run python src/run_queries.py                    # run everything
    uv run python src/run_queries.py --only 03          # files starting 03
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from google.cloud import bigquery

ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = ROOT / "sql"
OUT_DIR = ROOT / "outputs"
SCOPES = ["https://www.googleapis.com/auth/bigquery"]

# Full coverage of ga4_obfuscated_sample_ecommerce.
DEFAULT_START = "20201101"
DEFAULT_END = "20210131"


def get_client(project: str) -> bigquery.Client:
    """Use Application Default Credentials if present, else a browser login."""
    import google.auth
    from google.auth.exceptions import DefaultCredentialsError

    try:
        creds, _ = google.auth.default(scopes=SCOPES)
    except DefaultCredentialsError:
        import pydata_google_auth

        # Opens a browser window for you to sign in; the token is cached in
        # ~/.config/pydata/ so this only happens once.
        creds = pydata_google_auth.get_user_credentials(SCOPES)
    return bigquery.Client(project=project, credentials=creds)


def job_config(start: str, end: str, **kwargs) -> bigquery.QueryJobConfig:
    return bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("start_suffix", "STRING", start),
            bigquery.ScalarQueryParameter("end_suffix", "STRING", end),
        ],
        **kwargs,
    )


def main() -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--project", default=os.getenv("GCP_PROJECT_ID"))
    ap.add_argument("--only", help="run only files whose name starts with this")
    ap.add_argument("--start", default=DEFAULT_START, help="YYYYMMDD")
    ap.add_argument("--end", default=DEFAULT_END, help="YYYYMMDD")
    ap.add_argument("--dry-run", action="store_true", help="estimate bytes, run nothing")
    ap.add_argument("--max-gb", type=float, default=20.0, help="hard cap per query")
    args = ap.parse_args()

    if not args.project or args.project == "your-project-id":
        print("Set GCP_PROJECT_ID in .env (copy .env.example) or pass --project.")
        return 2

    files = sorted(p for p in SQL_DIR.glob("*.sql") if not p.name.startswith("_"))
    if args.only:
        files = [p for p in files if p.name.startswith(args.only)]
    if not files:
        print("No matching SQL files.")
        return 2

    client = get_client(args.project)
    OUT_DIR.mkdir(exist_ok=True)
    cap = int(args.max_gb * 1e9)
    failures = 0

    for path in files:
        sql = path.read_text()
        try:
            dry = client.query(
                sql, job_config=job_config(args.start, args.end, dry_run=True, use_query_cache=False)
            )
            est = f"{dry.total_bytes_processed / 1e9:.2f} GB"
        except Exception as exc:  # scripts with temp functions may not support dry runs
            est = f"unknown ({type(exc).__name__})"

        if args.dry_run:
            print(f"{path.name:<36} would scan {est}")
            continue

        print(f"{path.name:<36} scanning ~{est} ...", end=" ", flush=True)
        try:
            job = client.query(sql, job_config=job_config(args.start, args.end, maximum_bytes_billed=cap))
            df = job.to_dataframe(create_bqstorage_client=False)
        except Exception as exc:
            failures += 1
            print(f"FAILED\n    {exc}")
            continue
        # Session-level extracts are too large to keep as CSV; small summary
        # tables stay CSV so they diff readably in git.
        # BigQuery DATE arrives as the db-dtypes 'dbdate' extension type, which
        # other readers can't load back from Parquet; store plain datetimes.
        for col in df.columns:
            if str(df[col].dtype) in ("dbdate", "dbtime"):
                df[col] = pd.to_datetime(df[col].astype(str))
        if len(df) > 20_000:
            out = OUT_DIR / f"{path.stem}.parquet"
            df.to_parquet(out, index=False)
        else:
            out = OUT_DIR / f"{path.stem}.csv"
            df.to_csv(out, index=False)
        billed = (job.total_bytes_billed or 0) / 1e9
        print(f"{len(df):,} rows, billed {billed:.2f} GB -> {out.relative_to(ROOT)}")

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
