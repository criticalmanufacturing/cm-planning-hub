"""Schemas used by several `/api/ado/*` endpoints."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

AdoSource = Literal["onprem", "cloud"]


class AdoConnectRequest(BaseModel):
    """The common `/api/ado/*` request part. The PAT is a SecretStr so it is
    masked in reprs and never echoed back. It is optional for the REST routes:
    when absent the session user's stored PAT is used (`ado_client` takes the
    resolved PAT); the MCP tools never take a PAT and always use the saved one."""

    model_config = ConfigDict(populate_by_name=True)

    source: AdoSource
    project_url: str = Field(alias="projectUrl")
    pat: SecretStr | None = None


class AdoProjectInfo(BaseModel):
    id: str
    name: str
