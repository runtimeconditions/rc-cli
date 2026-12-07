"""Point the component lock at a published go-rc-profiler release.

Reads the release's checksums.txt, downloads the archives rc packages, checks each
against checksums.txt, hashes the executable inside, and rewrites the goProfiler
entry of distribution/components.lock.yaml. go.mod is updated separately, with
go get. Run from the repository root:

  python3 scripts/bump-go-profiler.py --tag v0.10.0
  python3 scripts/bump-go-profiler.py --latest

It refuses a release built against another core profile schema: that needs a
change to rc itself, so the bump is done by hand.

--latest takes the highest vMAJOR.MINOR.PATCH among the published releases, so a
patch to an older line released later does not count as the latest. --floor names
a version the open bump pull request already has; an older release is then left
alone. --decide-only stops once the release is chosen: it writes the outputs but
neither downloads the archives nor changes the lock. Nothing downloaded is run: rc's
CI checks the linked profiler against the lock.

When GITHUB_OUTPUT is set, it writes changed, previous, version and commit there.
"""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import urllib.request

import yaml


REPOSITORY = "https://github.com/runtimeconditions/go-rc-profiler"
API = "https://api.github.com/repos/runtimeconditions/go-rc-profiler"
RAW = "https://raw.githubusercontent.com/runtimeconditions/go-rc-profiler"
VERSION_RE = re.compile(r"^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
SCHEMA_SHA_RE = re.compile(r"^expected_source_sha256=([0-9a-f]{64})$", re.MULTILINE)
EXECUTABLE = "go-rc-profiler"


def fetch(url):
    headers = {"User-Agent": "rc-cli-bump-go-profiler"}
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as response:
        return response.read()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def parse_version(tag):
    match = VERSION_RE.fullmatch(tag)
    if not match:
        raise SystemExit(f"{tag}: expected a release tag of the form vMAJOR.MINOR.PATCH")
    return tuple(int(part) for part in match.groups())


def latest_tag():
    """Return the highest published, non-prerelease vMAJOR.MINOR.PATCH release."""
    tags = []
    for page in range(1, 11):
        releases = json.loads(fetch(f"{API}/releases?per_page=100&page={page}"))
        tags += [
            release["tag_name"]
            for release in releases
            if not release["draft"] and not release["prerelease"] and VERSION_RE.fullmatch(release["tag_name"])
        ]
        if len(releases) < 100:
            break
    if not tags:
        raise SystemExit(f"{REPOSITORY} has no published release")
    return max(tags, key=parse_version)


def tag_commit(tag):
    """Return the commit a tag points at, following an annotated tag to its commit."""
    output = subprocess.check_output(
        ["git", "ls-remote", "--tags", REPOSITORY, f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}"], text=True
    )
    refs = dict(reversed(line.split("\t")) for line in output.splitlines() if line)
    commit = refs.get(f"refs/tags/{tag}^{{}}") or refs.get(f"refs/tags/{tag}")
    if not commit or not COMMIT_RE.fullmatch(commit):
        raise SystemExit(f"{tag}: tag not found in {REPOSITORY}")
    return commit


def read_checksums(data):
    checksums = {}
    for line in data.decode().splitlines():
        if line.strip():
            digest, name = line.split(maxsplit=1)
            checksums[name.lstrip("*")] = digest
    return checksums


def extract_executable(archive, name):
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        members = [member for member in tar.getmembers() if member.name == EXECUTABLE]
        if len(members) != 1 or not members[0].isfile():
            raise SystemExit(f"{name}: expected exactly one regular file named {EXECUTABLE}")
        return tar.extractfile(members[0]).read()


def write_output(**values):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as output:
            for key, value in values.items():
                output.write(f"{key}={value}\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--tag", help="go-rc-profiler release tag, such as v0.10.0")
    which.add_argument("--latest", action="store_true", help="use the latest published release")
    parser.add_argument("--floor", help="version the open bump pull request already has; an older release is skipped")
    parser.add_argument("--decide-only", action="store_true", help="choose the release without changing the lock")
    parser.add_argument("--lock", default="distribution/components.lock.yaml", type=Path)
    args = parser.parse_args()

    lock_text = args.lock.read_text()
    lock = yaml.safe_load(lock_text)
    profiler = lock["goProfiler"]
    previous = profiler["version"]
    tag = latest_tag() if args.latest else args.tag
    if parse_version(tag) <= parse_version(previous):
        print(f"The lock already has {previous}; {tag} is not newer, so nothing changes.")
        write_output(changed="false", previous=previous, version=previous, commit=profiler["commit"])
        return
    if args.floor and parse_version(tag) < parse_version(args.floor):
        print(f"The open bump pull request already has {args.floor}; {tag} is older, so nothing changes.")
        write_output(changed="false", previous=previous, version=previous, commit=profiler["commit"])
        return

    commit = tag_commit(tag)
    if args.decide_only:
        print(f"go-rc-profiler {tag} ({commit}) is newer than {previous}.")
        write_output(changed="true", previous=previous, version=tag, commit=commit)
        return
    build_script = fetch(f"{RAW}/{commit}/scripts/build-with-core-schema.sh").decode()
    schema = SCHEMA_SHA_RE.search(build_script)
    if not schema:
        raise SystemExit(f"{tag}: cannot find the core profile schema checksum in scripts/build-with-core-schema.sh")
    if schema.group(1) != profiler["coreSchema"]["sha256"]:
        raise SystemExit(
            f"{tag} is built against another core profile schema (SHA-256 {schema.group(1)}) than this rc "
            f"(core schema {profiler['coreSchema']['version']}, SHA-256 {profiler['coreSchema']['sha256']}). "
            "Bump it by hand: rc's core schema version and the lock's coreSchema entry change with it."
        )

    base = f"{REPOSITORY}/releases/download/{tag}"
    checksums = read_checksums(fetch(f"{base}/checksums.txt"))
    platforms = {}
    for target in profiler["platforms"]:
        goos, goarch = target.split("/")
        name = f"go-rc-profiler_{tag}_{goos}_{goarch}.tar.gz"
        if name not in checksums:
            raise SystemExit(f"{tag}: checksums.txt does not list {name}")
        archive = fetch(f"{base}/{name}")
        if sha256(archive) != checksums[name]:
            raise SystemExit(f"{name}: SHA-256 differs from checksums.txt")
        executable = extract_executable(archive, name)
        platforms[target] = {"url": f"{base}/{name}", "archiveSHA256": checksums[name], "executableSHA256": sha256(executable)}
        print(f"Checked {name}.")

    profiler.update(version=tag, commit=commit, platforms=platforms)
    args.lock.write_text(yaml.safe_dump(lock, sort_keys=False, width=float("inf")))
    print(f"Updated {args.lock}: go-rc-profiler {previous} -> {tag} ({commit}).")
    write_output(changed="true", previous=previous, version=tag, commit=commit)


if __name__ == "__main__":
    main()
