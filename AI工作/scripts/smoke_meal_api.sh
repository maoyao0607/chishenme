set -euo pipefail
export APP_ENV=local
export DATABASE_URL=mysql+pymysql://offline:offline@127.0.0.1:1/meal_offline
export PYTHONPATH=code/backend
.venv/Scripts/python.exe - <<'PY'
from fastapi.testclient import TestClient
from app.main import create_app

with TestClient(create_app()) as client:
    health = client.get('/api/v1/health')
    assert health.status_code == 200 and health.json()['environment'] == 'local'
    ready = client.get('/api/v1/ready')
    assert ready.status_code == 503 and ready.json()['error']['code'] == 'DATABASE_UNAVAILABLE'
    docs = client.get('/openapi.json')
    assert docs.status_code == 200
    print(f"Health returned 200, unavailable database returned 503, {len(docs.json()['paths'])} paths in local OpenAPI")
PY
