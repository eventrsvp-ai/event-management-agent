"""Tests for building analyzer context from a current organization response."""

import pytest

from app import db
from app.agent.context import build_current_response_context
from app.analyzer import CurrentResponseContext, KnownRepresentative
from tests.test_db import _replay


@pytest.fixture
def orgs(tmp_path):
    connection = db.connect(tmp_path / "test.db")
    db.init_db(connection)
    db.import_organizations(connection)
    yield connection
    connection.close()


def test_context_builder_returns_current_response_representatives_for_demo_002(orgs):
    _replay(orgs, ["demo-002"])

    assert build_current_response_context(orgs, "ORG-002") == CurrentResponseContext(
        representatives=(
            KnownRepresentative(
                first_name="Daniel",
                last_name="Reed",
                position="Head of Partnerships",
                email=None,
            ),
        )
    )


def test_context_builder_preserves_demo_008_representative_order(orgs):
    _replay(orgs, ["demo-008"])

    context = build_current_response_context(orgs, "ORG-007")

    assert context == CurrentResponseContext(
        representatives=(
            KnownRepresentative("Elvin", "Qasımov", "icraçı direktor", None),
            KnownRepresentative("Səbinə", "Rzayeva", "proqram meneceri", None),
            KnownRepresentative("Tural", "Nəsibov", "kommunikasiya mütəxəssisi", None),
        )
    )


def test_context_builder_returns_none_when_organization_has_no_response(orgs):
    assert build_current_response_context(orgs, "ORG-002") is None
