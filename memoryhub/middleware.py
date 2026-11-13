
from starlette.responses import JSONResponse

from auth import verify_token, current_client


class BearerAuthMiddleware:

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):

        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")

        if path != "/mcp":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))

        authorization = headers.get(
            b"authorization", b""
        ).decode("latin-1")

        parts = authorization.split()

        if (
            len(parts) != 2
            or parts[0].lower() != "bearer"
        ):
            response = JSONResponse(
                {"error": "Unauthorized"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )

            await response(scope, receive, send)
            return

        client = verify_token(parts[1])

        if client is None:
            response = JSONResponse(
                {"error": "Invalid or revoked token"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )

            await response(scope, receive, send)
            return

        context_token = current_client.set(client)

        try:
            await self.app(scope, receive, send)
        finally:
            current_client.reset(context_token)
