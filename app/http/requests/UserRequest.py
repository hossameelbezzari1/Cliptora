from typing import Annotated

from pydantic import BaseModel, StringConstraints


DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]


class ProfileIn(BaseModel):
    display_name: DisplayName
