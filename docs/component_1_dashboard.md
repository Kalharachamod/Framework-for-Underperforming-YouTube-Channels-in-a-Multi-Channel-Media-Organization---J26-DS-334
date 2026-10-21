# Component 1 dashboard: owned-channel collection status and portfolio

The Component 1 pages in the shared UI (`/c1/*`) show only real data from the
`c1` schema, and only the owned Derana channels. No model results are shown,
because none exist yet.

| Page | Route | Data |
|---|---|---|
| Data Collection | `/c1/collection` | Last nightly run (start, end, status), next run "02:00 Asia/Colombo (planned)", Derana channels and videos tracked, snapshots per collection day |
| Channel Portfolio | `/c1/portfolio` | Per Derana channel: latest subscribers, total views, video count, views per subscriber, change since the previous snapshot, 60-day trend line |
| Model & Methodology | `/c1/methodology` | Static description of the planned method, a planned timeline, and "Results in development – no model results yet" |

Every number carries "As of <time> Asia/Colombo · YouTube Data API v3 · collected
nightly". The old mock-up paths `/c1/growth-prediction`, `/c1/growth-evaluation`
and `/c1/niche-pooling` (and `/growth-prediction`, `/growth-evaluation`) redirect
to these pages.

## Data path and access control

```
browser ──VITE_API_URL──▶ FastAPI /api/v1/component-1/{collection,channels}
          Component1Service ── C1_DASHBOARD_DB_URL (login c1_dashboard_reader) ──▶
          c1.dashboard_channel_latest · c1.dashboard_channel_daily · c1.dashboard_collection_runs
```

- `research/component_1/sql/006_dashboard_reader.sql` creates the login role
  `c1_dashboard_reader` (no superuser, create, inherit, replication or RLS-bypass
  rights; connection limit 5) and three views owned by `c1_owner`. The views are
  `security_barrier = true, security_invoker = false`, like the model views, so
  the reader needs SELECT on the views only and never on a base table.
- Each view starts from the same `owned` filter: the channel is `owned` in an
  approved cohort, has no other role in any cohort, and its organization is not
  holdout. No channel name or id is written in the SQL.
- The reader is granted `USAGE ON SCHEMA c1`, `SELECT` on the three views and
  `CONNECT`. Nothing else: no base table, no `training_observations` or
  `evaluation_observations`, no run summary or failure code.
- The backend uses `C1_DASHBOARD_DB_URL`, never `SUPABASE_DB_URL`. It accepts only
  the user `c1_dashboard_reader` (or the pooler form
  `c1_dashboard_reader.<project-ref>`) with `sslmode=require` or `verify-full` and
  no other URL options. Each request runs in one read-only transaction with
  `statement_timeout = 5s`, checks `current_user`, and rolls back. Results are
  cached for 5 minutes. Without the variable both endpoints answer
  `configured: false` and the pages say so. Database errors become a 503 with a
  generic message; driver messages are never returned or logged.

## Endpoints (read-only)

`GET /api/v1/component-1/collection`

```json
{"configured": true, "message": null, "as_of": "<timestamp>", "source": "YouTube Data API v3 · collected nightly",
 "schedule": {"local_time": "02:00", "timezone": "Asia/Colombo", "label": "02:00 Asia/Colombo (planned)",
              "next_run_at": "<timestamp>", "basis": "planned"},
 "last_run": {"collection_date": "<date>", "scheduled_for": "<ts>", "started_at": "<ts>", "ended_at": "<ts|null>", "status": "complete"},
 "totals": {"owned_channels": 0, "owned_videos_tracked": 0},
 "days": [{"collection_date": "<date>", "status": "complete", "channel_snapshots": 0, "video_snapshots": 0}]}
```

`GET /api/v1/component-1/channels`

```json
{"configured": true, "message": null, "as_of": "<timestamp>", "source": "YouTube Data API v3 · collected nightly",
 "channels": [{"channel_id": "UC…", "channel_name": "…", "observed_at": "<ts>", "subscribers": 0, "total_views": 0,
               "video_count": 0, "views_per_subscriber": 0.0, "previous_observed_at": "<ts>",
               "subscribers_change": 0, "views_change": 0, "videos_tracked": 0,
               "trend": [{"day": "<date>", "subscribers": 0, "views": 0}]}]}
```

The next run time is computed from the planned 02:00 Asia/Colombo schedule
(`basis: "planned"`); the real scheduler is outside the `c1` schema.

## Run order (you run each step yourself)

State on 2026-10-21: 000–004 applied in Supabase on 20 Oct 2026, cohort
`component_1_derana_vs_cm` 0.3.0 approved and enabled, first nightly run on
21 Oct 2026, 005 not run (so `postgres` can still `SET ROLE c1_owner`).

1. **Apply 006.** In the Supabase SQL Editor (as `postgres`) run
   `research/component_1/sql/006_dashboard_reader.sql`. It runs three
   transactions: role, views and grants as `c1_owner`, CONNECT. It fails if the
   role or a view already exists; do not edit it to work around that.
2. **Create a password in a private file outside the repository** (PowerShell):

   ```powershell
   $bytes = New-Object byte[] 32
   [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
   -join ($bytes | ForEach-Object { $_.ToString('x2') }) | Set-Content -NoNewline -Encoding ascii C:\Users\acer\c1_dashboard_pw.txt
   ```

   This is 64 lowercase hex characters, so it needs no URL encoding.
3. **Compute a SCRAM-SHA-256 verifier locally** with the Python standard library
   (from the repository root). Only the verifier is printed; the password never
   leaves the file:

   ```powershell
   $env:C1_PW_FILE = 'C:\Users\acer\c1_dashboard_pw.txt'
   @'
   import base64, hashlib, hmac, os, pathlib
   password = pathlib.Path(os.environ["C1_PW_FILE"]).read_text(encoding="ascii").strip().encode()
   salt, iterations = os.urandom(16), 4096
   salted = hashlib.pbkdf2_hmac("sha256", password, salt, iterations)
   client_key = hmac.new(salted, b"Client Key", "sha256").digest()
   server_key = hmac.new(salted, b"Server Key", "sha256").digest()
   b64 = lambda b: base64.b64encode(b).decode()
   print(f"SCRAM-SHA-256${iterations}:{b64(salt)}${b64(hashlib.sha256(client_key).digest())}:{b64(server_key)}")
   '@ | .venv\Scripts\python.exe -I -
   Remove-Item Env:C1_PW_FILE
   ```

4. **Set the verifier** in the Supabase SQL Editor (paste the whole printed line):

   ```sql
   ALTER ROLE c1_dashboard_reader PASSWORD 'SCRAM-SHA-256$4096:…';
   ```

   The server stores the verifier as given; the plain password is never sent.
5. **Test the login through the session pooler** with Docker psql, running the
   read-only verify script as the reader:

   ```powershell
   $env:PGPASSWORD = (Get-Content -Raw C:\Users\acer\c1_dashboard_pw.txt).Trim()
   $verify = (Resolve-Path research/component_1/sql/006_verify_dashboard_reader.sql).Path
   try {
     docker run --rm -e PGPASSWORD --mount "type=bind,source=$verify,target=/check/006_verify_dashboard_reader.sql,readonly" postgres:17 `
       psql "host=aws-0-ap-southeast-1.pooler.supabase.com port=5432 dbname=postgres user=c1_dashboard_reader.kbukuimdsnlcmtkozzuh sslmode=require" `
       -v ON_ERROR_STOP=1 -x -f /check/006_verify_dashboard_reader.sql
   } finally {
     Remove-Item Env:PGPASSWORD
   }
   ```

   Expect `login_role = c1_dashboard_reader`, `c1_usage_expected_true = t`,
   `c1_create_expected_false = f`, `db_create_expected_false = f`,
   `c1_selectable_expected_dashboard_views_only` listing exactly the three
   `dashboard_*` views, `c1_writable_expected_0 = 0`, and `owned_channels = 18`.
   Review `db_temp_review` (PUBLIC TEMP, a known platform default) and
   `other_schemas_readable_review` (any schema readable through PUBLIC grants).
6. **Configure the backend.** Add this line to your local root `.env` yourself:

   ```text
   C1_DASHBOARD_DB_URL=postgresql://c1_dashboard_reader.kbukuimdsnlcmtkozzuh:<password>@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=require
   ```

7. Start the API (`.venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000`)
   and the frontend (`cd frontend; npm run dev`), then open
   `http://localhost:5173/c1/collection`.
8. Optional, later: `005_revoke_owner_membership.sql` removes `postgres`'s
   `c1_owner` membership; re-grant it with `002a1` before any later C1 change.

## Validation (2026-10-21)

- Offline: `tests/component_1/test_c1_dashboard_sql_static.py` (006 text checks,
  including the owned rule applied to the 004 seed: exactly the 18 owned channels),
  `tests/component_1/test_c1_dashboard_api.py` (fake connection; psycopg.connect
  blocked), `tests/component_1/test_c1_no_competitor_exposure.py` (dashboard
  source names no non-owned channel), and `frontend/tests/component1.test.tsx`
  (mocked API).
- Disposable PostgreSQL 17.11 (`--network none`, no published port), Supabase-like
  non-superuser `postgres`: 000–004, cohort approve/enable, 006, password set
  from a stdlib SCRAM verifier, synthetic history for one owned and one non-owned
  channel (`tests/component_1/edge_collection/integration/dashboard_reader_seed.sql`).
  Logged in as `c1_dashboard_reader` over TLS (non-TLS and wrong-password logins
  refused), `dashboard_reader_checks.sql` confirmed: SELECT denied on
  `c1.channels`, `organizations`, `cohort_channels`, `videos`,
  `channel_stats_history`, `video_stats_history`, `collection_runs`,
  `collection_work`, `training_observations`, `evaluation_observations`; the
  views return the 18 owned channels with only the owned channel observed, the
  correct change since the previous snapshot, and run counts of owned snapshots
  only. `006_verify_dashboard_reader.sql` listed exactly the three views as
  selectable and nothing writable. The container was removed.

## Limits

- `sslmode=require` encrypts but does not verify the server certificate.
  Future improvement: `sslmode=verify-full` with the Supabase CA certificate
  (the backend already accepts it).
- The reader still receives anything granted to PUBLIC elsewhere, such as
  PUBLIC TEMP; see `db_temp_review` and `other_schemas_readable_review`.
- Static text tests do not prove PostgreSQL behaviour; the container check does,
  for PostgreSQL 17.11, not for the live Supabase pooler.
- YouTube rounds public subscriber counts, so subscriber changes are often 0 or
  step-like. A change is measured against the previous snapshot, which is not
  always the previous day. "Videos tracked" counts videos admitted by the
  collector, not each channel's full catalogue.
- Run status describes the whole nightly run. Snapshot counts cover owned
  channels only.
