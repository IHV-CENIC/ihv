"""Behavior of the weekly dependency audit with fake registries and advisory answers."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
import json
from pathlib import Path
import subprocess
from typing import Any

import pytest

from dev.tools import check_exiftool_pin, image_pins
from dev.tools import dependency_audit as audit
from dev.tools.dependency_audit import Finding, Hold, ImageRule, Response


CODENAMES = {"bookworm": 12, "trixie": 13}
TODAY = date(2026, 12, 22)


class FakeWeb:
    """Answer each URL from a table and keep the requests in order."""

    def __init__(self, answers: Mapping[str, Response | Any]) -> None:
        """Keep the answers. A value that is not a ``Response`` is a JSON body."""
        self.answers = answers
        self.calls: list[tuple[str, dict[str, str], bytes | None]] = []

    def __call__(self, url: str, headers: Mapping[str, str], data: bytes | None) -> Response:
        """Return the answer of ``url``, or HTTP 404."""
        self.calls.append((url, dict(headers), data))
        answer = self.answers.get(url)
        if answer is None:
            return Response(404, {}, b"")
        if isinstance(answer, Response):
            return answer
        return Response(200, {}, json.dumps(answer).encode())


def _config(**changes: Any) -> audit.Config:
    values: dict[str, Any] = {
        "images": {},
        "moved": {},
        "ignored_images": {},
        "codenames": CODENAMES,
        "holds": (),
    }
    return audit.Config(**{**values, **changes})


def _tags_url(name: str) -> str:
    host, repository = audit.registry_path(name)
    return f"https://{host}/v2/{repository}/tags/list?n=1000"


def test_a_variant_keeps_words_and_marks_numbers_and_debian_codenames() -> None:
    """Numbers and codenames become marks, so a prerelease tag gets its own variant."""
    assert audit.variant("3.14.7-slim-trixie", CODENAMES) == ("#.#.#-slim-@", (3, 14, 7, 13))
    assert audit.variant("bookworm-slim", CODENAMES) == ("@-slim", (12,))
    assert audit.variant("3.16.0a2-slim-trixie", CODENAMES)[0] == "#.#.#a#-slim-@"
    assert audit.variant("latest", CODENAMES) == ("latest", ())


def test_the_newest_tag_keeps_the_variant_the_stable_line_and_optionally_the_major() -> None:
    """Odd nginx minors, other variants, and older tags never count as newer."""
    tags = [
        "1.30.9-alpine",
        "1.31.7-alpine",
        "1.32.0-alpine-perl",
        "1.30.10-alpine",
        "2.0.1-alpine",
    ]
    even_minor = ImageRule(stable="even-minor")
    assert audit.newest_tag("1.30.9-alpine", tags, CODENAMES, even_minor) == "2.0.1-alpine"
    assert (
        audit.newest_tag("1.30.9-alpine", tags, CODENAMES, even_minor, same_major=True)
        == "1.30.10-alpine"
    )
    assert audit.newest_tag("1.30.9-alpine", ["1.31.7-alpine"], CODENAMES, even_minor) is None
    assert audit.newest_tag("bookworm-slim", ["trixie-slim"], CODENAMES, None) == "trixie-slim"
    assert audit.newest_tag("stable", ["stable", "1.0"], CODENAMES, None) is None
    lts = ImageRule(stable="ubuntu-lts")
    assert audit.newest_tag("24.04", ["24.10", "25.04", "26.04"], CODENAMES, lts) == "26.04"


def test_the_tag_list_gets_an_anonymous_token_and_follows_each_page() -> None:
    """A 401 challenge leads to a token request, and a Link header to the next page."""
    first = _tags_url("ghcr.io/nginx/nginx-unprivileged")
    second = "https://ghcr.io/v2/nginx/nginx-unprivileged/tags/list?last=b&n=1000"
    challenge = 'Bearer realm="https://ghcr.io/token",service="ghcr.io",scope="x"'
    pages = iter(
        [
            Response(401, {"www-authenticate": challenge}, b""),
            Response(200, {"link": f'<{second[15:]}>; rel="next"'}, b'{"tags": ["a", "b"]}'),
            Response(200, {}, b'{"tags": ["c"]}'),
        ]
    )
    token_url = (
        "https://ghcr.io/token?scope=repository%3Anginx%2Fnginx-unprivileged%3Apull"
        "&service=ghcr.io"
    )
    calls: list[tuple[str, dict[str, str]]] = []

    def fetch(url: str, headers: Mapping[str, str], data: bytes | None) -> Response:
        calls.append((url, dict(headers)))
        if url == token_url:
            return Response(200, {}, b'{"token": "t"}')
        return next(pages)

    assert audit.list_tags("ghcr.io/nginx/nginx-unprivileged", fetch) == ["a", "b", "c"]
    assert [url for url, _ in calls] == [first, token_url, first, second]
    assert calls[-1][1] == {"Authorization": "Bearer t"}
    assert audit.registry_path("python") == ("registry-1.docker.io", "library/python")
    assert audit.registry_path("rclone/rclone") == ("registry-1.docker.io", "rclone/rclone")


def test_image_findings_split_major_lines_and_find_moved_or_lagging_sources() -> None:
    """Our line and a newer major are two findings, and a lagging copy is a source finding."""
    refs = [
        image_pins.parse("postgres:16.9", "db.yaml", 1),
        image_pins.parse("nginxinc/nginx-unprivileged:1.30.6-alpine", "old.yaml", 1),
        image_pins.parse("ghcr.io/nginx/nginx-unprivileged:1.30.9-alpine3.24", "web.yaml", 1),
        image_pins.parse(image_pins.OUR_REGISTRY + "ihv-api:1", "api.yaml", 1),
        image_pins.parse("ihv/local-build:1", "compose.yml", 1),
    ]
    web = FakeWeb(
        {
            _tags_url("postgres"): {"tags": ["16.9", "16.11", "19.0", "19rc1"]},
            _tags_url("nginxinc/nginx-unprivileged"): {"tags": ["1.30.6-alpine"]},
            _tags_url("ghcr.io/nginx/nginx-unprivileged"): {"tags": ["1.30.6-alpine3.24"]},
            _tags_url("nginx"): {"tags": ["1.30.9", "1.31.2"]},
        }
    )
    errors: list[str] = []
    config = _config(
        images={
            "nginx": ImageRule(stable="even-minor"),
            "ghcr.io/nginx/nginx-unprivileged": ImageRule(
                stable="even-minor", follows="nginx"
            ),
        },
        moved={"nginxinc/nginx-unprivileged": "ghcr.io/nginx/nginx-unprivileged"},
        ignored_images={"ihv/local-build": "built on the host"},
    )
    found = audit.image_findings(refs, config, web, errors)
    assert errors == []
    assert {(f.kind, f.name, f.current, f.latest) for f in found} == {
        ("image", "postgres", "16.9", "16.11"),
        ("image-major", "postgres", "16.9", "19.0"),
        ("image-source", "nginxinc/nginx-unprivileged", "1.30.6-alpine", ""),
        ("image-source", "ghcr.io/nginx/nginx-unprivileged", "1.30.6", "1.30.9"),
    }
    assert not any("ihv-api" in url or "local-build" in url for url, _, _ in web.calls)


def test_a_failed_tag_list_is_a_lookup_error_and_not_a_silent_pass() -> None:
    """A registry that refuses the list adds an error line for the image."""
    errors: list[str] = []
    found = audit.image_findings(
        [image_pins.parse("busybox:1.37.0", "a.yaml", 1)], _config(), FakeWeb({}), errors
    )
    assert found == []
    assert errors == ["image busybox: tag list gave HTTP 404"]


def test_requirement_files_give_ranges_and_exact_pins_and_report_unreadable_lines() -> None:
    """Options, comments, and blank lines are skipped, and a bad line is an error."""
    errors: list[str] = []
    read = audit.read_requirements(
        {
            "requirements.txt": (
                "-r base.txt\n# note\nDagster==1.13.18  # pinned\nboto3>=1.4,<2\nrich\n"
            ),
            "bad/requirements.txt": "not a requirement !!\n",
        },
        errors,
    )
    assert dict(read.ranges) == {
        ("dagster", "==1.13.18"): frozenset({"requirements.txt"}),
        ("boto3", "<2,>=1.4"): frozenset({"requirements.txt"}),
    }
    assert dict(read.pins) == {("dagster", "1.13.18"): frozenset({"requirements.txt"})}
    assert len(errors) == 1
    assert errors[0].startswith("pypi bad/requirements.txt: unreadable requirement")


def test_a_hashed_requirement_keeps_its_pin_without_its_hash_options() -> None:
    """A backslash continues a line, and the hash options after a requirement are left out."""
    errors: list[str] = []
    read = audit.read_requirements(
        {
            "img/archive-requirements.txt": (
                "barman==3.20.1 --hash=sha256:aa \\\n    --hash=sha256:bb\n"
                "six==1.17.0 --hash=sha256:cc\n"
            )
        },
        errors,
    )
    assert errors == []
    assert dict(read.pins) == {
        ("barman", "3.20.1"): frozenset({"img/archive-requirements.txt"}),
        ("six", "1.17.0"): frozenset({"img/archive-requirements.txt"}),
    }


def test_a_dockerfile_gives_the_versioned_words_of_its_pip_install_commands() -> None:
    """Options and their values, paths, variables, bare names, and comments give nothing."""
    text = (
        "# RUN pip install skipped==1.0\n"
        "RUN python -m venv /venv \\\n"
        '    && "${VIRTUAL_ENV}/bin/pip" install --no-cache-dir \\\n'
        "      --requirement /tmp/requirements.txt -c constraints.txt \\\n"
        '      "boto3>=1.43.74" \\\n      "rasterio==1.5.1" \\\n    && pip check\n'
        'RUN pip3 install "GDAL==${GDAL_VERSION}" ./local numpy; pip install pip==26.2.1\n'
        "RUN python -m pip install --upgrade 'uvicorn[standard]>=0.52.3,<1' || true\n"
    )
    assert audit.dockerfile_requirements(text) == (
        "boto3>=1.43.74\nrasterio==1.5.1\npip==26.2.1\nuvicorn[standard]>=0.52.3,<1\n"
    )


def test_the_sources_are_tracked_requirement_files_and_dockerfiles_outside_records(
    tmp_path: Path,
) -> None:
    """Any requirements .txt name counts. A Dockerfile with no versioned pin is left out."""
    files = {
        "requirements.txt": "rich==14.0.0\n",
        "img/archive-requirements.txt": "six==1.17.0\n",
        "img/Dockerfile.app": 'RUN pip install "boto3==1.44.19"\n',
        "img/Dockerfile.plain": "RUN pip install boto3\n",
        "tmp/requirements.txt": "old==1.0\n",
    }
    for path, text in files.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text)
    (tmp_path / "untracked-requirements.txt").write_text("new==1.0\n")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", *files], check=True)
    assert audit.requirement_sources(tmp_path) == {
        "requirements.txt": "rich==14.0.0\n",
        "img/archive-requirements.txt": "six==1.17.0\n",
        "img/Dockerfile.app": "boto3==1.44.19\n",
    }


def test_pypi_findings_report_pins_and_caps_that_leave_out_the_newest_final_release() -> None:
    """Prereleases and fully yanked releases never count as the newest release."""
    file = [{"yanked": False}]
    web = FakeWeb(
        {
            audit.PYPI_URL.format(name="dagster"): {
                "releases": {"1.13.18": file, "1.13.35": file, "1.14.0rc1": file}
            },
            audit.PYPI_URL.format(name="boto3"): {
                "releases": {"1.44.0": file, "2.0.0": [{"yanked": True}]}
            },
            audit.PYPI_URL.format(name="cryptography"): {"releases": {"51.0.1": file}},
        }
    )
    read = audit.Requirements(
        {
            ("dagster", "==1.13.18"): frozenset({"r.txt"}),
            ("boto3", "<2,>=1.4"): frozenset({"r.txt"}),
            ("cryptography", "<51,>=50"): frozenset({"r.txt"}),
        },
        {},
    )
    errors: list[str] = []
    found = audit.pypi_findings(read, web, errors)
    assert errors == []
    assert [(f.name, f.current, f.latest) for f in found] == [
        ("cryptography", "<51,>=50", "51.0.1"),
        ("dagster", "==1.13.18", "1.13.35"),
    ]


def test_npm_findings_compare_each_locked_direct_dependency_with_the_latest_tag(
    tmp_path: Path,
) -> None:
    """A scoped name is encoded, and a dependency on its latest version is no finding."""
    (tmp_path / "app").mkdir()
    (tmp_path / "app/package.json").write_text(
        json.dumps(
            {"dependencies": {"@hono/node-server": "^2"}, "devDependencies": {"vite": "^8"}}
        )
    )
    (tmp_path / "app/package-lock.json").write_text(
        json.dumps(
            {
                "packages": {
                    "": {"name": "app"},
                    "node_modules/@hono/node-server": {"version": "2.1.5"},
                    "node_modules/vite": {"version": "8.4.5"},
                    "node_modules/vite/node_modules/esbuild": {"version": "0.30.0"},
                    "node_modules/linked": {"version": "1.0.0", "link": True},
                }
            }
        )
    )
    project = audit.npm_project(tmp_path, "app/package-lock.json")
    assert dict(project.direct) == {"@hono/node-server": "2.1.5", "vite": "8.4.5"}
    assert project.locked == {
        ("@hono/node-server", "2.1.5"),
        ("vite", "8.4.5"),
        ("esbuild", "0.30.0"),
    }
    web = FakeWeb(
        {
            audit.NPM_URL.format(name="@hono%2Fnode-server"): {
                "dist-tags": {"latest": "2.1.13"}
            },
            audit.NPM_URL.format(name="vite"): {"dist-tags": {"latest": "8.4.5"}},
        }
    )
    errors: list[str] = []
    found = audit.npm_findings([project], web, errors)
    assert errors == []
    assert found == [
        Finding("npm", "@hono/node-server", "2.1.5", "2.1.13", ("app/package-lock.json",))
    ]
    assert all(headers == {"Accept": audit.NPM_ABBREVIATED} for _, headers, _ in web.calls)


def test_osv_findings_send_batches_and_keep_the_places_of_each_vulnerable_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each batch holds at most the batch size, and only versions with advisories count."""
    monkeypatch.setattr(audit, "OSV_BATCH_SIZE", 2)
    batches: list[list[dict[str, Any]]] = []

    def fetch(url: str, headers: Mapping[str, str], data: bytes | None) -> Response:
        assert url == audit.OSV_BATCH_URL
        assert data is not None
        queries = json.loads(data)["queries"]
        batches.append(queries)
        results = [
            {"vulns": [{"id": "GHSA-2"}, {"id": "GHSA-1"}]}
            if query["package"]["name"] == "filelock"
            else {}
            for query in queries
        ]
        return Response(200, {}, json.dumps({"results": results}).encode())

    packages = {
        ("PyPI", "filelock", "4.2.9"): {".venv"},
        ("PyPI", "rich", "14.0.0"): {".venv"},
        ("npm", "vite", "8.4.5"): {"package-lock.json"},
    }
    errors: list[str] = []
    found = audit.osv_findings(packages, fetch, errors)
    assert errors == []
    assert [len(batch) for batch in batches] == [2, 1]
    assert found == [
        Finding("vulnerability", "PyPI:filelock", "4.2.9", "", (".venv",), "GHSA-1, GHSA-2")
    ]


def test_installed_distributions_come_from_the_site_packages_of_each_environment(
    tmp_path: Path,
) -> None:
    """A distribution's metadata gives its normalized name and version."""
    site = tmp_path / "venv/lib/python3.14/site-packages/File_Lock-4.2.9.dist-info"
    site.mkdir(parents=True)
    (site / "METADATA").write_text("Metadata-Version: 2.1\nName: File_Lock\nVersion: 4.2.9\n")
    found = audit.environment_packages([tmp_path / "venv"])
    assert dict(found) == {("file-lock", "4.2.9"): {str(tmp_path / "venv")}}
    with pytest.raises(ValueError, match="no lib/python"):
        audit.environment_packages([tmp_path])


def test_holds_cover_matching_findings_until_their_review_date() -> None:
    """A hold names a kind, a name, and optionally one version, and it expires."""
    postgres = Finding("image-major", "postgres", "16.9", "19.0", ("db.yaml",))
    patch = Finding("image", "postgres", "16.9", "16.11", ("db.yaml",))
    vite = Finding("npm", "vite", "8.3.5", "8.4.5", ("package-lock.json",))
    major = Hold("image-major", "postgres", "Major upgrade not qualified", date(2027, 3, 1))
    old_vite = Hold("npm", "vite", "Old reason", date(2026, 12, 1), "8.3.5")
    unused = Hold("pypi", "rich", "Waiting", date(2027, 1, 1), "==14.0.0")
    result = audit.judge([postgres, patch, vite], [], [major, old_vite, unused], TODAY)
    assert result.held == ((postgres, major),)
    assert result.open == (patch, vite)
    assert result.expired == (old_vite,)
    assert result.unused == (unused,)
    assert result.failed
    only_images = audit.judge(
        [postgres], [], [major, old_vite, unused], TODAY, ["image-major"]
    )
    assert not only_images.failed
    assert only_images.unused == ()


def test_the_config_loader_rejects_a_hold_without_a_reason_or_a_known_stable_line() -> None:
    """Each hold needs a known kind, a name, a reason, and an ISO review date."""
    good = {"kind": "npm", "name": "vite", "reason": "r", "review": "2027-01-01"}
    loaded = audit.load_config(json.dumps({"holds": [good]}))
    assert loaded.holds == (Hold("npm", "vite", "r", date(2027, 1, 1)),)
    with pytest.raises(ValueError, match="hold 1"):
        audit.load_config(json.dumps({"holds": [{**good, "reason": ""}]}))
    with pytest.raises(ValueError):
        audit.load_config(json.dumps({"holds": [{**good, "review": "soon"}]}))
    with pytest.raises(ValueError, match="unknown stable line"):
        audit.load_config(json.dumps({"images": {"nginx": {"stable": "odd"}}}))


def test_our_config_names_known_stable_lines_and_a_reason_for_each_rule() -> None:
    """Our holds file parses, and each image rule and ignored image gives a reason."""
    data = json.loads(audit.CONFIG.read_text())
    config = audit.load_config(audit.CONFIG.read_text())
    assert all(rule.reason for rule in config.images.values())
    assert all(
        rule.follows in config.images for rule in config.images.values() if rule.follows
    )
    assert all(reason for reason in config.ignored_images.values())
    assert set(config.moved.values()) <= set(config.images)
    assert list(data["codenames"].values()) == sorted(data["codenames"].values())


def test_main_prints_and_writes_the_report_and_fails_only_without_a_hold(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A newer ExifTool fails the audit until a hold covers it."""
    record = {
        "status": "latest",
        "maturity": "released",
        "version": "99.10",
        "checksum_sha256": "0" * 64,
        "date": "2027-01-01T00:00:00",
    }
    web = FakeWeb({check_exiftool_pin.RELEASE_URL: record})
    config = tmp_path / "holds.json"
    config.write_text(json.dumps({"holds": []}))
    report = tmp_path / "out/report.json"
    argv = ["--config", str(config), "--report", str(report), "--only", "exiftool"]
    assert audit.main(argv, web, TODAY) == 1
    assert "exiftool exiftool" in capsys.readouterr().out
    written = json.loads(report.read_text())
    assert written["failed"] is True
    assert written["open"][0]["latest"] == "99.10"
    hold = {"kind": "exiftool", "name": "exiftool", "reason": "r", "review": "2027-01-31"}
    config.write_text(json.dumps({"holds": [hold]}))
    assert audit.main(argv, web, TODAY) == 0
    assert json.loads(report.read_text())["held"][0]["hold"]["review"] == "2027-01-31"
