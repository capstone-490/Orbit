# Substantial AI assistance used.
# AI was used to assist with API endpoint development, SQL queries,
# note editing, version history, deletion, validation, and error handling.
# The implementation was reviewed, adapted, and manually tested by me.
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator

from app.auth import get_current_advisor
from app.dependencies.db import get_connection

router = APIRouter(
    prefix="/clients",
    tags=["Notes"],
    dependencies=[Depends(get_current_advisor)],
)


class NoteCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=5000)

    @field_validator("title", "content", mode="before")
    @classmethod
    def validate_text(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("This field cannot be empty.")
        return value


class NoteUpdate(NoteCreate):
    """Validated title and content for an existing note."""


def verify_client_access(cur, client_id: int, advisor_id: int):
    cur.execute(
        """
        SELECT id
        FROM t_clients
        WHERE id = %(client_id)s
          AND advisor_id = %(advisor_id)s
        """,
        {
            "client_id": client_id,
            "advisor_id": advisor_id,
        },
    )

    if cur.fetchone() is None:
        raise HTTPException(
            status_code=404,
            detail="Client not found.",
        )


@router.get("/{client_id}/notes")
def list_client_notes(
    client_id: int,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    """Retrieve all notes belonging to a client."""

    with (
        get_connection(str(advisor["id"]), "Advisor") as conn,
        conn.cursor() as cur,
    ):
        verify_client_access(cur, client_id, advisor["id"])

        cur.execute(
            """
            SELECT id, title, content, client_id,
                   author_id, author_type::text AS author_type,
                   created_at, updated_at
            FROM t_notes
            WHERE client_id = %(client_id)s
            ORDER BY created_at DESC, id DESC
            """,
            {"client_id": client_id},
        )

        columns = [column.name for column in cur.description]
        rows = cur.fetchall()

    return [dict(zip(columns, row)) for row in rows]


@router.post("/{client_id}/notes", status_code=201)
def create_client_note(
    client_id: int,
    note: NoteCreate,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    """Create a note for the authenticated advisor's client."""

    with (
        get_connection(str(advisor["id"]), "Advisor") as conn,
        conn.cursor() as cur,
    ):
        verify_client_access(cur, client_id, advisor["id"])

        cur.execute(
            """
            INSERT INTO t_notes (
                title,
                content,
                client_id,
                author_id,
                author_type
            )
            VALUES (
                %(title)s,
                %(content)s,
                %(client_id)s,
                %(author_id)s,
                'Advisor'
            )
            RETURNING id, title, content, client_id,
                      author_id, author_type::text AS author_type,
                      created_at, updated_at
            """,
            {
                "title": note.title,
                "content": note.content,
                "client_id": client_id,
                "author_id": advisor["id"],
            },
        )

        columns = [column.name for column in cur.description]
        row = cur.fetchone()

    return dict(zip(columns, row))


@router.patch("/{client_id}/notes/{note_id}")
def update_client_note(
    client_id: int,
    note_id: int,
    note: NoteUpdate,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    """Update a note while preserving its previous version."""

    with (
        get_connection(str(advisor["id"]), "Advisor") as conn,
        conn.cursor() as cur,
    ):
        verify_client_access(cur, client_id, advisor["id"])

        # Retrieve and lock the current note.
        cur.execute(
            """
            SELECT id, title, content, client_id,
                   author_id, author_type::text AS author_type,
                   created_at, updated_at
            FROM t_notes
            WHERE id = %(note_id)s
              AND client_id = %(client_id)s
            FOR UPDATE
            """,
            {
                "note_id": note_id,
                "client_id": client_id,
            },
        )

        columns = [column.name for column in cur.description]
        row = cur.fetchone()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail="Note not found.",
            )

        current_note = dict(zip(columns, row))

        # Do not create a version if nothing changed.
        if (
            current_note["title"] == note.title
            and current_note["content"] == note.content
        ):
            return current_note

        # Determine the next historical version number.
        cur.execute(
            """
            SELECT COALESCE(MAX(version_number), 0) + 1
            FROM t_note_history
            WHERE note_id = %(note_id)s
            """,
            {"note_id": note_id},
        )

        version_number = cur.fetchone()[0]

        # edited_by identifies the advisor whose edit caused
        # this previous version to be archived, not the
        # original author of the archived version.
        cur.execute(
            """
            INSERT INTO t_note_history (
                note_id,
                title,
                content,
                version_number,
                edited_by, 
                version_updated_at
            )
            VALUES (
                %(note_id)s,
                %(title)s,
                %(content)s,
                %(version_number)s,
                %(edited_by)s,
                %(version_updated_at)s
            )
            """,
            {
                "note_id": note_id,
                "title": current_note["title"],
                "content": current_note["content"],
                "version_number": version_number,
                "edited_by": advisor["id"],
                "version_updated_at": current_note["updated_at"],
            },
        )

        # Update the current note.
        cur.execute(
            """
            UPDATE t_notes
            SET title = %(title)s,
                content = %(content)s,
                updated_at = clock_timestamp()
            WHERE id = %(note_id)s
              AND client_id = %(client_id)s
            RETURNING id, title, content, client_id,
                      author_id, author_type::text AS author_type,
                      created_at, updated_at
            """,
            {
                "title": note.title,
                "content": note.content,
                "note_id": note_id,
                "client_id": client_id,
            },
        )

        columns = [column.name for column in cur.description]
        updated_row = cur.fetchone()

    return dict(zip(columns, updated_row))


@router.get("/{client_id}/notes/{note_id}/history")
def get_client_note_history(
    client_id: int,
    note_id: int,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    """Retrieve previous versions of a client's note."""

    with (
        get_connection(str(advisor["id"]), "Advisor") as conn,
        conn.cursor() as cur,
    ):
        verify_client_access(cur, client_id, advisor["id"])

        # Verify that the note belongs to the requested client.
        cur.execute(
            """
            SELECT id
            FROM t_notes
            WHERE id = %(note_id)s
              AND client_id = %(client_id)s
            """,
            {
                "note_id": note_id,
                "client_id": client_id,
            },
        )

        if cur.fetchone() is None:
            raise HTTPException(
                status_code=404,
                detail="Note not found.",
            )

        # Retrieve previous versions, newest first.
        cur.execute(
            """
            SELECT id,
                   note_id,
                   title,
                   content,
                   version_number,
                   edited_by,
                   version_updated_at,
                   archived_at
            FROM t_note_history
            WHERE note_id = %(note_id)s
            ORDER BY version_number DESC
            """,
            {"note_id": note_id},
        )

        columns = [column.name for column in cur.description]
        rows = cur.fetchall()

    return [dict(zip(columns, row)) for row in rows]


@router.delete("/{client_id}/notes/{note_id}", status_code=204)
def delete_client_note(
    client_id: int,
    note_id: int,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    """Delete a client note and its associated version history."""

    with (
        get_connection(str(advisor["id"]), "Advisor") as conn,
        conn.cursor() as cur,
    ):
        verify_client_access(cur, client_id, advisor["id"])

        cur.execute(
            """
            DELETE FROM t_notes
            WHERE id = %(note_id)s
              AND client_id = %(client_id)s
            RETURNING id
            """,
            {
                "note_id": note_id,
                "client_id": client_id,
            },
        )

        if cur.fetchone() is None:
            raise HTTPException(
                status_code=404,
                detail="Note not found.",
            )

    return Response(status_code=204)
