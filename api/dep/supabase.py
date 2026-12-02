from supabase import create_client, Client
from fastapi import HTTPException, Header, status
from dotenv import load_dotenv
import os

from schemas.user_schema import UserModel

load_dotenv("dev.env")

url: str = os.getenv("SUPABASE_URL")
key: str = os.getenv("SUPABASE_ANON_KEY")
service_key: str | None = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

# users client - token validation / optional user-scoped writes
_supabase_client = create_client(url, key)

# public reads - no admin control nessseary
_public_client = create_client(url, key)

# bypasses RLS for trusted server-side writes after app-level auth checks
_service_client: Client | None = (
    create_client(url, service_key) if service_key else None
)

async def get_user(auth: str | None = Header(default=None, alias="Authorization")):
    if auth is None or "undefined" in auth:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="You tried to do something only a verifed user is capabale of doing. If this is incorrect please log out and log back in to fix it."
        )
    # remove Bearer
    try:
        token = str((auth.split(" ", 1)[1]))
        user = _supabase_client.auth.get_user(token)
        return UserModel(
            id=user.user.id,
            aud=user.user.aud,
            role=user.user.role,
            email=user.user.email,
            email_confirmed_at=str(user.user.email_confirmed_at),
            created_at=str(user.user.created_at),
            updated_at=str(user.user.updated_at),
            is_anonymous=user.user.is_anonymous or False
        )
    except Exception as e:
        raise HTTPException(status_code = status.HTTP_401_UNAUTHORIZED, detail = "Invalid Token")

def get_supabase(authorization: str | None = Header(default=None, alias="Authorization")):
    if not authorization:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing token.")
    token = authorization.replace("Bearer ", "")
    # Fresh client so the user JWT is applied reliably for RLS-scoped writes
    client = create_client(url, key)
    client.postgrest.auth(token)
    return client

def get_supabase_service() -> Client:
    """Server client that bypasses RLS. Requires SUPABASE_SERVICE_ROLE_KEY in dev.env."""
    if _service_client is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Review updates require SUPABASE_SERVICE_ROLE_KEY in api/dev.env "
                "(Supabase Dashboard → Project Settings → API → service_role)."
            ),
        )
    return _service_client

# call this in Depend() API calls
def get_supabase_public() -> Client:
    return _public_client