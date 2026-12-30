"""add FTO to users who selected all pre-FTO disciplines

WCA adds Face Turning Octahedron (``fto``) as an official event on 2027-01-02
while Clock (``clock``) remains official until after Worlds 2027. Users who had
selected "all" disciplines before FTO existed hold exactly the 17 previous
codes in ``user_events``; without this migration they would silently stop
matching the "all disciplines" shortcut and would not receive FTO events.
Historical ``round_result_states`` rows are intentionally left untouched.

Revision ID: 0015_add_fto_event
Revises: 0014_registration_end_at
Create Date: 2026-12-30 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op


revision: str = '0015_add_fto_event'
down_revision: Union[str, Sequence[str], None] = '0014_registration_end_at'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# The 16 event codes in the catalog before FTO was added. Fixed here so the
# migration keeps its meaning even if the catalog changes later.
PRE_FTO_CODES = (
    '333', '222', '444', '555', '666', '777',
    '333bf', '333fm', '333oh', 'clock', 'minx', 'pyram',
    'skewb', 'sq1', '444bf', '555bf', '333mbf',
)


def upgrade() -> None:
    codes = ', '.join(f"'{code}'" for code in PRE_FTO_CODES)
    op.execute(
        f"""
        INSERT INTO user_events (user_id, event_code)
        SELECT u.id, 'fto'
        FROM users u
        WHERE (
            SELECT COUNT(DISTINCT ue.event_code)
            FROM user_events ue
            WHERE ue.user_id = u.id AND ue.event_code IN ({codes})
        ) = {len(PRE_FTO_CODES)}
          AND NOT EXISTS (
            SELECT 1 FROM user_events existing
            WHERE existing.user_id = u.id AND existing.event_code = 'fto'
          )
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM user_events WHERE event_code = 'fto'")
