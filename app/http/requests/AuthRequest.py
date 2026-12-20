from __future__ import annotations
from pydantic import BaseModel, Field, model_validator

from .UserRequest import DisplayName


class RegisterIn(BaseModel):
    display_name: DisplayName
    email: str = Field(min_length=3,max_length=255)
    password: str = Field(min_length=10,max_length=128)
    password_confirmation: str
    @model_validator(mode='after')
    def match(self):
        if self.password != self.password_confirmation:
            raise ValueError('Passwords do not match.')
        return self

class LoginIn(BaseModel):
    email: str
    password: str

class ForgotIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)

class ResetIn(BaseModel):
    token: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=10,max_length=128)
    password_confirmation: str
    @model_validator(mode='after')
    def match(self):
        if self.password != self.password_confirmation:
            raise ValueError('Passwords do not match.')
        return self
