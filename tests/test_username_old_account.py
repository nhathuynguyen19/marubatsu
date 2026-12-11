from uuid import uuid4

from app.schemas import UserOut


def test_old_account_username_from_email_needs_setup():
    user = UserOut(
        id=uuid4(),
        email="huy.example@gmail.com",
        username="huy.example",
        role="user",
    )
    assert user.needs_username_setup is True
    assert user.model_dump()["needs_username_setup"] is True


def test_chosen_username_no_setup_prompt():
    user = UserOut(
        id=uuid4(),
        email="huy.example@gmail.com",
        username="huyhoc",
        role="user",
    )
    assert user.needs_username_setup is False
