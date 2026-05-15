from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.routers import economy, internal, betting, user

app = FastAPI(title="CasinOYS V5 Backend")

# --- 跨來源資源共用 (CORS) 防禦設定 ---
# 允許本地端 Next.js (Port 3000) 與未來 Vercel 網域存取
origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    # "https://your-production-domain.vercel.app", # 未來上線時取消註解並填入網域
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# -----------------------------------

# 統一在此處掛載 /api 前綴。完美對接 Vercel Serverless 與 Next.js Proxy
app.include_router(economy.router, prefix="/api")
app.include_router(internal.router, prefix="/api")
app.include_router(betting.router, prefix="/api") # 盤口與盲盒路由
app.include_router(user.router, prefix="/api")

@app.get("/api/health", tags=["System"])
async def health_check():
    """系統健康檢查端點"""
    return {
        "status": "online",
        "system": "CasinOYS V5.0 Stateless Backend (Vercel Edition)",
        "defense_level": "Maximum",
        "note": "Global routing standardization and CORS deployed."
    }