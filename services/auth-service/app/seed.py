from sqlalchemy.orm import Session

from app.config import settings
from app.models import Role, User
from app.security import hash_password


def seed_default_admin(db: Session) -> None:
    existing = db.query(User).filter(User.email == settings.DEFAULT_ADMIN_EMAIL.lower()).first()
    if existing:
        return

    admin_role = db.query(Role).filter(Role.name == "IAM_Admin").first()
    if not admin_role:
        return

    admin_user = User(
        email=settings.DEFAULT_ADMIN_EMAIL.lower(),
        password_hash=hash_password(settings.DEFAULT_ADMIN_PASSWORD),
        role_id=admin_role.id,
        custom_permission_product=admin_role.permission_product,
        is_active=True,
    )
    db.add(admin_user)
    db.commit()