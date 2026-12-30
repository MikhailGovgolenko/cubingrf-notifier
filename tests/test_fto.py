"""FTO (Face Turning Octahedron) alongside Clock in the event catalog."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text

from cubingrf_notifier.bot.competitions import _format_competition
from cubingrf_notifier.bot.keyboards import events_keyboard
from cubingrf_notifier.competitions.disciplines import (
    ALL_DISCIPLINE_CODES,
    DISCIPLINES,
    DISCIPLINE_LABELS,
    DISCIPLINE_SHORT_LABELS,
    discipline_label,
    discipline_short_label,
    sort_discipline_codes,
)
from cubingrf_notifier.notifications.matcher import should_notify_user
from cubingrf_notifier.results.formatter import format_round_result
from cubingrf_notifier.results.models import RoundSnapshot


def _migration_module():
    path = Path(__file__).resolve().parents[1] / 'alembic' / 'versions' / '0015_add_fto_event.py'
    spec = importlib.util.spec_from_file_location('migration_0015_add_fto_event', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_catalog_contains_both_clock_and_fto():
    assert ("clock", "Clock") in DISCIPLINES
    assert ("fto", "FTO") in DISCIPLINES
    assert DISCIPLINE_LABELS["clock"] == "Clock"
    assert DISCIPLINE_LABELS["fto"] == "FTO"
    assert DISCIPLINE_SHORT_LABELS["clock"] == "Clock"
    assert DISCIPLINE_SHORT_LABELS["fto"] == "FTO"
    assert discipline_label("fto") == "FTO"
    assert discipline_short_label("fto") == "FTO"
    assert ALL_DISCIPLINE_CODES.count("fto") == 1
    assert ALL_DISCIPLINE_CODES[-1] == "fto"


def test_fto_lasts_in_catalog_order():
    assert sort_discipline_codes(["fto", "clock", "333"]) == ["333", "clock", "fto"]


def test_events_keyboard_includes_fto():
    kb = events_keyboard(selected_codes=[])
    codes = [row[0].callback_data for row in kb.inline_keyboard
             if row[0].callback_data and row[0].callback_data.startswith("evt:toggle:")]
    assert "evt:toggle:clock" in codes
    assert "evt:toggle:fto" in codes
    assert codes[-1] == "evt:toggle:fto"


def test_competition_card_shows_clock_and_fto():
    comp = SimpleNamespace(
        name="Test Open",
        date=None,
        end_date=None,
        location="Москва, Москва",
        disciplines=["fto", "clock", "333"],
        reg_status="open",
        url=None,
    )
    text = _format_competition(comp, "ru")
    assert "🧩 3x3 • Clock • FTO" in text


def test_round_notification_title_uses_fto_label():
    text = format_round_result(
        "Test Open", None, "fto", 1, RoundSnapshot(attempts=(1200,)), language="ru"
    )
    assert "FTO" in text
    assert "Clock" not in text


def _user(codes):
    return SimpleNamespace(
        notifications_enabled=True,
        announcements_enabled=True,
        registration_notifications_enabled=True,
        regions=[],
        events=[SimpleNamespace(event_code=c) for c in codes],
    )


def test_user_with_fto_only_matches_fto_competition():
    user = _user(["fto"])
    comp = SimpleNamespace(location="Москва, Москва", disciplines=["fto"])
    assert should_notify_user(user, comp, user_region_keys=["Москва"]) is True


def test_user_with_old_all_codes_does_not_match_fto_only_competition():
    old_all = [c for c in ALL_DISCIPLINE_CODES if c != "fto"]
    user = _user(old_all)
    comp = SimpleNamespace(location="Москва, Москва", disciplines=["fto"])
    assert should_notify_user(user, comp, user_region_keys=["Москва"]) is False


def test_migration_pre_fto_codes_match_catalog():
    migration = _migration_module()
    assert set(migration.PRE_FTO_CODES) == set(ALL_DISCIPLINE_CODES) - {"fto"}
    assert len(migration.PRE_FTO_CODES) == 17


def test_migration_adds_fto_only_to_all_disciplines_users(monkeypatch):
    migration = _migration_module()
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        conn.execute(text(
            "CREATE TABLE user_events ("
            "id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, event_code VARCHAR(20) NOT NULL)"
        ))
        conn.execute(text(
            "CREATE TABLE round_result_states ("
            "id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, event_code VARCHAR(20) NOT NULL)"
        ))
        conn.execute(text("INSERT INTO users (id) VALUES (1), (2), (3), (4), (5)"))
        rows = [
            (1, c) for c in migration.PRE_FTO_CODES
        ] + [
            (2, c) for c in (*migration.PRE_FTO_CODES, "fto")
        ] + [
            (3, "333"), (3, "clock"),
        ] + [
            (5, c) for c in migration.PRE_FTO_CODES if c != "clock"
        ]
        for user_id, code in rows:
            conn.execute(
                text("INSERT INTO user_events (user_id, event_code) VALUES (:u, :c)"),
                {"u": user_id, "c": code},
            )
        conn.execute(
            text("INSERT INTO round_result_states (user_id, event_code) VALUES (1, 'clock')")
        )

    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn)
        operations = Operations(ctx)
        monkeypatch.setattr(migration.op, "execute", operations.execute)
        migration.upgrade()

        def codes_for(user_id):
            return set(conn.execute(
                text("SELECT event_code FROM user_events WHERE user_id = :u"), {"u": user_id}
            ).scalars())

        assert "fto" in codes_for(1)
        assert "fto" in codes_for(2)
        assert "fto" not in codes_for(3)
        assert "fto" not in codes_for(4)
        assert "fto" not in codes_for(5)
        assert "clock" in codes_for(1)
        assert conn.execute(
            text("SELECT COUNT(*) FROM user_events WHERE user_id = 2 AND event_code = 'fto'")
        ).scalar() == 1
        assert conn.execute(
            text("SELECT event_code FROM round_result_states")
        ).scalars().all() == ["clock"]

        # Idempotent: running upgrade twice does not duplicate anything.
        migration.upgrade()
        assert conn.execute(
            text("SELECT COUNT(*) FROM user_events WHERE event_code = 'fto'")
        ).scalar() == 2

        migration.downgrade()
        assert conn.execute(
            text("SELECT COUNT(*) FROM user_events WHERE event_code = 'fto'")
        ).scalar() == 0
