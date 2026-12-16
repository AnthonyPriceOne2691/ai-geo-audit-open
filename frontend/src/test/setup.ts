// Обвязка тестов: матчеры DOM, ожидание экрана, заглушки matchMedia, ResizeObserver и
// scrollIntoView, страж утечки пропуска и паролей, уборка после теста.
import '@testing-library/jest-dom/vitest';
import {
  defaultScheduler,
  focusManager,
  notifyManager,
  onlineManager,
} from '@tanstack/react-query';
import { cleanup, configure } from '@testing-library/react';
import { afterEach, beforeEach } from 'vitest';

import { PASS_KEY } from '../api/pass';
import { SCHEME_KEY } from '../theme/scheme';

import { type Guard, LEAK_SECRETS, watchLeaks } from './leaks';
import { checkMisses, installServer } from './server';

// Ожидание экрана — 3 с: раннер CI в несколько раз медленнее машины.
configure({ asyncUtilTimeout: 3000 });

// jsdom не знает matchMedia, а Mantine спрашивает его при монтировании. Заглушка отвечает
// «не совпало»: светлая схема и полное движение, пока тест не задаст своё.
if (typeof window !== 'undefined' && typeof window.matchMedia !== 'function') {
  window.matchMedia = (query: string): MediaQueryList => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
    addListener: () => undefined,
    removeListener: () => undefined,
    dispatchEvent: () => false,
  });
}

// jsdom не знает и ResizeObserver, а бегунок переключателя сегментами следит им за размером
// подписей. Заглушка не сообщает ничего: в jsdom у элементов нет размеров.
if (typeof window !== 'undefined' && typeof window.ResizeObserver !== 'function') {
  window.ResizeObserver = class {
    observe() {
      return undefined;
    }
    unobserve() {
      return undefined;
    }
    disconnect() {
      return undefined;
    }
  };
}

// jsdom не знает scrollIntoView, а список выбора Mantine при открытии прокручивает к выбранному
// варианту (форма создания аудита, Ч3.11б). Заглушка не делает ничего: прокрутки в jsdom нет.
if (typeof window !== 'undefined' && typeof Element.prototype.scrollIntoView !== 'function') {
  Element.prototype.scrollIntoView = () => undefined;
}

// Страж утечки над каждым тестом в окне (A716): пропуск и пароли образца не попадают ни в текст
// экрана, ни в адрес, ни в `console`.
let guard: Guard | null = null;

// Тестовый сервер на каждый тест: запрос мимо записанных ответов — промах, а не сеть (F30).
beforeEach(() => {
  installServer();
  if (typeof window !== 'undefined') guard = watchLeaks(LEAK_SECRETS);
});

afterEach(() => {
  // Страж — до уборки: последняя сверка видит экран, каким его оставил тест.
  const leaks = guard?.stop() ?? [];
  guard = null;
  cleanup();
  // Менеджер схемы стоит в общих провайдерах: выбор одного теста иначе достался бы следующему;
  // пропуск — так же: ворота сеанса читают его при запуске (Ч1.10а). Уборка ключа пропуска — только
  // здесь (L167). Тесты в среде node окна не имеют.
  if (typeof window !== 'undefined') {
    window.localStorage.removeItem(SCHEME_KEY);
    window.localStorage.removeItem(PASS_KEY);
  }
  // Сеть, фокус и планировщик оповещений у библиотеки кэша — одни на модуль: `offline` одного
  // теста иначе достался бы следующему (F35), а оповещения микрозадачей — тестам на настоящих
  // часах (`test/clock.ts`).
  onlineManager.setOnline(true);
  focusManager.setFocused(undefined);
  notifyManager.setScheduler(defaultScheduler);
  // Промахи и утечки — последними: их красное не срывает уборку выше (F30).
  checkMisses();
  if (leaks.length > 0) throw new Error(`утечка: ${leaks.join('; ')}`);
});
