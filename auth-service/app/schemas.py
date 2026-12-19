from pydantic import BaseModel, ConfigDict, EmailStr, Field, AliasChoices


class Credentials(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    username: str = Field(min_length=1, max_length=256)
    email: EmailStr = Field(max_length=256)
    password: str


class UserRegistration(Credentials):
    pass


class UserLogin(Credentials):
    pass


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str = Field(validation_alias=AliasChoices("username", "name"))
    email: EmailStr


class UserUpdate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    username: str | None = Field(default=None)
    email: EmailStr | None = Field(default=None)
    password: str | None = Field(default=None)


class UserDelete(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int


class TokenResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    access_token: str
    token_type: str
    expire: int
    user: UserRead
