"""Schemas used by several saved credential endpoints."""

from pydantic import BaseModel, ConfigDict, Field, SecretStr


class AdoCredentialRequest(BaseModel):
    """Body of `POST`/`PUT /api/settings/ado-credentials`. `pat` is required on
    create, and on update when the canonical project URL changes; omitted or
    blank it keeps the stored one."""

    model_config = ConfigDict(populate_by_name=True)

    project_name: str = Field(alias="projectName")
    project_url: str = Field(alias="projectUrl")
    pat: SecretStr | None = None


class AdoCredentialResponse(BaseModel):
    """A stored credential as the API shows it: never the PAT, only `hasPat`
    and, for PATs of 8+ characters, its last 4 characters (`patLast4`)."""

    model_config = ConfigDict(populate_by_name=True)

    id: int
    project_name: str = Field(alias="projectName")
    project_url: str = Field(alias="projectUrl")
    has_pat: bool = Field(alias="hasPat", default=True)
    pat_last4: str | None = Field(alias="patLast4", default=None)
