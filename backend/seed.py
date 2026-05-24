"""
Run this once after first docker-compose up to create demo agents.
Usage: docker exec livesupport_api python seed.py
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from core.database import AsyncSessionLocal, engine, Base
from core.auth import hash_password
from models.agent import Agent
from sqlalchemy import select
import models  # noqa


async def seed():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    demo_agents = [
        {
            "username": "admin",
            "email": "admin@livesupport.dev",
            "full_name": "Admin Agent",
            "password": "admin123",
            "is_admin": True,
        },
        {
            "username": "priya",
            "email": "priya@livesupport.dev",
            "full_name": "Priya Perera",
            "password": "agent123",
            "is_admin": False,
        },
        {
            "username": "kasun",
            "email": "kasun@livesupport.dev",
            "full_name": "Kasun Silva",
            "password": "agent123",
            "is_admin": False,
        },
    ]

    async with AsyncSessionLocal() as db:
        for data in demo_agents:
            result = await db.execute(
                select(Agent).where(Agent.username == data["username"])
            )
            if result.scalar_one_or_none():
                print(f"Agent '{data['username']}' already exists, skipping.")
                continue

            agent = Agent(
                username=data["username"],
                email=data["email"],
                full_name=data["full_name"],
                hashed_password=hash_password(data["password"]),
                is_admin=data["is_admin"],
            )
            db.add(agent)
            print(f"Created agent: {data['username']} / {data['password']}")

        await db.commit()
    print("\nSeed complete.")


if __name__ == "__main__":
    asyncio.run(seed())
