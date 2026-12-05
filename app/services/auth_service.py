import bcrypt
import secrets
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.pg_models import User, APIKey
from app.schemas.user_schemas import UserCreate
from app.core.security import hash_api_key

def hash_password(password: str) -> str:
    pwd_bytes = password.encode('utf-8')
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(pwd_bytes, salt)
    return hashed.decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(
            plain_password.encode('utf-8'),
            hashed_password.encode('utf-8')
        )
    except Exception:
        return False

def generate_raw_api_key() -> str:
    # Generates a token like sk_gtwy_f1a2b3c4...
    return f"sk_gtwy_{secrets.token_hex(20)}"

async def create_user_with_key(db: AsyncSession, user_in: UserCreate, rate_limit: int = 50) -> tuple:
    """
    Creates a new user, hashes their password, and automatically generates their first API key.
    Returns (User, raw_api_key)
    """
    # Check if user already exists
    query = select(User).where(User.email == user_in.email)
    result = await db.execute(query)
    existing_user = result.scalars().first()
    if existing_user:
        raise ValueError("A user with this email already exists.")

    # Create user
    hashed_pwd = hash_password(user_in.password)
    db_user = User(
        email=user_in.email,
        hashed_password=hashed_pwd,
        is_active=True
    )
    db.add(db_user)
    await db.flush() # Populate the user.id without committing yet

    # Generate and hash API key
    raw_key = generate_raw_api_key()
    hashed_key = hash_api_key(raw_key)

    db_key = APIKey(
        hashed_key=hashed_key,
        user_id=db_user.id,
        rate_limit=rate_limit,
        is_active=True
    )
    db.add(db_key)
    
    await db.commit()
    await db.refresh(db_user)
    
    return db_user, raw_key

async def create_api_key_for_user(db: AsyncSession, user_id: int, rate_limit: int = 50) -> str:
    """
    Generates and saves a new API Key for an existing user.
    Returns the raw API key.
    """
    raw_key = generate_raw_api_key()
    hashed_key = hash_api_key(raw_key)

    db_key = APIKey(
        hashed_key=hashed_key,
        user_id=user_id,
        rate_limit=rate_limit,
        is_active=True
    )
    db.add(db_key)
    await db.commit()
    return raw_key