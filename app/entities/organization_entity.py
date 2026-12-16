from dataclasses import dataclass


@dataclass(slots=True)
class OrganizationEntity:
    public_uuid: str | None = None
    id: int | None = None
    name: str = ""
    description: str | None = None
    slug: str = ""
    icon: str | None = "organization"
    color: str | None = "#2563eb"
    created_at: str = ""
    updated_at: str = ""
    archived_at: str | None = None
    template_code: str = "EMPTY"
    profile_code: str = "EMPTY"
    usage_type: str = "INDIVIDUAL"
    storage_plan_code: str = "PERSONAL_10GB"
    is_default: bool = False
    status: str = "ACTIVE"
