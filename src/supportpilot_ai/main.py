from fastapi import FastAPI

app = FastAPI(title="SupportPilot AI", version="0.0.1")


@app.get("/api/v1/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
