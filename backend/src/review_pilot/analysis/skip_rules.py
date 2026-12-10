from fnmatch import fnmatch
from pathlib import PurePosixPath

_NAME_PATTERNS = (
    "*.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "*.min.js",
    "*.min.css",
    "*.min.map",
    "*.generated.*",
    "*_pb2.py",
    "*_pb2_grpc.py",
)
_VENDORED_DIRS = {"vendor", "vendored", "node_modules", "third_party"}


def skip_reason(file_path: str, diff: str | None) -> str | None:
    """Why a file is not sent to the model, or None if it should be analysed."""
    path = PurePosixPath(file_path)
    if any(fnmatch(path.name.lower(), pattern) for pattern in _NAME_PATTERNS):
        return "Generated or lock file; not analysed."
    if _VENDORED_DIRS.intersection(part.lower() for part in path.parts[:-1]):
        return "Vendored file; not analysed."
    if not diff or not diff.strip():
        return "No textual diff (binary or empty); not analysed."
    return None
