"""Edit one's own profile after the onboarding (CS 2, package P). FR-3, FR-3a, FR-3b.

The same rules as in the registration (``ProfileIn``): full name, programme from the list,
semester 1-20, at least one track and language. Tier counts are never accepted; the server
derives them from the internship firms (FR-3b), as when the account was created.
"""

from fastapi import APIRouter

from app.api.auth import me_out
from app.auth import CurrentUser
from app.db import DbSession, ReleasingRoute
from app.models import Profile
from app.schemas import MeOut, ProfileIn, ProfileOut

router = APIRouter(tags=["profile"], route_class=ReleasingRoute)


@router.put("/me/profile")
def update_profile(body: ProfileIn, user: CurrentUser, db: DbSession) -> MeOut:
    """Replace the whole profile with what the student confirmed on the profile page."""
    data = ProfileOut.model_validate(body.model_dump(mode="json")).model_dump(mode="json")
    profile = db.get(Profile, user.id)
    if profile is None:  # every confirmed account has one; kept safe for old test data
        profile = Profile(student_id=user.id, **data)
        db.add(profile)
    else:
        for field, value in data.items():
            setattr(profile, field, value)
    db.commit()
    return me_out(user, profile)
