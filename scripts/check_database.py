import asyncio

from supportpilot_ai.infrastructure.database import build_engine, ping_database


async def main() -> None:
    engine = build_engine()
    try:
        await ping_database(engine)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
