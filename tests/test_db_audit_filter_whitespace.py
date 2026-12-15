"""Loc db-audit Admin chua strip.

Trigger V32 ghi table_name/action/row_pk canonical khong khoang
trang hai dau, nhung list_db_audit so nguyen van: loc thua khoang
trang hai dau tra rong du dong ton tai, loc toan khoang trang loc
theo chuoi trang thay vi coi nhu khong loc nhu loc feedback #824.
Chuan hoa: strip, trong -> khong loc; khoang trang ben trong va
hoa thuong giu nguyen (khong khop).
"""

from __future__ import annotations

from app.services.audit import list_db_audit
from tests.world import run


class _Scalars:
    def all(self):
        return ["row"]


class _FakeSession:
    """Ghi lai bind params cua count + select de kiem khoa loc."""

    def __init__(self):
        self.statements = []

    async def scalar(self, stmt):
        self.statements.append(stmt)
        return 1

    async def scalars(self, stmt):
        self.statements.append(stmt)
        return _Scalars()


def _filter_params(session):
    # Moi statement: params loc theo thu tu table/action/row_pk,
    # statement select co them limit/offset o cuoi.
    out = []
    for stmt in session.statements:
        values = list(stmt.compile().params.values())
        out.append(values)
    return out


def test_filter_padded_table_action_row_pk_matches_canonical():
    session = _FakeSession()
    rows, total = run(
        list_db_audit(
            session,
            table_name="  users\t",
            action="\nUPDATE ",
            row_pk="\u00a0AbC 123\u3000",
        )
    )
    assert rows == ["row"] and total == 1
    count_params, select_params = _filter_params(session)
    assert count_params == ["users", "UPDATE", "AbC 123"]
    assert select_params[:3] == ["users", "UPDATE", "AbC 123"]


def test_filter_whitespace_only_means_no_filter():
    session = _FakeSession()
    rows, total = run(
        list_db_audit(
            session,
            table_name="   ",
            action="\t\n",
            row_pk="\u3000",
        )
    )
    assert rows == ["row"] and total == 1
    count_params, select_params = _filter_params(session)
    assert count_params == []
    # Select chi con limit/offset, khong khoa loc trang.
    assert select_params == [50, 0]


def test_filter_inner_space_and_case_preserved():
    session = _FakeSession()
    run(
        list_db_audit(
            session,
            table_name=" Users ",
            action=" update ",
            row_pk=" AbC  123 ",
        )
    )
    count_params, select_params = _filter_params(session)
    # Chi strip hai dau: hoa thuong + khoang trang ben trong giu
    # nguyen nen khong khop gia tri canonical users/UPDATE/AbC 123.
    assert count_params == ["Users", "update", "AbC  123"]
    assert select_params[:3] == ["Users", "update", "AbC  123"]
