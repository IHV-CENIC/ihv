"""Check how the move rewrites path, module, and quoted-name references in any text."""

from __future__ import annotations

from dev.tools.move_paths.plan import MovePlan, parse_moves
from dev.tools.move_paths.references import residual_names, rewrite_text

GIS_TRACKED = [
    "GIS/README.md",
    "GIS/ugcs/route_points.py",
    "GIS/ugcs/__init__.py",
    "tests/GIS/test_route_points.py",
    "other/GIS/keep.txt",
]


def _plan(map_text: str, tracked: list[str], texts: dict[str, str] | None = None) -> MovePlan:
    """Build a plan from map lines over ``tracked`` files."""
    return MovePlan.build(parse_moves([], map_text), tracked, texts or {})


def _rewrite(text: str, path: str, plan: MovePlan) -> str:
    """Return the rewritten text, and require no problem."""
    new_text, problems, _ = rewrite_text(text, path, plan)
    assert problems == []
    return new_text


def test_folder_rename_rewrites_paths_and_modules_but_not_prose() -> None:
    """A path or dotted name below a moved folder changes, and the prose word stays."""
    plan = _plan("GIS/ gis/\ntests/GIS/ tests/gis/", GIS_TRACKED)
    text = (
        "GIS data lives in `GIS/` and GIS/remote sensing notes.\n"
        "COPY GIS/ugcs/ /workspace/GIS/ugcs/\n"
        'RUN python -c "import GIS.ugcs.route_points" && $ROOT/GIS/ugcs/route_points.py\n'
        "changes: [GIS/**/*, tests/GIS/test_route_points.py]\n"
        "keep other/GIS/keep.txt and the comment sorter/GIS\n"
    )

    assert _rewrite(text, "notes.txt", plan) == (
        "GIS data lives in `gis/` and GIS/remote sensing notes.\n"
        "COPY gis/ugcs/ /workspace/gis/ugcs/\n"
        'RUN python -c "import gis.ugcs.route_points" && $ROOT/gis/ugcs/route_points.py\n'
        "changes: [gis/**/*, tests/gis/test_route_points.py]\n"
        "keep other/GIS/keep.txt and the comment sorter/GIS\n"
    )


def test_markdown_path_resolves_from_its_own_folder_first() -> None:
    """A test path in ``tests/README.md`` is relative to ``tests/``, and links follow."""
    plan = _plan("tests/GIS/ tests/gis/", GIS_TRACKED)
    text = "| `GIS/test_route_points.py` | [route](GIS/test_route_points.py#L1) | `GIS/` |\n"

    assert _rewrite(text, "tests/README.md", plan) == (
        "| `gis/test_route_points.py` | [route](gis/test_route_points.py#L1) | `gis/` |\n"
    )
    top_only = _plan("GIS/ gis/", GIS_TRACKED)
    assert _rewrite("See `GIS/` and GIS/ugcs.\n", "tests/README.md", top_only) == (
        "See `GIS/` and gis/ugcs.\n"
    )


def test_encoded_space_in_a_link_still_names_the_moved_file() -> None:
    """A Markdown link with ``%20`` for a space follows the move and keeps the encoding."""
    plan = _plan("GIS/ gis/", ["GIS/data/IHV Sensors.csv", "sensors/README.md"])
    text = "[inventory](../GIS/data/IHV%20Sensors.csv) and `GIS/data/IHV Sensors.csv`\n"

    assert _rewrite(text, "sensors/README.md", plan) == (
        "[inventory](../gis/data/IHV%20Sensors.csv) and `gis/data/IHV Sensors.csv`\n"
    )


def test_moved_markdown_keeps_its_relative_links() -> None:
    """A moved document gets new relative links to the files that stay."""
    plan = _plan("docs/guide.md docs/deep/guide.md", ["docs/guide.md", "map/README.md"])

    assert _rewrite("[map](../map/README.md)\n", "docs/guide.md", plan) == (
        "[map](../../map/README.md)\n"
    )


def test_old_module_name_inside_a_new_package_name_is_not_rewritten_twice() -> None:
    """``stac`` becoming the package of ``stac_items`` does not move ``stac.items`` again."""
    plan = _plan(
        "cat/stac.py cat/stac/search.py\ncat/stac_items.py cat/stac/items.py",
        ["cat/stac.py", "cat/stac_items.py"],
    )
    text = "cat.stac_items.load and cat.stac.find, cat/stac_items.py and cat/stac.py\n"

    assert _rewrite(text, "notes.txt", plan) == (
        "cat.stac.items.load and cat.stac.search.find, "
        "cat/stac/items.py and cat/stac/search.py\n"
    )


def test_from_import_text_in_strings_and_documents_names_the_new_module() -> None:
    """A source-text assertion on an import keeps checking the import after the move."""
    plan = _plan("pkg/sorting/sorted_report.py pkg/sorting/report/build.py", ["pkg/x.py"])
    text = 'assert "from pkg.sorting import sorted_report" in SOURCE\n'

    assert _rewrite(text, "tests/test_x.py", plan) == (
        'assert "from pkg.sorting.report import build" in SOURCE\n'
    )


def test_from_import_list_in_a_command_names_each_new_package() -> None:
    """A ``from`` list outside Python code splits by new package, and a split gets a note."""
    plan = _plan(
        "pkg/rec/backup.py pkg/rec/protection/backup.py\n"
        "pkg/rec/odm.py pkg/rec/protection/odm.py\n"
        "pkg/rec/readback.py pkg/rec/mirror/readback.py",
        ["pkg/rec/keep.py"],
    )
    command = 'RUN python3 -c "from pkg.rec import backup, keep, readback, odm"\n'

    new_text, problems, notes = rewrite_text(command, "Dockerfile", plan)

    assert problems == []
    assert new_text == (
        'RUN python3 -c "from pkg.rec.protection import backup, odm; '
        'from pkg.rec import keep; from pkg.rec.mirror import readback"\n'
    )
    assert notes == ["line 1: check the import that now names 3 packages"]
    assert _rewrite('python3 -c "from pkg.rec import backup, odm"\n', "run.sh", plan) == (
        'python3 -c "from pkg.rec.protection import backup, odm"\n'
    )


def test_path_below_an_untracked_staging_folder_follows_the_move() -> None:
    """In a Dockerfile a path below a staging folder such as ``runtime/`` follows the move.

    The same path in code can be an S3 key, and a path below a tracked folder names another
    file, so both stay.
    """
    plan = _plan(
        "storage/rec/backup.py storage/rec/protection/backup.py\n"
        "storage/rec/reqs.txt storage/rec/protection/reqs.txt",
        ["storage/rec/keep.py", "tests/x.py"],
    )
    copy = "COPY runtime/storage/rec/reqs.txt /tmp/reqs.txt\n"
    staged = '"runtime/storage/rec/backup.py"\n'
    other = '"tests/storage/rec/backup.py"\n'

    assert _rewrite(copy, "Dockerfile", plan) == copy.replace("rec/", "rec/protection/")
    assert _rewrite(staged, "tests/test_ctx.py", plan) == staged
    assert _rewrite(other, "tests/test_ctx.py", plan) == other


def test_shell_repository_root_follows_the_new_script_depth() -> None:
    """A ``dirname`` chain that reached the repository root still reaches it after the move.

    A chain that reached another folder stays, because that folder can have moved too.
    """
    plan = _plan("storage/rec/deploy.sh storage/rec/protection/deploy.sh", ["storage/x.py"])
    text = (
        'repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)\n'
        'parent=$(cd "$(dirname "$0")/.." && pwd)\n'
    )

    assert _rewrite(text, "storage/rec/deploy.sh", plan) == text.replace(
        '")/../.."', '")/../../.."'
    )


def test_quoted_bare_names_follow_the_move_from_the_quoting_file() -> None:
    """A quoted file name is relative to the quoting file when the target is below it.

    A quoted module name stays bare only when the module sits directly in the quoting file's
    package. Otherwise it is complete, because a dotted name has no relative form.
    """
    plan = _plan("pkg/sorted_report.py pkg/report/build.py", ["pkg/sorted_report.py"])
    text = "Run `sorted_report.py` or `sorted_report`.\n"
    docstring = '"""Uses ``sorted_report`` and :mod:`sorted_report`."""\n'

    assert _rewrite(text, "pkg/README.md", plan) == (
        "Run `report/build.py` or `pkg.report.build`.\n"
    )
    assert _rewrite(text, "docs/guide.md", plan) == (
        "Run `pkg/report/build.py` or `pkg.report.build`.\n"
    )
    assert _rewrite(docstring, "pkg/report/other.py", plan) == (
        '"""Uses ``build`` and :mod:`pkg.report.build`."""\n'
    )


def test_copy_gives_a_moved_file_its_own_mirrored_destination() -> None:
    """A multi-file ``COPY`` that mirrors the source folder splits by new folder."""
    plan = _plan(
        "store/recovery/b.py store/recovery/mirror/b.py",
        ["store/recovery/a.py", "store/recovery/b.py"],
    )
    text = (
        "COPY store/recovery/a.py \\\n"
        "    store/recovery/b.py \\\n"
        "    /opt/ihv/store/recovery/\n"
        "COPY store/recovery/b.py /opt/ihv/\n"
    )

    assert _rewrite(text, "k8s/Dockerfile.mirror", plan) == (
        "COPY store/recovery/a.py /opt/ihv/store/recovery/\n"
        "COPY store/recovery/mirror/b.py /opt/ihv/store/recovery/mirror/\n"
        "COPY store/recovery/mirror/b.py /opt/ihv/\n"
    )


def test_non_python_file_moves_in_lists_and_attributes() -> None:
    """A moved codec keeps its references in attribute files and lists."""
    plan = _plan(
        "chirp/codecs/em500.js chirp/milesight/codecs/em500.js", ["chirp/codecs/em500.js"]
    )

    assert _rewrite("chirp/codecs/em500.js linguist-vendored\n", ".gitattributes", plan) == (
        "chirp/milesight/codecs/em500.js linguist-vendored\n"
    )


def test_path_joined_from_string_parts_follows_the_move() -> None:
    """``ROOT / "yolo" / "k8s"`` parts change in place, and a part alone stays a label."""
    tracked = ["yolo/k8s/cvat-values.yaml", "yolo/scripts/deploy_cvat.sh", "yolo/README.md"]
    plan = _plan("yolo/ vision/", tracked)
    text = (
        'values = REPO_ROOT / "yolo" / "k8s" / "cvat-values.yaml"\n'
        "script = (\n"
        "    REPO_ROOT\n"
        '    / "yolo"  # the CVAT folder\n'
        "    / 'scripts/deploy_cvat.sh'\n"
        ")\n"
        'dockerfile = _dockerfile("yolo")\n'
        'every = (REPO_ROOT / "yolo").rglob("*.py")\n'
        'remote = BUCKET / "yolo" / "frames"\n'
    )

    assert _rewrite(text, "tests/cvat/test_cvat.py", plan) == (
        'values = REPO_ROOT / "vision" / "k8s" / "cvat-values.yaml"\n'
        "script = (\n"
        "    REPO_ROOT\n"
        '    / "vision"  # the CVAT folder\n'
        "    / 'scripts/deploy_cvat.sh'\n"
        ")\n"
        'dockerfile = _dockerfile("yolo")\n'
        'every = (REPO_ROOT / "yolo").rglob("*.py")\n'
        'remote = BUCKET / "yolo" / "frames"\n'
    )


def test_url_route_that_names_a_folder_stays() -> None:
    """Below an absolute folder in code, only a tracked child follows the move."""
    plan = _plan("yolo/ vision/", ["yolo/sam3_shim/app.py", "yolo/README.md"])
    text = (
        '@app.get("/dense-video/yolo/")\n'
        'STATUS = api("/dense-video/api/yolo/" + role)\n'
        'APP = "/app/yolo/sam3_shim"\n'
    )

    assert _rewrite(text, "vision_app.py", plan) == text.replace(
        "/app/yolo/sam3_shim", "/app/vision/sam3_shim"
    )
    assert _rewrite("COPY yolo/ /app/yolo/\n", "Dockerfile", plan) == (
        "COPY vision/ /app/vision/\n"
    )
    assert _rewrite("workingDir: /app/yolo\n", "k8s/shim.yaml", plan) == (
        "workingDir: /app/vision\n"
    )


def test_line_that_names_the_new_path_keeps_the_old_one() -> None:
    """A line such as "rename `yolo/` to `vision/`" describes the move, so it stays."""
    plan = _plan("yolo/ vision/", ["yolo/README.md", "yolo/k8s/cvat-values.yaml"])
    text = (
        "We chose to rename `yolo/` to `vision/`. Read yolo/README.md.\n"
        "Deploy `yolo/` with yolo/k8s/cvat-values.yaml.\n"
    )

    assert _rewrite(text, "TODO.md", plan) == (
        "We chose to rename `yolo/` to `vision/`. Read vision/README.md.\n"
        "Deploy `vision/` with vision/k8s/cvat-values.yaml.\n"
    )


def test_sorted_source_list_stays_sorted() -> None:
    """A sorted ``.list`` file is sorted again, because a new name can sort elsewhere."""
    plan = _plan("GIS/ gis/", GIS_TRACKED)
    text = "GIS/ugcs/route_points.py\ncommon/x.py\n"
    unsorted = "zeta.py\nGIS/ugcs/route_points.py\n"

    assert _rewrite(text, "k8s/image-sources.list", plan) == (
        "common/x.py\ngis/ugcs/route_points.py\n"
    )
    assert _rewrite(unsorted, "k8s/image-sources.list", plan) == (
        "zeta.py\ngis/ugcs/route_points.py\n"
    )


def test_joined_path_with_a_new_folder_depth_gets_new_parts() -> None:
    """When the path gains a folder, the new parts replace the whole run of parts."""
    plan = _plan(
        "ingestion/dagster/sensors.py ingestion/dagster/defs/sensors.py",
        ["ingestion/dagster/sensors.py", "ingestion/dagster/assets.py"],
    )
    text = "source = (ROOT / 'ingestion' / \"dagster\" / 'sensors.py').read_text()\n"

    assert _rewrite(text, "tests/test_sensors.py", plan) == (
        "source = (ROOT / 'ingestion' / 'dagster' / 'defs' / 'sensors.py').read_text()\n"
    )


def test_rewrite_leaves_longer_module_names_alone() -> None:
    """A module whose name starts with the moved name keeps its references."""
    plan = _plan("pkg/sorting/sorted_report.py pkg/sorting/report/build.py", [])
    text = "pkg.sorting.sorted_report_options and pkg/sorting/sorted_report_options.py\n"

    assert _rewrite(text, "notes.txt", plan) == text


def test_residual_names_report_old_names_and_bare_folder_words() -> None:
    """An old name in a string or comment, and a bare moved folder in a script, get a note."""
    plan = _plan(
        "pkg/sorted_report.py pkg/report/build.py\nGIS/ gis/",
        ["pkg/sorted_report.py", *GIS_TRACKED],
    )
    source = (
        "SOURCE = 'x'\nassert 'sorted_report import' not in SOURCE\n# sorted_report\nGIS = 1\n"
    )

    assert residual_names(source, "tests/test_x.py", plan) == [
        "2: sorted_report",
        "3: sorted_report",
    ]
    assert residual_names('src = [\n  "GIS",\n]\n', "pyproject.toml", plan) == ["2: GIS"]
    assert residual_names("# GIS notes\nCOPY GIS /workspace/GIS\n", "Dockerfile", plan) == [
        "2: GIS"
    ]
    assert residual_names('"""GIS data."""\n', "tool.py", plan) == []
    assert residual_names("GIS data\n", "README.md", plan) == []
    assert residual_names("RUN touch /app/GIS/__init__.py\n", "Dockerfile", plan) == ["1: GIS"]
