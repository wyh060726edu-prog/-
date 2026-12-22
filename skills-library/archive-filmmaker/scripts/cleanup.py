"""Inspect this project's rebuildable shot cache. Use --apply to remove verified shots."""
import argparse
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import stat
import sys


def digest(path):
    total = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            total.update(block)
    return total.hexdigest()


def local(path):
    # Reject redirected cache directories, Windows junctions and broken symlinks.
    if path.is_symlink() or path.resolve() != path:
        raise ValueError(f"Use a local, unlinked cache path: {path}")
    return path


def cache_dir(project):
    return local(local(project.resolve() / ".afm") / "shots")


@contextmanager
def locked(cache):
    """A process exit releases the lock, even if a render was interrupted."""
    path = local(cache.parent / "render.lock")
    with path.open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise OSError("Cannot lock the shot cache. Wait for any active build to finish.") from exc
        yield


def plain(path):
    info = path.lstat()
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1


def record(shot):
    # A receipt contains only a digest. Never interpret file paths from a project.
    with shot.with_suffix(".sha256").open("x", encoding="ascii") as receipt:
        receipt.write(digest(shot))


def verified(shot):
    receipt = shot.with_suffix(".sha256")
    if not plain(shot) or not os.path.lexists(receipt) or not plain(receipt):
        return False
    if receipt.stat().st_size != 64:
        return False
    before = shot.lstat()
    matches = receipt.read_bytes() == digest(shot).encode("ascii")
    after = shot.lstat()
    # Reading may change access time, even when the file is untouched.
    return (matches and os.path.samestat(before, after) and after.st_nlink == 1
            and before.st_size == after.st_size and before.st_mtime_ns == after.st_mtime_ns)


def clean(cache, apply=False):
    """Call under the render lock for writes. Never recurse or remove directories."""
    count = size = skipped = unknown = unknown_size = 0
    if cache.exists():
        for shot in cache.iterdir():
            if not re.fullmatch(r"[0-9a-f]{64}\.mp4", shot.name):
                continue
            receipt = shot.with_suffix(".sha256")
            try:
                if not plain(shot):
                    skipped += 1
                    continue
                before = shot.stat()
                if not os.path.lexists(receipt):
                    unknown += 1
                    unknown_size += before.st_size
                    continue
                if not verified(shot):
                    skipped += 1
                    continue
                if apply:
                    receipt.unlink()
                    shot.unlink()
                count += 1
                size += before.st_size
            except OSError as exc:
                skipped += 1
                print(f"Cache entry skipped: {exc}", file=sys.stderr)
    print(f"{'Removed' if apply else 'Would remove'} {count} cached shots ({size/1e6:.2f} MB).")
    if unknown:
        print(f"Kept {unknown} untracked shots ({unknown_size/1e6:.2f} MB) without receipts.")
    if skipped:
        print(f"Kept or skipped {skipped} linked, changed or inaccessible entries.")
    return count, size


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="delete only verified cached shots")
    args = parser.parse_args()
    cache = cache_dir(Path.cwd())
    if args.apply and cache.is_dir():
        with locked(cache):
            clean(cache, apply=True)
    else:
        clean(cache)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(f"Cache cleanup stopped: {exc}")
