import os

import boto3
from django.contrib.auth import get_user_model

from cvat.apps.engine.models import CloudStorage  # type: ignore[import-not-found]
from cvat.apps.engine.serializers import CloudStorageWriteSerializer  # type: ignore[import-not-found]
from cvat.apps.organizations.models import Organization  # type: ignore[import-not-found]


BUCKET = os.environ.get("CVAT_S3_BUCKET", "ihv-cenic")
SOURCE_PREFIX = os.environ.get("CVAT_S3_SOURCE_PREFIX", "IHV_UPLOAD/_unsorted").strip("/")
SORTED_PREFIX = os.environ.get("CVAT_S3_SORTED_PREFIX", "IHV/SORTED").strip("/")
OUTPUT_PREFIX = os.environ.get("CVAT_S3_OUTPUT_PREFIX", "_cvat").strip("/")
SOURCE_DISPLAY_NAME = os.environ.get(
    "CVAT_S3_SOURCE_DISPLAY_NAME", "IHV_UPLOAD source (read-only)"
)
SORTED_DISPLAY_NAME = os.environ.get(
    "CVAT_S3_SORTED_DISPLAY_NAME", "IHV sorted source (read-only)"
)
OUTPUT_DISPLAY_NAME = os.environ.get("CVAT_S3_OUTPUT_DISPLAY_NAME", "CVAT output")
OWNER_USERNAME = os.environ.get("CVAT_STORAGE_OWNER", "ordingj")
ORG_SLUG = os.environ.get("CVAT_STORAGE_ORG", "IHVCENIC")


def require_env(name: str) -> str:
    """Read one required environment value, naming it when it is absent."""

    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} is required")
    return value


ACCESS_KEY_ID = require_env("AWS_ACCESS_KEY_ID")
SECRET_ACCESS_KEY = require_env("AWS_SECRET_ACCESS_KEY")
ENDPOINT_URL = require_env("S3_ENDPOINT_URL")


def specific_attributes(prefix: str) -> str:
    """Render the endpoint and prefix CVAT stores as one attribute string."""

    return f"endpoint_url={ENDPOINT_URL}&prefix={prefix}"


def storage_payload(*, display_name: str, prefix: str, description: str) -> dict[str, object]:
    """Build one CVAT cloud-storage record for the configured bucket.

    Args:
        display_name: Name CVAT shows and matches on.
        prefix: Bucket prefix this storage exposes.
        description: Operator-facing description.

    Returns:
        The cloud-storage fields, including the access credentials.
    """

    return {
        "provider_type": "AWS_S3_BUCKET",
        "resource": BUCKET,
        "display_name": display_name,
        "credentials_type": "KEY_SECRET_KEY_PAIR",
        "key": ACCESS_KEY_ID,
        "secret_key": SECRET_ACCESS_KEY,
        "specific_attributes": specific_attributes(prefix),
        "description": description,
        "manifests": [],
    }


def storage_owner():
    """Pick the CVAT user that will own the cloud storages.

    The configured owner is preferred, and the lowest user ID is the fallback for a
    fresh deployment where that account does not exist yet.

    Raises:
        RuntimeError: If CVAT has no users at all.
    """

    user_model = get_user_model()
    owner = user_model.objects.filter(username=OWNER_USERNAME).first()
    if owner is None:
        owner = user_model.objects.order_by("id").first()
    if owner is None:
        raise RuntimeError("CVAT has no user to own cloud storages")
    return owner


def storage_organization():
    """Resolve the organization the storages belong to, matching slug then name.

    Returns:
        The organization, or None when the deployment uses no organization.
    """

    if not ORG_SLUG:
        return None
    organization = (
        Organization.objects.filter(slug=ORG_SLUG).first()
        or Organization.objects.filter(name=ORG_SLUG).first()
    )
    if organization is None:
        raise RuntimeError(f"CVAT organization {ORG_SLUG!r} was not found")
    return organization


def upsert_cloud_storage(*, display_name: str, prefix: str, description: str):
    """Create or update one cloud storage, matched by its display name.

    Matching on the display name keeps a rerun from creating a second storage for the
    same bucket prefix.

    Args:
        display_name: Name CVAT shows and matches on.
        prefix: Bucket prefix this storage exposes.
        description: Operator-facing description.

    Returns:
        The stored cloud storage.
    """

    payload = storage_payload(
        display_name=display_name,
        prefix=prefix,
        description=description,
    )
    instance = CloudStorage.objects.filter(display_name=display_name).first()
    if instance is None:
        instance = CloudStorage.objects.filter(
            resource=BUCKET,
            provider_type="AWS_S3_BUCKET",
            specific_attributes=specific_attributes(prefix),
        ).first()
    serializer = (
        CloudStorageWriteSerializer(instance, data=payload)
        if instance
        else CloudStorageWriteSerializer(data=payload)
    )
    serializer.is_valid(raise_exception=True)
    owner = storage_owner()
    organization = storage_organization()
    storage = serializer.save(owner=owner)
    organization_id = organization.id if organization else None
    if storage.owner_id != owner.id or storage.organization_id != organization_id:
        storage.owner = owner
        storage.organization = organization
        storage.save(update_fields=["owner", "organization"])
    action = "updated" if instance else "created"
    print(
        f"{action} cloud storage id={storage.id} name={storage.display_name!r} "
        f"organization_id={storage.organization_id} uri=s3://{BUCKET}/{prefix}/"
    )
    return storage


def ensure_output_prefix() -> None:
    """Create the output prefix so CVAT can list it before anything is exported.

    Object storage has no real directories, so a placeholder key is written to make the
    prefix visible to a list request.
    """

    client = boto3.client(
        "s3",
        endpoint_url=ENDPOINT_URL,
        aws_access_key_id=ACCESS_KEY_ID,
        aws_secret_access_key=SECRET_ACCESS_KEY,
    )
    output_key = f"{OUTPUT_PREFIX}/.keep"
    client.put_object(Bucket=BUCKET, Key=output_key, Body=b"")
    print(f"ensured output marker s3://{BUCKET}/{output_key}")
    for prefix in (SOURCE_PREFIX, SORTED_PREFIX):
        result = client.list_objects_v2(Bucket=BUCKET, Prefix=f"{prefix}/", MaxKeys=1)
        has_objects = "yes" if result.get("KeyCount", 0) else "no"
        print(f"s3://{BUCKET}/{prefix}/ has objects: {has_objects}")


source = upsert_cloud_storage(
    display_name=SOURCE_DISPLAY_NAME,
    prefix=SOURCE_PREFIX,
    description=(
        "Source-only CVAT storage for vineyard media under "
        f"s3://{BUCKET}/{SOURCE_PREFIX}/. Use this for imports, not exports."
    ),
)
sorted_source = upsert_cloud_storage(
    display_name=SORTED_DISPLAY_NAME,
    prefix=SORTED_PREFIX,
    description=(
        "Source-only CVAT storage for reviewed media under "
        f"s3://{BUCKET}/{SORTED_PREFIX}/. Use this for imports, not exports."
    ),
)
output = upsert_cloud_storage(
    display_name=OUTPUT_DISPLAY_NAME,
    prefix=OUTPUT_PREFIX,
    description=f"CVAT export/output storage under s3://{BUCKET}/{OUTPUT_PREFIX}/.",
)
ensure_output_prefix()

print("configured cloud storages:")
for storage in (source, sorted_source, output):
    print(
        f"- id={storage.id} name={storage.display_name!r} "
        f"organization_id={storage.organization_id} "
        f"resource={storage.resource!r} attributes={storage.specific_attributes!r}"
    )
