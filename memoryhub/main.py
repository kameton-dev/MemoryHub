
from mcp.server.auth.settings import AuthSettings
import json
from datetime import datetime, timezone

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy import select, or_, func

from auth import OAuthIntrospectionVerifier, require_scope
from config import settings
from database import (
    SessionLocal,
    Project,
    Memory,
    init_db,
    log_action,
)

settings.validate_oauth()

mcp = FastMCP(
    "MemoryHub",
    instructions=(
        "MemoryHub is a centralized knowledge base. "
        "Use memory_search to retrieve relevant context "
        "before answering questions about stored projects. "
        "Use memory_save only for useful, durable information."
    ),
    host=settings.host,
    port=settings.port,
    streamable_http_path="/mcp",
    token_verifier=OAuthIntrospectionVerifier(),
    auth=AuthSettings(
        issuer_url=settings.oauth_issuer_url,
        resource_server_url=settings.public_resource_url,
        validate_token_resource=False,
        required_scopes=settings.oauth_additional_scopes,
    ),
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=settings.allowed_hosts,
        allowed_origins=settings.allowed_origins,
    ),
)

CATEGORIES = {
    "instructions",
    "technical",
    "preferences",
    "decisions",
    "context",
    "notes",
}


def serialize_memory(item, project_name=None):
    require_scope("memory:read")
    return {
        "id": item.id,
        "project": project_name,
        "category": item.category,
        "content": item.content,
        "importance": item.importance,
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }


@mcp.tool()
def server_status() -> str:
    require_scope("memory:read")
    """Check MemoryHub server status."""
    return "MemoryHub is operational."


@mcp.tool()
def project_create(name: str, description: str = "") -> str:
    """Create a new project in MemoryHub."""
    require_scope("memory:write")

    name = name.strip()

    if not name or len(name) > 100:
        return "Error: project name must contain 1-100 characters."

    with SessionLocal() as session:
        existing = session.scalar(
            select(Project).where(
                func.lower(Project.name) == name.lower()
            )
        )

        if existing:
            return f"Project already exists: {existing.name}"

        project = Project(
            name=name,
            description=description,
        )

        session.add(project)
        log_action(session, "project_create", name)
        session.commit()

        return f"Project created: {project.name} (ID: {project.id})"


@mcp.tool()
def project_list() -> str:
    require_scope("memory:read")
    """List all available projects."""

    with SessionLocal() as session:
        projects = session.scalars(
            select(Project).order_by(Project.name)
        ).all()

        result = [
            {
                "id": p.id,
                "name": p.name,
                "description": p.description,
            }
            for p in projects
        ]

        return json.dumps(result, ensure_ascii=False)


@mcp.tool()
def memory_save(
    content: str,
    category: str,
    project_name: str = "",
    importance: int = 3,
) -> str:
    """Save a memory globally or inside an existing project."""
    require_scope("memory:write")

    content = content.strip()
    category = category.strip().lower()

    if not content:
        return "Error: memory content cannot be empty."

    if len(content) > 20000:
        return "Error: memory content is too long."

    if category not in CATEGORIES:
        return f"Error: allowed categories: {sorted(CATEGORIES)}"

    if not 1 <= importance <= 5:
        return "Error: importance must be between 1 and 5."

    with SessionLocal() as session:
        project_id = None

        if project_name.strip():
            project = session.scalar(
                select(Project).where(
                    func.lower(Project.name)
                    == project_name.strip().lower()
                )
            )

            if not project:
                return "Error: project does not exist."

            project_id = project.id

        item = Memory(
            project_id=project_id,
            category=category,
            content=content,
            importance=importance,
        )

        session.add(item)
        log_action(session, "memory_save", category)
        session.commit()

        return f"Memory saved successfully. ID: {item.id}"


@mcp.tool()
def memory_search(
    query: str,
    project_name: str = "",
    category: str = "",
    limit: int = 10,
) -> str:
    """Search memories by text, project and category.

    Global memories are also included when searching a project.
    """
    require_scope("memory:read")

    query = query.strip()

    if not query:
        return "Error: search query cannot be empty."

    limit = max(1, min(limit, 50))

    with SessionLocal() as session:
        statement = (
            select(Memory, Project.name)
            .outerjoin(Project, Memory.project_id == Project.id)
            .where(
                Memory.archived_at.is_(None),
                Memory.content.ilike(f"%{query}%"),
            )
        )

        if project_name.strip():
            project = session.scalar(
                select(Project).where(
                    func.lower(Project.name)
                    == project_name.strip().lower()
                )
            )

            if not project:
                return "Error: project does not exist."

            statement = statement.where(
                or_(
                    Memory.project_id == project.id,
                    Memory.project_id.is_(None),
                )
            )

        if category.strip():
            statement = statement.where(
                Memory.category == category.strip().lower()
            )

        statement = statement.order_by(
            Memory.importance.desc(),
            Memory.updated_at.desc(),
        ).limit(limit)

        results = session.execute(statement).all()

        output = [
            serialize_memory(memory, project)
            for memory, project in results
        ]

        log_action(session, "memory_search", query[:200])
        session.commit()

        return json.dumps(output, ensure_ascii=False)


@mcp.tool()
def memory_get(memory_id: int) -> str:
    """Retrieve one memory by its ID."""
    require_scope("memory:read")

    with SessionLocal() as session:
        item = session.get(Memory, memory_id)

        if not item or item.archived_at is not None:
            return "Error: memory not found."

        project = (
            session.get(Project, item.project_id)
            if item.project_id is not None
            else None
        )

        log_action(session, "memory_get", str(memory_id))
        session.commit()

        return json.dumps(
            serialize_memory(
                item,
                project.name if project else None,
            ),
            ensure_ascii=False,
        )


@mcp.tool()
def memory_update(
    memory_id: int,
    content: str = "",
    category: str = "",
    importance: int = 0,
) -> str:
    """Update an existing memory. Unspecified fields remain unchanged."""
    require_scope("memory:write")

    with SessionLocal() as session:
        item = session.get(Memory, memory_id)

        if not item or item.archived_at is not None:
            return "Error: memory not found."

        if content:
            if len(content) > 20000:
                return "Error: memory content is too long."
            item.content = content.strip()

        if category:
            category = category.strip().lower()
            if category not in CATEGORIES:
                return "Error: invalid category."
            item.category = category

        if importance:
            if not 1 <= importance <= 5:
                return "Error: importance must be between 1 and 5."
            item.importance = importance

        log_action(session, "memory_update", str(memory_id))
        session.commit()

        return f"Memory {memory_id} updated."


@mcp.tool()
def memory_delete(memory_id: int) -> str:
    """Archive a memory without permanently deleting it."""
    require_scope("memory:write")

    with SessionLocal() as session:
        item = session.get(Memory, memory_id)

        if not item or item.archived_at is not None:
            return "Error: memory not found."

        item.archived_at = datetime.now(timezone.utc)

        log_action(session, "memory_archive", str(memory_id))
        session.commit()

        return f"Memory {memory_id} archived."

app = mcp.streamable_http_app()

if __name__ == "__main__":
    init_db()

    import uvicorn

    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
    )
