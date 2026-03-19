"""
Git Utilities for XbirrBot.

Provides helpers for running shell commands (e.g. pip install)
and an optional git-pull updater that can fetch upstream changes
on startup.
"""

import asyncio
import shlex
from typing import Tuple

import config

from ..logging import LOGGER

logger = LOGGER(__name__)


def install_req(cmd: str) -> Tuple[str, str, int, int]:
    """Run a shell command synchronously and return its output.

    Returns:
        (stdout, stderr, returncode, pid)
    """

    async def _run():
        args = shlex.split(cmd)
        process = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate()
        return (
            stdout.decode("utf-8", "replace").strip(),
            stderr.decode("utf-8", "replace").strip(),
            process.returncode,
            process.pid,
        )

    return asyncio.get_event_loop().run_until_complete(_run())


def git():
    """Placeholder for git-based auto-update logic.

    To enable, uncomment the GitPython code below and add
    ``gitpython`` to requirements.txt.  The updater will pull
    from UPSTREAM_REPO / UPSTREAM_BRANCH defined in config and
    re-install requirements automatically.

    Environment requirements:
        - The ``git`` binary must be present in ``PATH``.
        - The working directory must be a valid git repository.
        - Any local uncommitted changes should be stashed or committed
          before calling this function; the pull will be performed with
          ``--hard`` reset on conflict to avoid blocking startup.
    """
    # from git import Repo
    # from git.exc import GitCommandError, InvalidGitRepositoryError
    #
    # REPO_LINK = config.UPSTREAM_REPO
    # if config.GIT_TOKEN:
    #     GIT_USERNAME = REPO_LINK.split("com/")[1].split("/")[0]
    #     TEMP_REPO = REPO_LINK.split("https://")[1]
    #     UPSTREAM_REPO = (
    #         f"https://{GIT_USERNAME}:{config.GIT_TOKEN}@{TEMP_REPO}"
    #     )
    # else:
    #     UPSTREAM_REPO = config.UPSTREAM_REPO
    #
    # try:
    #     repo = Repo()
    #     logger.info("Git client found (VPS deploy)")
    # except GitCommandError:
    #     logger.info("Invalid git command")
    # except InvalidGitRepositoryError:
    #     repo = Repo.init()
    #     origin = (
    #         repo.remote("origin")
    #         if "origin" in repo.remotes
    #         else repo.create_remote("origin", UPSTREAM_REPO)
    #     )
    #     origin.fetch()
    #     repo.create_head(
    #         config.UPSTREAM_BRANCH,
    #         origin.refs[config.UPSTREAM_BRANCH],
    #     )
    #     repo.heads[config.UPSTREAM_BRANCH].set_tracking_branch(
    #         origin.refs[config.UPSTREAM_BRANCH]
    #     )
    #     repo.heads[config.UPSTREAM_BRANCH].checkout(True)
    #     try:
    #         repo.create_remote("origin", config.UPSTREAM_REPO)
    #     except BaseException:
    #         pass
    #     nrs = repo.remote("origin")
    #     nrs.fetch(config.UPSTREAM_BRANCH)
    #     try:
    #         nrs.pull(config.UPSTREAM_BRANCH)
    #     except GitCommandError:
    #         repo.git.reset("--hard", "FETCH_HEAD")
    #     install_req("pip3 install --no-cache-dir -r requirements.txt")
    #     logger.info("Fetched updates from upstream repository.")
    pass
