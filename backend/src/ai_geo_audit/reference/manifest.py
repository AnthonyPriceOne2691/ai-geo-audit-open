"""Манифест настоящего файла справочника (A303, A308): формат и sha256 байтов. Тексты справочника
в публичный репозиторий не идут — идёт манифест: ревью сверяет хеш, по нему видно, какой файл в
бою; новый файл — новый манифест одним коммитом. До файла ведущей хеш пустой — `check` отказывает
«манифест не заполнен»; у фикстуры тестов манифест свой — `--manifest`, только не в бою."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from ai_geo_audit.reference.file import FORMAT, FileRefusedError, ReferenceFile


class Manifest(BaseModel):
    """Манифест: формат и sha256 — 64 знака `0-9a-f`; до файла ведущей хеш пустой."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    format: int
    sha256: str = Field(pattern=r"^([0-9a-f]{64})?$")


#: Манифест файла ведущей. Хеш данных — не секрет: пометка для сканера — строкой над ним.
MANIFEST: Final = Manifest(
    format=FORMAT,
    # pragma: allowlist nextline secret
    sha256="d9d1c937b9becc3441cdb893b988cc49795f7736141ea7b17a3ec55909339703",
)


def load(path: Path) -> Manifest:
    """Манифест из JSON того же вида — для `--manifest` в dev и test."""
    try:
        return Manifest.model_validate(json.loads(path.read_bytes()))
    except (OSError, ValueError):  # ValidationError и ошибка разбора JSON — тоже ValueError
        raise FileRefusedError(["манифест не читается или не того вида: format, sha256"]) from None


def mismatches(found: ReferenceFile, manifest: Manifest) -> list[str]:
    """Расхождения файла с манифестом — формат и хеш; пустой хеш — манифест не заполнен."""
    if not manifest.sha256:
        return ["манифест не заполнен — файла ведущей в нём ещё нет"]
    why = []
    if manifest.format != FORMAT:
        formats = f"формат {FORMAT}, в манифесте {manifest.format}"
        why.append(f"файл не совпадает с манифестом: {formats}")
    if found.sha256 != manifest.sha256:
        why.append("файл не совпадает с манифестом: sha256 другой — манифест описывает другой файл")
    return why
