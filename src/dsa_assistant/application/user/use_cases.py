"""Сценарии работы с пользователем."""

from dsa_assistant.application.common.errors import (
    AuthenticationError,
    InternalError,
)
from dsa_assistant.application.common.security import AccessTokenService, PasswordHasher
from dsa_assistant.application.common.uow import UnitOfWorkFactory
from dsa_assistant.application.user.dto import (
    AuthResult,
    ChangePasswordCommand,
    GetProfileQuery,
    LoginCommand,
    RegisterUserCommand,
    UpdateProfileCommand,
    UserProfile,
)
from dsa_assistant.application.user.value_objects import PlainPassword
from dsa_assistant.domain.common.errors import ConflictError, NotFoundError
from dsa_assistant.domain.user.entities import User
from dsa_assistant.domain.user.value_objects import Login, UserName

_AUTHENTICATION_FAILED_MESSAGE = "Неверный логин или пароль"
_USER_NOT_FOUND_MESSAGE = "Пользователь не найден"


class RegisterUser:
    """Регистрирует пользователя и сразу выпускает access-токен."""

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        password_hasher: PasswordHasher,
        token_service: AccessTokenService,
    ) -> None:
        self._uow_factory = uow_factory
        self._password_hasher = password_hasher
        self._token_service = token_service

    async def __call__(self, command: RegisterUserCommand) -> AuthResult:
        """Создаёт пользователя с уникальным логином."""
        login = Login(command.login)
        user_name = UserName(command.user_name)
        password = PlainPassword(command.password)

        async with self._uow_factory() as uow:
            if await uow.users.exists_by_login(login):
                raise ConflictError("Пользователь с таким логином уже существует")

        password_hash = await self._password_hasher.hash(password.value)

        async with self._uow_factory() as uow:
            user = await uow.users.add(
                User.create(
                    login=login,
                    user_name=user_name,
                    password_hash=password_hash,
                )
            )
            if user.id is None:
                raise InternalError("Репозиторий не назначил идентификатор пользователя")
            access_token = self._token_service.issue(user.id)
            await uow.commit()

        return AuthResult(user=UserProfile.from_user(user), access_token=access_token)


class LoginUser:
    """Проверяет учётные данные и выпускает access-токен."""

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        password_hasher: PasswordHasher,
        token_service: AccessTokenService,
    ) -> None:
        self._uow_factory = uow_factory
        self._password_hasher = password_hasher
        self._token_service = token_service

    async def __call__(self, command: LoginCommand) -> AuthResult:
        """Возвращает профиль и токен при верных логине и пароле."""
        login = Login(command.login)

        async with self._uow_factory() as uow:
            user = await uow.users.get_by_login(login)

        if user is None:
            raise AuthenticationError(_AUTHENTICATION_FAILED_MESSAGE)
        if not await self._password_hasher.verify(command.password, user.password_hash):
            raise AuthenticationError(_AUTHENTICATION_FAILED_MESSAGE)
        if user.id is None:
            raise InternalError("У пользователя не назначен идентификатор")

        return AuthResult(
            user=UserProfile.from_user(user),
            access_token=self._token_service.issue(user.id),
        )


class GetProfile:
    """Возвращает профиль текущего пользователя."""

    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def __call__(self, query: GetProfileQuery) -> UserProfile:
        """Загружает профиль по идентификатору пользователя."""
        async with self._uow_factory() as uow:
            user = await uow.users.get(query.actor_id)

        if user is None:
            raise NotFoundError(_USER_NOT_FOUND_MESSAGE)
        return UserProfile.from_user(user)


class UpdateProfile:
    """Изменяет отображаемое имя пользователя."""

    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def __call__(self, command: UpdateProfileCommand) -> UserProfile:
        """Переименовывает пользователя."""
        user_name = UserName(command.user_name)

        async with self._uow_factory() as uow:
            user = await uow.users.get(command.actor_id)
            if user is None:
                raise NotFoundError(_USER_NOT_FOUND_MESSAGE)
            user.rename(user_name)
            await uow.users.save(user)
            await uow.commit()

        return UserProfile.from_user(user)


class ChangePassword:
    """Меняет пароль пользователя после проверки текущего."""

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        password_hasher: PasswordHasher,
    ) -> None:
        self._uow_factory = uow_factory
        self._password_hasher = password_hasher

    async def __call__(self, command: ChangePasswordCommand) -> None:
        """Проверяет текущий пароль и сохраняет хэш нового."""
        async with self._uow_factory() as uow:
            user = await uow.users.get(command.actor_id)

        if user is None:
            raise NotFoundError(_USER_NOT_FOUND_MESSAGE)
        if not await self._password_hasher.verify(command.current_password, user.password_hash):
            raise AuthenticationError("Неверный текущий пароль")

        new_password = PlainPassword(command.new_password)
        new_password_hash = await self._password_hasher.hash(new_password.value)

        async with self._uow_factory() as uow:
            current_user = await uow.users.get(command.actor_id)
            if current_user is None:
                raise NotFoundError(_USER_NOT_FOUND_MESSAGE)
            current_user.change_password_hash(new_password_hash)
            await uow.users.save(current_user)
            await uow.commit()
