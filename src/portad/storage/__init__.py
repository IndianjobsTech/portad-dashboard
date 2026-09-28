"""Package storage: JSON/JSONL packages, checksums (Spec §2, §12)."""

from .checksums import (
    DEFAULT_CHECKSUMS_FILE,
    IGNORE_FILE,
    ChecksumEntry,
    ChecksumsFile,
    build_checksums,
    sha256_file,
    verify_checksums,
)
from .loader import LoadedEntities, LoadProblem, load_entities
from .package import (
    MANIFEST_FILE,
    PACKAGE_SUFFIX,
    PackageError,
    PackageReader,
    PackageWriter,
    is_package_dir,
)

__all__ = [
    "DEFAULT_CHECKSUMS_FILE",
    "IGNORE_FILE",
    "MANIFEST_FILE",
    "PACKAGE_SUFFIX",
    "ChecksumEntry",
    "ChecksumsFile",
    "LoadedEntities",
    "LoadProblem",
    "PackageError",
    "PackageReader",
    "PackageWriter",
    "build_checksums",
    "is_package_dir",
    "load_entities",
    "sha256_file",
    "verify_checksums",
]
