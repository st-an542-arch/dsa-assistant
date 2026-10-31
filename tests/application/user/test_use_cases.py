"""Unit-тесты сценариев регистрации, входа и профиля."""

import pytest

from application.fakes import (
    FakeAccessTokenService,
    FakePasswordHasher,
    FakeUnitOfWorkFactory,
    InMemoryStore,
    seed_user,
)
from dsa_assistant.application.common.errors import AuthenticationError
from dsa_assistant.application.user.dto import (
    ChangePasswordCommand,
    GetProfileQuery,
    LoginCommand,
    RegisterUserCommand,
    UpdateProfileCommand,
)
from dsa_assistant.application.user.use_cases import (
    ChangePassword,
    GetProfile,
    LoginUser,
    RegisterUser,
    UpdateProfile,
)
from dsa_assistant.application.user.value_objects import PASSWORD_MIN_LENGTH, PlainPassword
from dsa_assistant.domain.common.errors import ConflictError, NotFoundError, ValidationError
from dsa_assistant.domain.common.ids import UserId


async def test_register_user_returns_profile_and_token(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
    password_hasher: FakePasswordHasher,
    token_service: FakeAccessTokenService,
) -> None:
    """Успешная регистрация сохраняет хэш пароля и выдаёт токен."""
    use_case = RegisterUser(uow_factory, password_hasher, token_service)

    result = await use_case(
        RegisterUserCommand(login=" ivan ", user_name=" Иван ", password="password1")
    )

    assert result.user.login == "ivan"
    assert result.user.user_name == "Иван"
    assert result.user.id == UserId(1)
    assert result.access_token == "token-1"
    stored = store.users[UserId(1)]
    assert stored.password_hash.value == "hashed:password1"
    assert stored.password_hash.value != "password1"
    assert uow_factory.commit_count == 1


async def test_register_rejects_duplicate_login(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
    password_hasher: FakePasswordHasher,
    token_service: FakeAccessTokenService,
) -> None:
    """Занятый логин обнаруживается до хэширования пароля."""
    seed_user(store, login="ivan")
    use_case = RegisterUser(uow_factory, password_hasher, token_service)

    with pytest.raises(ConflictError):
        await use_case(RegisterUserCommand(login="ivan", user_name="Иван", password="password1"))

    assert password_hasher.hash_calls == []
    assert uow_factory.commit_count == 0


@pytest.mark.parametrize(
    "command",
    [
        RegisterUserCommand(login="ab", user_name="Иван", password="password1"),
        RegisterUserCommand(login="ivan", user_name="   ", password="password1"),
        RegisterUserCommand(login="ivan", user_name="Иван", password="short"),
    ],
)
async def test_register_rejects_invalid_inputs(
    command: RegisterUserCommand,
    uow_factory: FakeUnitOfWorkFactory,
    password_hasher: FakePasswordHasher,
    token_service: FakeAccessTokenService,
) -> None:
    """Невалидные логин, имя или пароль отклоняются до записи."""
    use_case = RegisterUser(uow_factory, password_hasher, token_service)

    with pytest.raises(ValidationError):
        await use_case(command)

    assert uow_factory.commit_count == 0


async def test_login_returns_profile_and_token(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
    password_hasher: FakePasswordHasher,
    token_service: FakeAccessTokenService,
) -> None:
    """Верные учётные данные дают профиль и новый токен."""
    user = seed_user(store, login="ivan", password="password1")
    use_case = LoginUser(uow_factory, password_hasher, token_service)

    result = await use_case(LoginCommand(login="ivan", password="password1"))

    assert result.user.id == user.id
    assert result.user.login == "ivan"
    assert result.access_token == f"token-{user.id}"
    assert uow_factory.commit_count == 0


@pytest.mark.parametrize("password", ["wrong-password", "x"])
async def test_login_rejects_wrong_password_without_policy_validation(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
    password_hasher: FakePasswordHasher,
    token_service: FakeAccessTokenService,
    password: str,
) -> None:
    """Неверный пароль даёт AuthenticationError, даже если он короче политики."""
    seed_user(store, login="ivan", password="password1")
    use_case = LoginUser(uow_factory, password_hasher, token_service)

    with pytest.raises(AuthenticationError):
        await use_case(LoginCommand(login="ivan", password=password))


async def test_login_rejects_unknown_login(
    uow_factory: FakeUnitOfWorkFactory,
    password_hasher: FakePasswordHasher,
    token_service: FakeAccessTokenService,
) -> None:
    """Отсутствующий пользователь даёт ту же ошибку, что и неверный пароль."""
    use_case = LoginUser(uow_factory, password_hasher, token_service)

    with pytest.raises(AuthenticationError, match="Неверный логин или пароль"):
        await use_case(LoginCommand(login="nobody", password="password1"))

    assert password_hasher.verify_calls == []


async def test_get_profile(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Профиль загружается по идентификатору пользователя."""
    user = seed_user(store, login="ivan", user_name="Иван")

    profile = await GetProfile(uow_factory)(GetProfileQuery(actor_id=UserId(1)))

    assert profile.id == user.id
    assert profile.login == "ivan"
    assert profile.user_name == "Иван"


async def test_get_profile_rejects_unknown_user(
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Отсутствующий пользователь даёт NotFoundError."""
    with pytest.raises(NotFoundError):
        await GetProfile(uow_factory)(GetProfileQuery(actor_id=UserId(42)))


async def test_update_profile_renames_user(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Переименование сохраняет новое имя."""
    seed_user(store, login="ivan", user_name="Иван")

    profile = await UpdateProfile(uow_factory)(
        UpdateProfileCommand(actor_id=UserId(1), user_name="  Пётр  ")
    )

    assert profile.user_name == "Пётр"
    assert store.users[UserId(1)].user_name.value == "Пётр"
    assert uow_factory.commit_count == 1


async def test_update_profile_rejects_invalid_name(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Пустое имя отклоняется до загрузки пользователя."""
    seed_user(store, login="ivan")

    with pytest.raises(ValidationError):
        await UpdateProfile(uow_factory)(UpdateProfileCommand(actor_id=UserId(1), user_name="   "))

    assert uow_factory.commit_count == 0


async def test_update_profile_rejects_unknown_user(
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Нельзя переименовать отсутствующего пользователя."""
    with pytest.raises(NotFoundError):
        await UpdateProfile(uow_factory)(
            UpdateProfileCommand(actor_id=UserId(42), user_name="Пётр")
        )


async def test_change_password_updates_hash(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
    password_hasher: FakePasswordHasher,
) -> None:
    """Смена пароля сохраняет хэш нового пароля."""
    seed_user(store, login="ivan", password="password1")

    await ChangePassword(uow_factory, password_hasher)(
        ChangePasswordCommand(
            actor_id=UserId(1),
            current_password="password1",
            new_password="new-password",
        )
    )

    assert store.users[UserId(1)].password_hash.value == "hashed:new-password"
    assert uow_factory.commit_count == 1


async def test_change_password_rejects_wrong_current_password(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
    password_hasher: FakePasswordHasher,
) -> None:
    """Неверный текущий пароль не позволяет сменить пароль."""
    seed_user(store, login="ivan", password="password1")

    with pytest.raises(AuthenticationError):
        await ChangePassword(uow_factory, password_hasher)(
            ChangePasswordCommand(
                actor_id=UserId(1),
                current_password="wrong-password",
                new_password="new-password",
            )
        )

    assert password_hasher.hash_calls == []
    assert uow_factory.commit_count == 0


async def test_change_password_rejects_invalid_new_password(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
    password_hasher: FakePasswordHasher,
) -> None:
    """Новый пароль проверяется по политике длины."""
    seed_user(store, login="ivan", password="password1")

    with pytest.raises(ValidationError):
        await ChangePassword(uow_factory, password_hasher)(
            ChangePasswordCommand(
                actor_id=UserId(1),
                current_password="password1",
                new_password="x" * (PASSWORD_MIN_LENGTH - 1),
            )
        )

    assert password_hasher.hash_calls == []
    assert uow_factory.commit_count == 0


async def test_plain_password_hides_value_in_repr() -> None:
    """Пароль не попадает в repr value object."""
    password = PlainPassword("password1")

    assert "password1" not in repr(password)
