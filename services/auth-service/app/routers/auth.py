from uuid import UUID
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Permission, Role, User
from app.responses import error_response, success_response
from app.schemas import (
    CreateStaffUserRequest,
    LoginRequest,
    RegisterRequest,
    UpdatePermissionRequest,
)
from app.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["Auth & IAM"])


def _serialize_user(user: User) -> dict:
    return {
        "id": str(user.id),
        "email": user.email,
        "role_id": user.role_id,
        "role_name": user.role.name if user.role else None,
        "perm_product": str(int(user.custom_permission_product)),
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_customer(payload: RegisterRequest, db: Session = Depends(get_db)):
    normalized_email = payload.email.lower().strip()
    if db.query(User).filter(User.email == normalized_email).first():
        return error_response(
            message="Email đã được đăng ký trong hệ thống",
            error_code="EMAIL_ALREADY_EXISTS",
            status_code=status.HTTP_409_CONFLICT,
        )

    customer_role = db.query(Role).filter(Role.name == "Customer").first()
    if not customer_role:
        return error_response(
            message="Không tìm thấy vai trò Customer trong cơ sở dữ liệu",
            error_code="ROLE_NOT_FOUND",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    new_user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        role_id=customer_role.id,
        custom_permission_product=customer_role.permission_product,
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return success_response(
        data=_serialize_user(new_user),
        message="Đăng ký tài khoản khách hàng thành công",
        status_code=status.HTTP_201_CREATED,
    )


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    normalized_email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == normalized_email).first()

    if not user or not verify_password(payload.password, user.password_hash):
        return error_response(
            message="Email hoặc mật khẩu không chính xác",
            error_code="INVALID_CREDENTIALS",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_active:
        return error_response(
            message="Tài khoản đã bị vô hiệu hóa",
            error_code="ACCOUNT_DISABLED",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    perm_int = int(user.custom_permission_product)
    token = create_access_token(
        user_id=str(user.id),
        email=user.email,
        role_id=user.role_id,
        perm_product=perm_int,
    )

    return success_response(
        data={
            "access_token": token,
            "token_type": "bearer",
            "user": _serialize_user(user),
        },
        message="Đăng nhập thành công",
    )

@router.get("/users")
def list_users(db: Session = Depends(get_db)):
    users = db.query(User).order_by(User.created_at.desc()).all()
    return success_response(
        data=[_serialize_user(u) for u in users],
        message="Lấy danh sách tài khoản thành công",
    )

@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_staff_user(payload: CreateStaffUserRequest, db: Session = Depends(get_db)):
    normalized_email = payload.email.lower().strip()
    if db.query(User).filter(User.email == normalized_email).first():
        return error_response(
            message="Email đã tồn tại trong hệ thống",
            error_code="EMAIL_ALREADY_EXISTS",
            status_code=status.HTTP_409_CONFLICT,
        )

    role = db.query(Role).filter(Role.id == payload.role_id).first()
    if not role:
        return error_response(
            message=f"Không tìm thấy vai trò với role_id={payload.role_id}",
            error_code="ROLE_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    new_user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        custom_permission_product=role.permission_product,
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return success_response(
        data=_serialize_user(new_user),
        message="Tạo tài khoản nội bộ thành công",
        status_code=status.HTTP_201_CREATED,
    )


@router.get("/permissions")
def list_permissions(db: Session = Depends(get_db)):
    permissions = db.query(Permission).order_by(Permission.code.asc()).all()
    items = [
        {
            "id": p.id,
            "code": p.code,
            "prime_value": p.prime_value,
            "service_domain": p.service_domain,
            "description": p.description,
        }
        for p in permissions
    ]
    return success_response(data=items, message="Lấy danh sách mã quyền thành công")


@router.patch("/users/{user_id}/permissions")
def update_user_permissions(
    user_id: UUID,
    payload: UpdatePermissionRequest,
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return error_response(
            message="Không tìm thấy người dùng",
            error_code="USER_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    permission = (
        db.query(Permission).filter(Permission.code == payload.permission_code).first()
    )
    if not permission:
        return error_response(
            message=f"Không tìm thấy mã quyền {payload.permission_code}",
            error_code="PERMISSION_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    old_prod = int(user.custom_permission_product)
    prime = int(permission.prime_value)

    if payload.action == "GRANT":
        new_prod = old_prod * prime if old_prod % prime != 0 else old_prod
    else:  # REVOKE
        new_prod = old_prod // prime if old_prod % prime == 0 else old_prod

    user.custom_permission_product = new_prod
    db.commit()
    db.refresh(user)

    return success_response(
        data={
            "user_id": str(user.id),
            "email": user.email,
            "action": payload.action,
            "permission_code": permission.code,
            "prime_value": prime,
            "old_perm_product": str(old_prod),
            "new_perm_product": str(new_prod),
        },
        message="Cập nhật quyền người dùng thành công",
    )