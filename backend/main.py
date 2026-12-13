import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# 嚴格對齊 V6.5 藍圖：引入五大核心路由 (新增 props 擴充兵器庫)
from backend.routers import auth, economy, internal, betting, props

app = FastAPI(title="CasinOYS V6.5 Backend")

origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
extra_origins = os.getenv("CORS_ORIGINS", "")
if extra_origins:
    origins.extend(
        o.strip().rstrip("/")
        for o in extra_origins.split(",")
        if o.strip()
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 統一在此處掛載 /api 前綴
app.include_router(auth.router, prefix="/api")     # 創世重置與認證
app.include_router(economy.router, prefix="/api")  # 經濟命脈與天賦
app.include_router(props.router, prefix="/api")    # 擴充兵器庫 (Props System)
app.include_router(internal.router, prefix="/api") # 血月引擎與雙預言機結算
app.include_router(betting.router, prefix="/api")  # 盤口與盲盒路由

@app.get("/", tags=["System"])
async def root_status():
    """根路徑狀態端點"""
    return {
        "status": "online",
        "service": "CasinOYS V6.5 Backend",
        "health": "/api/health",
    }

@app.get("/api/health", tags=["System"])
async def health_check():
    """系統健康檢查端點"""
    return {
        "status": "online",
        "system": "CasinOYS V6.5 Stateless Backend (Props & Dual-Oracle Edition)",
        "defense_level": "Maximum",
        "note": "All 5 core routers (Auth, Economy, Props, Betting, Internal) deployed."
    }