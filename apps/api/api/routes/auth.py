from fastapi import APIRouter, Depends

from api.auth import AuthenticatedUser, get_current_user

router = APIRouter(prefix="/auth")


@router.get("/me")
async def get_me(current_user: AuthenticatedUser = Depends(get_current_user)):
    """Returns the authenticated user's identity and role."""
    return {
        "id": current_user.id,
        "email": current_user.email,
        "role": current_user.role,
        "is_admin": current_user.is_admin,
    }
