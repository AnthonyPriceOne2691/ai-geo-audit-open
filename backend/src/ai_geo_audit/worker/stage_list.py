"""Боевой список этапов аудита (Ч4.5, Р17): что и в каком порядке исполняет воркер. Задача аудита
берёт его отсюда и отдаёт исполнителю.

Своим модулем: он берёт и этапы, и исполнителя, а `worker/stages.py` этапов не берёт — этап сам
берёт у него договор, и список там замкнул бы круг импортов.

Пока пуст: «обход» (`worker.crawl.STAGE`) готов, но без «проверок» после него аудит стал бы «готов»
без единого итога. «Обход», «проверки» и «файл» входят сюда одной отдельной правкой, названия для
показа (`audits/stage_names.py`) — ею же; порядок держит страж в тестах (`test_stage_list.py`).
"""

from __future__ import annotations

from typing import Final

from ai_geo_audit.reports.stage import run_file
from ai_geo_audit.reports.state import FILE_STAGE
from ai_geo_audit.worker import stop
from ai_geo_audit.worker.attempt import Ended, Stage, Work


async def _file(work: Work) -> Ended:
    """Этап «файл» Ч5.6в под исполнителем: исход — его, флаг остановки — этого процесса."""
    ended = await run_file(work, stopping=stop.stop_requested)
    return Ended(ended.value)


#: Готовый этап «файл»: в боевом списке он стоит только после проверок сайта.
FILE: Final = Stage(FILE_STAGE, "Файл отчёта", _file)
#: Этапы по порядку исполнения; имя первого пишет в строку аудита захват.
STAGES: tuple[Stage, ...] = ()
