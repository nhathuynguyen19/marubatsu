"""Tablist Xep hang + Admin: semantics APG va ban phim mui ten.

Exact-sequence khoa o QA Playwright; test nay khoa source + generated
de roving tabindex/aria-controls/tabpanel khong bi mat khi sua sau nay.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
RANKING = (ROOT / "frontend/src/content/ranking/index.html").read_text(encoding="utf-8")
ADMIN = (ROOT / "frontend/src/content/admin/index.html").read_text(encoding="utf-8")


def test_ranking_tablist_semantics_and_roving_tabindex():
    for period in ("week", "month", "lifetime"):
        assert f'id="rkTab-{period}"' in RANKING
        assert 'aria-controls="rkPanel"' in RANKING
    assert 'id="rkPanel" role="tabpanel" aria-labelledby="rkTab-week" tabindex="0"' in RANKING
    # Chi tab dang chon nam trong thu tu Tab; render/applyPeriod dong bo lai.
    assert "b.tabIndex = selected ? 0 : -1" in RANKING
    assert "panelEl.setAttribute('aria-labelledby', 'rkTab-' + PERIOD)" in RANKING


def test_ranking_tablist_arrow_home_end_automatic_activation():
    assert "function onRankingTabKeydown(e)" in RANKING
    for key in ("ArrowRight", "ArrowLeft", "Home", "End"):
        assert f"e.key === '{key}'" in RANKING
    assert "next.focus();" in RANKING
    assert "applyPeriod(next.dataset.period, true);" in RANKING  # A127 persist tab
    # Generated ranking cung chua ban sua (rebuild dung thu tu).
    gen = ROOT / "frontend/xep-hang.html"
    assert "onRankingTabKeydown" in gen.read_text(encoding="utf-8")


def test_admin_tablist_semantics_and_roving_tabindex():
    for tab in ("vocab", "accounts", "grammar", "foundations",
                "chatbot-prompt", "feedback", "audit"):
        assert f'id="adminTab-{tab}"' in ADMIN
        assert f'aria-controls="tab-{tab}"' in ADMIN
        assert f'id="tab-{tab}"' in ADMIN
        assert f'aria-labelledby="adminTab-{tab}"' in ADMIN
    assert ADMIN.count('role="tab"') >= 7
    assert ADMIN.count('role="tabpanel"') >= 7
    assert "btn.setAttribute('aria-selected', String(active));" in ADMIN
    assert "btn.tabIndex = active ? 0 : -1;" in ADMIN
    # Vung cham tab Admin >= 44px.
    assert 'class="tab-btn h-11 px-4' in ADMIN


def test_admin_tablist_arrow_home_end_automatic_activation():
    assert "function activateAdminTab(btn, focusTab)" in ADMIN
    assert "function onAdminTabKeydown(e)" in ADMIN
    for key in ("ArrowRight", "ArrowLeft", "Home", "End"):
        assert f"e.key === '{key}'" in ADMIN
    assert "activateAdminTab(next, true);" in ADMIN
    # Duong click cu van nap du lieu theo tab nhu truoc.
    assert "loadFeedback()" in ADMIN and "loadAudit()" in ADMIN
    assert "loadPromptAdmin()" in ADMIN
    gen = ROOT / "frontend/quan-tri.html"
    assert "onAdminTabKeydown" in gen.read_text(encoding="utf-8")
