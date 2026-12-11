"""Verify isolated recovery identities, independent storage, TLS, and mutation guards."""

from copy import deepcopy
import io
import json
from pathlib import Path

import pytest
import yaml

from sensors.thingsboard.regional_qualification import (
    FixtureIdentity,
    NAMESPACE,
    OwnedCluster,
    QualificationError,
    RUN_LABEL,
    auxiliary_delete_options,
    client_resources,
    fixture_clusters,
)
from sensors.thingsboard.regional_qualification_client import (
    connection_options,
    validate_request,
)
from sensors.thingsboard import regional_qualification_client as client
from tests.support.k8s_manifest_support import pod_spec_of

ROOT = Path(__file__).parents[2]
IDENTITY = FixtureIdentity("ihv-pg-qual-20261008t033000z")


def primary():
    """Read the actual maintained source, including its production fence annotations."""
    return yaml.safe_load(
        (ROOT / "sensors/thingsboard/k8s/native/00-postgres.yaml").read_text()
    )


def created_cluster():
    """Provide an API identity around a real generated fixture specification."""
    resource = fixture_clusters(primary(), IDENTITY)["east"]
    resource["metadata"].update(uid="cluster-uid", resourceVersion="123")
    return resource


def test_fixture_generation_preserves_source_and_isolates_all_storage_and_credentials():
    """New fixtures preserve the image while excluding source fences, claims, and secrets."""
    source = primary()
    source["spec"]["certificates"] = {"serverTLSSecret": "production-server"}
    source["spec"]["managed"] = {"roles": [{"passwordSecret": {"name": "production-role"}}]}
    source["spec"]["backup"] = {"barmanObjectStore": {"destinationPath": "s3://production"}}
    original = deepcopy(source)
    fixtures = fixture_clusters(source, IDENTITY, excluded_nodes=["excluded.example"])
    assert source == original
    assert len(fixtures) == 4
    for role, fixture in fixtures.items():
        spec = fixture["spec"]
        assert fixture["metadata"]["name"] == IDENTITY.name(role)
        assert "annotations" not in fixture["metadata"]
        assert "certificates" not in spec and "managed" not in spec and "backup" not in spec
        assert spec["imageName"] == source["spec"]["imageName"]
        assert spec["instances"] == 1
        assert spec["resources"]["requests"] == spec["resources"]["limits"]
        assert spec["affinity"]["nodeSelector"]["topology.kubernetes.io/region"] == (
            "us-west" if role == "west" else "pacific" if role == "pacific" else "us-east"
        )
        assert "tolerations" not in spec["affinity"]
        if role == "pacific":
            assert (
                spec["affinity"]["nodeSelector"]["kubernetes.io/hostname"]
                == "fiona.its.hawaii.edu"
            )
        exclusion = spec["affinity"]["nodeAffinity"][
            "requiredDuringSchedulingIgnoredDuringExecution"
        ]["nodeSelectorTerms"][0]["matchExpressions"][-1]
        assert exclusion == {
            "key": "kubernetes.io/hostname",
            "operator": "NotIn",
            "values": ["excluded.example"],
        }
        storage_class = "rook-ceph-block" + (
            "" if role == "west" else "-pacific" if role == "pacific" else "-east"
        )
        for field in ("storage", "walStorage"):
            assert spec[field] == {"size": "2Gi", "storageClass": storage_class}
        params = spec["postgresql"]["parameters"]
        assert all(
            params[key] == "on" for key in ("fsync", "full_page_writes", "wal_init_zero")
        )
        assert params["wal_recycle"] == "off"
        assert params["wal_keep_size"] == "16MB"
        assert "synchronous" not in spec["postgresql"]
        if role == "west":
            assert spec["bootstrap"]["initdb"]["dataChecksums"]
            assert "replica" not in spec
        else:
            assert spec["bootstrap"]["pg_basebackup"]["secret"] == {
                "name": IDENTITY.application_secret
            }
            connection = spec["externalClusters"][0]
            assert connection["connectionParameters"]["sslmode"] == "verify-full"
            assert connection["connectionParameters"]["host"] == (
                IDENTITY.name("west") + "-rw.nrp-thingsboard.svc"
            )
            for field, suffix in (
                ("sslKey", "replication"),
                ("sslCert", "replication"),
                ("sslRootCert", "ca"),
            ):
                assert connection[field]["name"] == IDENTITY.name("west") + "-" + suffix


@pytest.mark.parametrize(
    "prefix",
    [
        "thingsboard-native-postgres",
        "ihv-pg-qual-production",
        "ihv-pg-qual-20261008t033000z-extra",
    ],
)
def test_identity_rejects_production_or_unbounded_names(prefix):
    """A shared-looking prefix alone cannot authorize an arbitrary Cluster name."""
    with pytest.raises(QualificationError):
        FixtureIdentity(prefix)


@pytest.mark.parametrize("change", ["uid", "namespace", "name", "label", "kind"])
def test_hibernation_and_cleanup_refuse_changed_api_identity(change):
    """Recorded UIDs and exact fixture ownership gate every destructive request."""
    resource = created_cluster()
    owned = OwnedCluster.created(IDENTITY, resource)
    if change == "kind":
        resource["kind"] = "Deployment"
    elif change == "label":
        resource["metadata"]["labels"][RUN_LABEL] = "another-run"
    else:
        resource["metadata"][change] = "production-or-replacement"
    with pytest.raises(QualificationError):
        owned.hibernate(resource, True)
    with pytest.raises(QualificationError):
        owned.delete_options(resource)


def test_hibernation_preserves_annotations_and_tests_current_complete_specification():
    """A stale read cannot silently overwrite a replacement or a concurrent specification."""
    resource = created_cluster()
    resource["metadata"]["annotations"] = {"retained": "value"}
    owned = OwnedCluster.created(IDENTITY, resource)
    patch = owned.hibernate(resource, True)
    assert patch[0] == {"op": "test", "path": "/metadata/uid", "value": "cluster-uid"}
    assert patch[1]["value"] == "123"
    assert patch[3]["path"] == "/spec" and patch[3]["value"] == resource["spec"]
    assert patch[-1]["value"] == {"retained": "value", "cnpg.io/hibernation": "on"}
    assert "cnpg.io/hibernation" not in resource["metadata"]["annotations"]
    assert owned.delete_options(resource)["preconditions"] == {
        "uid": "cluster-uid",
        "resourceVersion": "123",
    }


def test_pacific_placement_changes_only_the_owned_host_and_preserves_other_constraints():
    """Move only owned Pacific compute while preserving claims and storage settings."""
    resource = fixture_clusters(primary(), IDENTITY)["pacific"]
    resource["metadata"].update(uid="pacific-uid", resourceVersion="44")
    resource["spec"]["affinity"]["nodeSelector"].pop("kubernetes.io/hostname")
    before = deepcopy(resource)
    owned = OwnedCluster.created(IDENTITY, resource)
    patch = owned.regional_placement(resource)
    assert patch[3]["path"] == "/spec" and patch[3]["value"] == before["spec"]
    expected = deepcopy(before["spec"]["affinity"])
    expected["nodeSelector"]["kubernetes.io/hostname"] = "fiona.its.hawaii.edu"
    assert patch[-1] == {"op": "add", "path": "/spec/affinity", "value": expected}
    assert resource == before
    west_resource = fixture_clusters(primary(), IDENTITY)["west"]
    west_resource["metadata"].update(uid="west-uid", resourceVersion="45")
    with pytest.raises(QualificationError):
        OwnedCluster.created(IDENTITY, west_resource).regional_placement(west_resource)


@pytest.mark.parametrize("role", ["east", "east-reseed"])
def test_east_placement_preserves_exclusions_and_is_idempotent(role):
    """Both East fixtures keep storage and exclusion guards when selecting MGHPCC compute."""
    resource = fixture_clusters(primary(), IDENTITY, excluded_nodes=["excluded.example"])[role]
    resource["metadata"].update(uid="east-uid", resourceVersion="55")
    affinity = resource["spec"]["affinity"]
    affinity["nodeSelector"].pop("topology.kubernetes.io/zone")
    expressions = affinity["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"][
        "nodeSelectorTerms"
    ][0]["matchExpressions"]
    expressions[:] = [item for item in expressions if item["operator"] == "NotIn"]
    owned = OwnedCluster.created(IDENTITY, resource)
    patch = owned.regional_placement(resource)
    updated = patch[-1]["value"]
    assert updated["nodeSelector"]["topology.kubernetes.io/zone"] == "mghpcc"
    updated_expressions = updated["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"]
    assert len(updated_expressions) == 2
    assert updated_expressions[0] == expressions[0]
    assert updated_expressions[1]["values"] == [
        "service-01.nrp.mghpcc.org",
        "service-02.nrp.mghpcc.org",
    ]
    resource["spec"]["affinity"] = updated
    assert owned.regional_placement(resource)[-1]["value"] == updated


def test_client_projects_only_owned_credentials_without_api_or_production_mounts():
    """The probe uses one fixture Secret and verified regional CAs with no API token."""
    config, job = client_resources(IDENTITY, "bounded source")
    assert config["immutable"]
    pod = pod_spec_of(job)
    assert not pod["automountServiceAccountToken"]
    assert job["spec"]["activeDeadlineSeconds"] == 3600
    assert job["spec"]["backoffLimit"] == 0
    assert all("persistentVolumeClaim" not in volume for volume in pod["volumes"])
    assert len(pod["volumes"]) == 4
    assert (
        pod["containers"][0]["env"][1]["valueFrom"]["secretKeyRef"]["name"]
        == IDENTITY.application_secret
    )
    for volume in pod["volumes"]:
        if "secret" in volume:
            assert volume["secret"]["items"] == [{"key": "ca.crt", "path": "ca.crt"}]
    without_reseed = client_resources(IDENTITY, "bounded source", generation=2)[1]
    assert len(pod_spec_of(without_reseed)["volumes"]) == 4
    later = client_resources(IDENTITY, "bounded source", generation=2, include_reseed=True)[1]
    assert len(pod_spec_of(later)["volumes"]) == 5


def test_auxiliary_cleanup_requires_a_recorded_cluster_owner_and_current_uid():
    """Production claims and replacement child objects cannot cross fixture cleanup."""
    pvc = {
        "kind": "PersistentVolumeClaim",
        "metadata": {
            "name": IDENTITY.name("east") + "-1",
            "namespace": NAMESPACE,
            "uid": "pvc-uid",
            "resourceVersion": "99",
            "ownerReferences": [
                {
                    "kind": "Cluster",
                    "apiVersion": "postgresql.cnpg.io/v1",
                    "name": IDENTITY.name("east"),
                    "uid": "cluster-uid",
                }
            ],
        },
    }
    owners = {IDENTITY.name("east"): "cluster-uid"}
    assert (
        auxiliary_delete_options(IDENTITY, pvc, "pvc-uid", cluster_uids=owners)[
            "preconditions"
        ]["uid"]
        == "pvc-uid"
    )
    for invalid in ("replacement-uid", ""):
        with pytest.raises(QualificationError):
            auxiliary_delete_options(IDENTITY, pvc, invalid, cluster_uids=owners)
    pvc["metadata"]["ownerReferences"][0]["name"] = "thingsboard-postgres-east"
    with pytest.raises(QualificationError):
        auxiliary_delete_options(IDENTITY, pvc, "pvc-uid", cluster_uids=owners)


@pytest.mark.parametrize(
    "probe_request",
    [
        {"role": "west", "action": "sql", "sql": "DROP DATABASE"},
        {"role": "production", "action": "status"},
        {"role": "west", "action": "write", "id": True},
        {"role": "west", "action": "write", "id": 1001},
        {"role": "east", "action": "wait", "target": "bad"},
        {"role": "west", "action": "status", "host": "production"},
    ],
)
def test_sql_interface_rejects_unbounded_or_arbitrary_requests(probe_request):
    """Only fixed SQL operations can reach a declared fixture endpoint."""
    with pytest.raises(ValueError):
        validate_request(probe_request)


def test_sql_options_preserve_hostname_verification_and_bound_connection_time():
    """A fixture connection cannot downgrade TLS or select a production hostname."""
    options = connection_options(IDENTITY.prefix, "east", "private-password")
    assert options["host"] == IDENTITY.name("east") + "-rw.nrp-thingsboard.svc"
    assert options["sslmode"] == "verify-full"
    assert options["sslrootcert"] == "/ca/east/ca.crt"
    assert options["connect_timeout"] == 5
    with pytest.raises(ValueError):
        connection_options("thingsboard-native-postgres", "west", "private-password")


def test_client_uses_autocommit_without_a_transaction_context(monkeypatch, capsys):
    """The real CHECKPOINT operation must not enter a connection transaction context."""

    class Connection:
        autocommit = False
        closed = False

        def close(self):
            self.closed = True

        def __enter__(self):
            pytest.fail("A connection context starts a transaction even with autocommit.")

    connection = Connection()
    monkeypatch.setenv("QUALIFICATION_PREFIX", IDENTITY.prefix)
    monkeypatch.setenv("PGPASSWORD", "private-password")
    monkeypatch.setattr(
        client.sys, "stdin", io.StringIO('{"role":"west","action":"checkpoint"}')
    )
    monkeypatch.setattr(client.psycopg2, "connect", lambda **options: connection)

    def execute(current, probe_request):
        assert current.autocommit
        assert probe_request["action"] == "checkpoint"
        return {"verified": True}

    monkeypatch.setattr(client, "execute", execute)
    client.main()
    assert connection.closed
    assert json.loads(capsys.readouterr().out) == {"ok": True, "verified": True}


def test_database_errors_do_not_expose_exception_text_or_credentials(monkeypatch, capsys):
    """An unreachable fixture returns a failure status without leaking connection details."""
    monkeypatch.setenv("QUALIFICATION_PREFIX", IDENTITY.prefix)
    monkeypatch.setenv("PGPASSWORD", "private-password")
    monkeypatch.setattr(client.sys, "stdin", io.StringIO('{"role":"west","action":"status"}'))

    def fail(**options):
        raise client.psycopg2.OperationalError(
            "private-password and sensitive connection details"
        )

    monkeypatch.setattr(client.psycopg2, "connect", fail)
    with pytest.raises(SystemExit) as exit_status:
        client.main()
    assert exit_status.value.code == 1
    output = capsys.readouterr().out
    assert "private-password" not in output
    assert json.loads(output) == {"ok": False, "error": "database", "sqlstate": None}


def test_recovery_role_stops_mutation_before_any_write_sql():
    """A replica request fails before CREATE, INSERT, CHECKPOINT, or WAL switching."""

    class Cursor:
        statements = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def execute(self, statement):
            self.statements.append(statement)

        def fetchone(self):
            return True, True

    class Connection:
        info = type("Info", (), {"ssl_in_use": True})()
        current = Cursor()

        def cursor(self):
            return self.current

    connection = Connection()
    for action in ("initialize", "write", "switch", "checkpoint"):
        with pytest.raises(ValueError, match="read-only"):
            client.execute(connection, {"role": "east", "action": action, "id": 1})
    assert len(connection.current.statements) == 4
    assert all("pg_is_in_recovery" in sql for sql in connection.current.statements)
