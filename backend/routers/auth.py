from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from core.database import get_db
from core.auth import hash_password, verify_password, create_access_token, get_current_agent
from models.agent import Agent
from schemas.agent import AgentCreate, AgentOut, Token

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=AgentOut, status_code=201)
async def register(data: AgentCreate, db: AsyncSession = Depends(get_db)):
    # Check username taken
    result = await db.execute(select(Agent).where(Agent.username == data.username))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Username already taken")

    result = await db.execute(select(Agent).where(Agent.email == data.email))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email already registered")

    agent = Agent(
        username=data.username,
        email=data.email,
        full_name=data.full_name,
        hashed_password=hash_password(data.password),
        is_admin=data.is_admin,
    )
    db.add(agent)
    await db.commit()
    await db.refresh(agent)
    return agent


@router.post("/login", response_model=Token)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Agent).where(Agent.username == form_data.username))
    agent = result.scalar_one_or_none()

    if not agent or not verify_password(form_data.password, agent.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    if not agent.is_active:
        raise HTTPException(status_code=403, detail="Account disabled")

    token = create_access_token({"sub": str(agent.id)})
    return Token(
        access_token=token,
        token_type="bearer",
        agent=AgentOut.model_validate(agent),
    )


@router.get("/me", response_model=AgentOut)
async def me(current_agent: Agent = Depends(get_current_agent)):
    return current_agent
