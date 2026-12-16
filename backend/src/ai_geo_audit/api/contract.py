"""Договор отказов API: один вид — одна форма `{"detail", "kind", "retry"}`, текст — для
человека, признак доступа — в заголовке `X-Access-Refusal`. Образцы — `contracts/api-refusals.json`.

Голый `HTTPException` библиотеки становится видом договора: 401 — `signed-out` (на 401 браузер
стирает пароль сайта, поэтому 401 сервис не отвечает), 404 — `not-found`, 405 —
`method-not-allowed` с `Allow`, прочий 4xx — `invalid` со своим кодом и пустым `errors`, 5xx —
`internal`; текста исключения в ответе нет. В 422 наружу — только `loc` и `type` каждой ошибки.
Отказы пределов входа — `too-large` (413) и `busy` (503, `Retry-After`): числа в их текстах
держат константы `api.limits` (A58). Отказы прав — `permission` со своим текстом: его называет
право маршрута; `change-password` — у учётки с временным паролем вне маршрутов входа. Отказы
входа (Ч1.9б) — `bad-credentials` (400, одни слова на любую причину) и `too-many-attempts` (429,
`Retry-After` — пауза ядра в целых секундах, его ставит маршрут); 429 различимы по `kind`.
Правки справочника и наборов (Ч2.3): `conflict` — правка по устаревшему знаку, `rejected` — отказ
правил данных со списком `reasons` (`[{"field", "text"}]` по порядку), `too-many-changes` — предел
правок, `Retry-After` — свой у каждого ответа: его ставит маршрут. Форма создания (Ч3.11):
`too-many-sets` — действующих наборов больше, чем форма показывает; число в тексте — `FORM_SETS`
модуля `audits.form`, равенство держит тест (A1401). Создание (Ч3.9в1): `audit-refused` — причины
полей списком `reasons`, они же строкой в `detail`; `same-audit` — `detail` с номером, статусом и
доменом того, что идёт, и поле `audit` (`{"id", "status", "domain"}`). Действия (Ч3.5б):
`pause-off` — пауза Юзерам выключена; `in-progress` — запрос с этим ключом ещё идёт, срок
`Retry-After` ставит маршрут.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from ai_geo_audit.api import limits

REFUSAL_HEADER = "X-Access-Refusal"


@dataclass(frozen=True, slots=True)
class Kind:
    status: int
    retry: bool
    detail: str
    #: Отказ доступа: вид уходит и в заголовке — экран читает признак, а не текст.
    access: bool = False
    #: `Retry-After` — пауза `busy` из `api.limits`; у `unavailable` его нет: экран различает их.
    retry_after: bool = False


KINDS: dict[str, Kind] = {
    "signed-out": Kind(403, False, "Нужен вход — войдите заново", access=True),
    "not-found": Kind(404, False, "Такого адреса нет"),
    "method-not-allowed": Kind(405, False, "Это действие здесь не поддерживается"),
    "invalid": Kind(422, False, "Запрос заполнен неверно — проверьте данные"),
    "internal": Kind(500, False, "Сбой на нашей стороне. Номер запроса: {request_id}"),
    "unavailable": Kind(503, True, "Сервис временно недоступен — повторите позже"),
    "too-large": Kind(413, False, "Запрос слишком большой — можно не больше 1 МБ"),
    "busy": Kind(503, True, "Сервис занят — повторите через минуту", retry_after=True),
    #: Текст вида — запасной, маршрутами не шлётся: зависимость права отвечает фразой Ч1.7в с
    #: названием права (`detail`).
    "permission": Kind(
        403, False, "Действие не выдано этой учётке — права выдаёт Админ", access=True
    ),
    "change-password": Kind(403, False, "Сначала смените временный пароль", access=True),
    "bad-credentials": Kind(400, False, "Неверная почта или пароль"),
    "too-many-attempts": Kind(429, True, "Слишком много попыток — подождите и повторите"),
    "conflict": Kind(409, False, "Это уже изменено — обновите страницу"),
    "rejected": Kind(400, False, "Изменение не принято — причины в списке"),
    "too-many-changes": Kind(429, True, "Слишком много правок — попробуйте позже"),
    "too-many-sets": Kind(
        409,
        False,
        "Действующих наборов больше 200 — форма их не покажет: лишние отправляет в архив"
        " Руководитель или Админ в разделе наборов",
    ),
    #: Тексты двух видов — запасные: маршрут создания даёт свои (`detail`).
    "audit-refused": Kind(400, False, "Аудит не создан — причины в списке"),
    "same-audit": Kind(409, False, "Такой же аудит уже идёт — дождитесь его конца"),
    "pause-off": Kind(409, False, "Пауза для Юзеров выключена — обратитесь к Руководителю"),
    "in-progress": Kind(
        409, True, "Этот запрос ещё выполняется — повторите через несколько секунд"
    ),
}


class RequestModel(BaseModel):
    """База схем запросов: неизвестное поле — отказ, а не молчаливый пропуск."""

    model_config = ConfigDict(extra="forbid")


class Refusal(HTTPException):
    """Отказ договора: вид из таблицы; код — из вида. `detail` — свой текст вместо текста вида:
    его дают зависимость права (фраза называет право) и создание аудита; `reasons` — причины
    `rejected` и `audit-refused`, `audit` — аудит отказа `same-audit`."""

    def __init__(
        self,
        kind: str,
        *,
        headers: dict[str, str] | None = None,
        detail: str | None = None,
        reasons: list[dict[str, object]] | None = None,
        audit: dict[str, object] | None = None,
    ) -> None:
        self.kind = kind
        self.own_detail = detail
        self.reasons = reasons
        self.audit = audit
        super().__init__(KINDS[kind].status, headers=headers)


def refusal_response(
    kind: str,
    *,
    request_id: str = "",
    status: int | None = None,
    headers: Mapping[str, str] | None = None,
    errors: list[dict[str, object]] | None = None,
    detail: str | None = None,
    reasons: list[dict[str, object]] | None = None,
    audit: dict[str, object] | None = None,
) -> JSONResponse:
    """Ответ отказа по виду; у `invalid` — ещё `errors`, у `rejected` и `audit-refused` —
    `reasons` в порядке вызывающего, у `same-audit` — `audit`; `detail` — свой текст вместо текста
    вида."""
    spec = KINDS[kind]
    body: dict[str, object] = {
        "detail": spec.detail.format(request_id=request_id) if detail is None else detail,
        "kind": kind,
        "retry": spec.retry,
    }
    if errors is not None:
        body["errors"] = errors
    if reasons is not None:
        body["reasons"] = reasons
    if audit is not None:
        body["audit"] = audit
    head = dict(headers or {})
    if spec.access:
        head[REFUSAL_HEADER] = kind
    if spec.retry_after:
        head["Retry-After"] = str(limits.BUSY_RETRY_AFTER_SECONDS)
    return JSONResponse(body, status_code=status or spec.status, headers=head)


def request_id_of(request: Request) -> str:
    """Номер запроса, который слой входа положил в область запроса."""
    return str(request.scope.get("state", {}).get("request_id", ""))


async def on_http_exception(request: Request, exc: Exception) -> JSONResponse:
    """`HTTPException` — в вид договора; текст исключения наружу не идёт."""
    assert isinstance(exc, HTTPException)
    if isinstance(exc, Refusal):
        return refusal_response(
            exc.kind,
            request_id=request_id_of(request),
            headers=exc.headers,
            detail=exc.own_detail,
            reasons=exc.reasons,
            audit=exc.audit,
        )
    if exc.status_code == 401:
        return refusal_response("signed-out")
    if exc.status_code == 404:
        return refusal_response("not-found")
    if exc.status_code == 405:
        return refusal_response("method-not-allowed", headers=exc.headers)
    if exc.status_code >= 500:
        return refusal_response("internal", request_id=request_id_of(request))
    return refusal_response("invalid", status=exc.status_code, errors=[])


async def on_validation_error(request: Request, exc: Exception) -> JSONResponse:
    """422 `invalid`: у каждой ошибки — только `loc` и `type`, без текста и введённого."""
    assert isinstance(exc, RequestValidationError)
    errors = [{"loc": list(error["loc"]), "type": error["type"]} for error in exc.errors()]
    return refusal_response("invalid", errors=errors)
