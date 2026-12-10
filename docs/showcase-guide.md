# Showcase guide

A simple recording script. Every command below runs on a clean machine with Docker and
Python 3.12. Use demo values only — never show `.env`, keys, tokens or `.local/` on camera.

## 1. The approval demo

```bash
python scripts/demo.py
```

Show these lines as they appear:

```text
PASS  Unknown host rejected
PASS  Approval tool boundary
PASS  Invalid version rejected
PASS  Plan submitted
PASS  Unapproved deployment blocked
PASS  Operator CLI approval
PASS  Approved deployment blocked
PASS  Changed plan invalidates approval
PASS  Stale hash blocked
PASS  Operator rejection
PASS  Report artifacts: 4 schema-validated JSON reports
Demo passed.
```

Open the generated `data/demo-*/` folder and show the four validated reports.

## 2. The agent contract

```bash
docker build -t patch-management-agent .
docker run -d --name pa-demo -p 9000:9000 \
  -e AGENT_DATA_DIR=/data \
  -e NOYAU_URL=http://host.docker.internal:8000 \
  patch-management-agent
python scripts/agent_smoke.py --url http://localhost:9000 \
  --tenant demo-tenant --key demo-key
```

Expected:

```text
health: ok, version=1.0.0
config-schema: ok, 2 fields
activate: ok
status: running
exchange/notify: ok
deactivate: ok, data_purged=True
```

On Linux, add `--add-host=host.docker.internal:host-gateway` to `docker run`.

## 3. The Noyau

Reset first:

```bash
docker rm -f noyau-db pa-demo
```

Start PostgreSQL and the Noyau (from the teacher archive):

```bash
docker run -d --name noyau-db \
  -e POSTGRES_USER=saas_user -e POSTGRES_PASSWORD=saas_pass \
  -e POSTGRES_DB=plateforme_agents -p 55432:5432 postgres:16

# in the extracted Noyau folder
python -m venv .venv
.venv\Scripts\activate          # Linux: source .venv/bin/activate
pip install -r requirements.txt
set DATABASE_URL=postgresql+psycopg2://saas_user:saas_pass@localhost:55432/plateforme_agents
set JWT_SECRET_KEY=local-dev-secret-change-me-0123456789
uvicorn app.main:app --port 8000
python scripts/create_admin.py
```

`http://localhost:8000/healthz` must answer `{"status":"ok"}`.

Start our agent:

```bash
docker build -t patch-management-agent .
docker run -d --name pa-demo -p 9000:9000 \
  -e AGENT_DATA_DIR=/data \
  -e NOYAU_URL=http://host.docker.internal:8000 \
  patch-management-agent
```

Submit it (the adapter is required; the raw manifest returns 422):

```bash
python scripts/submit_agent.py --kernel http://localhost:8000 \
  --base-url http://localhost:9000
```

Expected:

```text
HTTP 200
"status": "in_review"
```

Open `http://localhost:8000/admin`, log in, certify and publish the agent. Then create a
company account (`/inscription`), open `/catalogue`, subscribe to **Patch Management
Agent**.

Expected: the subscription is `active` — the Noyau called `/tenant/activate` successfully.

## 4. Status, alert and purge

Use the company id and tenant key shown in the database or the account page:

```bash
curl -H "X-Tenant-Id: <company_id>" \
     -H "Authorization: Bearer <tenant_api_key>" \
     http://localhost:9000/tenant/<company_id>/status

curl -X POST http://localhost:8000/webhooks/agent-events \
  -H "X-Tenant-Id: <company_id>" \
  -H "Authorization: Bearer <tenant_api_key>" \
  -H "Content-Type: application/json" \
  -d '{"event_type":"patch_demo","severity":"medium","data":{"packages":3}}'
```

Expected: `state: running`; webhook `status: ok` with an event id.

Cancel the subscription from `/mon-compte`.

Expected: `Souscription annulée`; the tenant status is rejected and
`/data/tenants/<hash>` is gone from the agent container.

Show the negative case: posting `agent.manifest.json` raw returns **422**; the adapter must
be used.

## 5. Closing shot

Show `plan.md` (all sprints 100%), the latest `docs/validation.md` entry, the `v1.2.1` tag
and the repository URL.

## Recording checklist

- 1080p, terminal font at least 16, light or dark theme consistent.
- Clear the terminal before each section.
- Never scroll through `.env`, `agent-data/`, `data/`, tenant keys or passwords.
- Use only the demo passwords above.
- If the admin already exists, delete `noyau-db` and recreate it for a clean run.
