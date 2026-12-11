import os

NTS_BASE_URL = os.getenv(
    "NTS_BASE_URL", "https://api.odcloud.kr/api/nts-businessman/v1"
)
NTS_SERVICE_KEY = os.getenv("NTS_SERVICE_KEY", "")  # data.go.kr 일반 인증키(Decoding)
PROXY_SECRET = os.getenv("RAPIDAPI_PROXY_SECRET", "")  # 비어 있으면 인증 비활성(로컬 개발용)
CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "1800"))  # 국세청 갱신주기 30분
UPSTREAM_TIMEOUT = float(os.getenv("UPSTREAM_TIMEOUT", "8"))
MAX_BATCH = 100  # 국세청 1회 호출 한도
