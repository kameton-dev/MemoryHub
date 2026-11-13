
import argparse
import hashlib
import secrets

from sqlalchemy import select

from database import SessionLocal, APIToken, init_db

ALLOWED_SCOPES = {
    "memory:read",
    "memory:write",
    "memory:admin",
}


def create_token(name, scopes):
    if not name.strip() or len(name) > 100:
        raise ValueError("Name must contain 1-100 characters")

    if not scopes or not scopes.issubset(ALLOWED_SCOPES):
        raise ValueError("Invalid scopes")

    token = secrets.token_urlsafe(32)

    token_hash = hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()

    with SessionLocal() as session:
        record = APIToken(
            name=name,
            token_hash=token_hash,
            scopes=" ".join(sorted(scopes)),
        )

        session.add(record)
        session.commit()
        session.refresh(record)

        token_id = record.id

    print(f"Token ID: {token_id}")
    print(f"Client: {name}")
    print(f"Scopes: {' '.join(sorted(scopes))}")
    print()
    print("SAVE THIS TOKEN NOW. IT WILL NOT BE SHOWN AGAIN:")
    print(token)


def list_tokens():
    with SessionLocal() as session:
        records = session.scalars(
            select(APIToken).order_by(APIToken.id)
        ).all()

        for item in records:
            status = "REVOKED" if item.revoked else "ACTIVE"

            print(
                f"ID={item.id} | "
                f"Name={item.name} | "
                f"Scopes={item.scopes} | "
                f"Status={status}"
            )


def revoke_token(token_id):
    with SessionLocal() as session:
        item = session.get(APIToken, token_id)

        if item is None:
            raise ValueError("Token not found")

        if item.revoked:
            print("Token already revoked")
            return

        item.revoked = True
        session.commit()

        print(f"Token {token_id} revoked")


def main():
    parser = argparse.ArgumentParser(
        description="MemoryHub token manager"
    )

    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create")
    create.add_argument("--name", required=True)
    create.add_argument(
        "--scopes",
        nargs="+",
        required=True,
    )

    sub.add_parser("list")

    revoke = sub.add_parser("revoke")
    revoke.add_argument("--id", type=int, required=True)

    args = parser.parse_args()

    init_db()

    if args.command == "create":
        create_token(args.name, set(args.scopes))

    elif args.command == "list":
        list_tokens()

    elif args.command == "revoke":
        revoke_token(args.id)


if __name__ == "__main__":
    main()
