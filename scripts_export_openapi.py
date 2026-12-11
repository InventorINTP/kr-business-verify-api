"""FastAPI 앱에서 openapi.yaml 생성 (코드와 스펙 불일치 방지)."""
import yaml

from app.main import app

spec = app.openapi()
spec["servers"] = [{"url": "https://YOUR-RENDER-SERVICE.onrender.com", "description": "Production (교체 필요)"}]
with open("openapi.yaml", "w", encoding="utf-8") as f:
    yaml.safe_dump(spec, f, allow_unicode=True, sort_keys=False)
print("wrote openapi.yaml")
