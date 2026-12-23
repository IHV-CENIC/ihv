"""Ask Git what a deletion of a repository copy below ``tmp/`` or a scratchpad would lose.

A folder with a ``.git`` entry, or a bare repository, is a copy. Work is an uncommitted
change, a stash, or a commit that no branch or remote holds. A lock on a worktree, a linked
worktree of a clone, and a bare repository are work too. So is an untracked or ignored file,
unless it is a cache, a link, or an operating system file.

A linked worktree keeps a record in the shared Git folder of its repository, which apply
removes after the deletion. A submodule keeps its Git folder in its superproject, and that
folder has no record of the submodule's checkout, so a submodule has no record to remove.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath
import subprocess
from urllib.parse import urlsplit, urlunsplit

from dev.tools.tmp_audit.walk import CACHE_NAMES, Facts, is_system_file


class AuditError(Exception):
    """Git cannot answer a question that the audit needs."""


def git(root: Path, *args: str, ok: tuple[int, ...] = (0,)) -> str:
    """Run Git in a repository and return its standard output.

    Args:
        root: Repository or repository copy.
        *args: Git arguments.
        ok: Exit statuses that are answers, such as 1 for ``git grep`` without a match.

    Returns:
        The standard output.

    Raises:
        AuditError: Git exits with another status, so its output is not an answer.
    """

    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if result.returncode not in ok:
        detail = result.stderr.strip() or f"exit status {result.returncode}"
        raise AuditError(f"git {' '.join(args)}: {detail}")
    return result.stdout


def copy_risk(folder: Path) -> str | None:
    """Return the work that a deletion of a repository copy would lose, or ``None``.

    An untracked or ignored link, cache, or operating system file is not work. A link such as
    ``node_modules`` to the main checkout is an example. The status check takes no lock, so
    it changes no file in the copy.

    Args:
        folder: Folder with a ``.git`` entry, or a bare repository.

    Returns:
        The reason, or ``None`` when Git holds all of the copy's work elsewhere.
    """

    marker = folder / ".git"
    if not marker.exists():
        return "a bare repository"
    try:
        status = git(folder, "--no-optional-locks", "status", "--porcelain", "-z", "--ignored")
        for record in status.split("\0"):
            if not record:
                continue
            code, name = record[:2], record[3:].rstrip("/")
            if code not in ("??", "!!"):
                return "uncommitted changes"
            parts = PurePosixPath(name).parts
            if (
                (folder / name).is_symlink()
                or CACHE_NAMES.intersection(parts)
                or is_system_file(parts[-1])
            ):
                continue
            return (
                "untracked files" if code == "??" else "ignored files that Git does not hold"
            )
        head = git(folder, "rev-parse", "--verify", "--quiet", "HEAD", ok=(0, 1)).strip()
        holders = ("refs/heads", "refs/remotes")
        if head and not git(folder, "for-each-ref", "--count=1", "--contains", head, *holders):
            return "a commit that no branch holds"
        if marker.is_file():
            admin = Path(git(folder, "rev-parse", "--absolute-git-dir").strip())
            if (admin / "locked").exists():
                return "a locked worktree"
        else:
            if git(folder, "rev-list", "-n", "1", "--branches", "--not", "--remotes").strip():
                return "commits that no remote holds"
            if git(folder, "stash", "list").strip():
                return "a stash"
            if any((marker / "worktrees").glob("*")):
                return "linked worktrees"
    except AuditError:
        return "Git cannot read it"
    return None


def risks(facts: Facts, base: Path) -> tuple[str, ...]:
    """Return each copy of a walk with work at risk, relative to ``base``, with the reason."""

    found = []
    for copy in sorted(facts.copies):
        reason = copy_risk(copy)
        if reason:
            found.append(f"{copy.relative_to(base).as_posix()}: {reason}")
    return tuple(found)


def shared_folder(folder: Path) -> Path | None:
    """Return the shared Git folder of a linked worktree, or ``None`` for another folder.

    A linked worktree and a submodule both have a ``.git`` file. Only a linked worktree has a
    Git folder of its own below a shared one.
    """

    if not (folder / ".git").is_file():
        return None
    try:
        own, common = git(
            folder, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir"
        ).split("\n")[:2]
    except (AuditError, ValueError):
        return None
    return Path(common) if Path(own) != Path(common) else None


def shared_folders(facts: Facts) -> dict[Path, Path]:
    """Return the shared Git folder of each linked worktree of a walk, by worktree."""

    return {copy: common for copy in facts.copies if (common := shared_folder(copy))}


def worktree_records(shared: Mapping[Path, Path]) -> list[str]:
    """Return the worktrees whose Git record lives in a shared Git folder, as plan text."""

    return sorted(str(copy) for copy in shared)


def kept_copy(copy: Path) -> str:
    """Name the branch or remote outside a planned copy that holds its commits.

    A copy enters the plan only when a branch or a remote outside it holds its commits. A
    clone keeps its commits on a remote, and a linked worktree or a submodule on a branch of
    the Git folder that it shares. The address of a remote loses any user name or password.
    """

    marker = copy / ".git"
    if not marker.exists():
        return f"{copy}: a bare repository, which apply does not delete"
    try:
        if marker.is_dir():
            ref = _first_ref(copy, "refs/remotes")
            # A remote name can hold a slash. Git refuses two names where one starts the other.
            names = git(copy, "remote").split()
            remote = next((name for name in names if ref.startswith(f"{name}/")), None)
            if remote:
                address = _public_address(git(copy, "remote", "get-url", remote).strip())
                return f"{copy}: HEAD is on {ref}, of {address}"
        else:
            ref = _first_ref(copy, "refs/heads", "refs/remotes")
            if ref:
                common = git(copy, "rev-parse", "--path-format=absolute", "--git-common-dir")
                return f"{copy}: HEAD is on {ref}, in {common.strip()}"
    except AuditError:
        pass
    return f"{copy}: its commits, on a branch or a remote outside it"


def _first_ref(copy: Path, *prefixes: str) -> str:
    """Return the short name of the first branch below the prefixes that holds HEAD, or ``""``.

    A symbolic ref, such as ``origin/HEAD``, names no branch, so it does not count.
    """

    found = git(
        copy,
        "for-each-ref",
        "--contains",
        "HEAD",
        "--format=%(symref)%00%(refname)",
        *prefixes,
    )
    for line in found.splitlines():
        symbolic, _, name = line.partition("\0")
        if not symbolic and name:
            # The full name says which kind of ref it is, also for a branch named origin/main.
            for prefix in prefixes:
                if name.startswith(prefix + "/"):
                    return name.removeprefix(prefix + "/")
    return ""


def _public_address(url: str) -> str:
    """Return a remote address without the user name and password of a URL.

    An address that does not parse as a URL is not printed, so no password can reach the plan.
    """

    try:
        parts = urlsplit(url)
    except ValueError:
        return "a remote address that does not parse"
    if not parts.scheme:
        return url
    return urlunsplit(parts._replace(netloc=parts.netloc.rpartition("@")[2]))


def drop_records(records: Iterable[tuple[Path, Path]]) -> list[str]:
    """Remove the Git record of each deleted worktree, and return the records that stay.

    ``git worktree remove`` acts on the record of one worktree, unlike ``git worktree prune``.
    A record whose shared Git folder went with the deletion needs nothing.

    Args:
        records: Shared Git folder and path of each deleted worktree.

    Returns:
        Each worktree path whose record stays, with the error.
    """

    stays = []
    for common, path in records:
        if not common.is_dir():
            continue
        result = subprocess.run(
            ["git", "--git-dir", str(common), "worktree", "remove", str(path)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            stays.append(f"{path}: {result.stderr.strip() or result.returncode}")
    return stays
