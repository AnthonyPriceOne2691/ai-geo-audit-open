import {
  ActionIcon,
  Button,
  Card,
  Checkbox,
  Container,
  Paper,
  PasswordInput,
  Radio,
  SegmentedControl,
  NativeSelect,
  Table,
  Text,
  Textarea,
  TextInput,
  createTheme,
  defaultVariantColorsResolver,
  type CSSVariablesResolver,
  type VariantColorsResolver,
} from '@mantine/core';

import buttonStyles from './button.module.css';
import surfaceStyles from './surface.module.css';
import tableStyles from './table.module.css';
import { cssVar } from './tokens';

// Имена классов есть в файлах стилей, а тип модуля стилей у Vite — словарь строк: без приведения
// каждое имя было бы `string | undefined`.
const buttonClasses = buttonStyles as Readonly<Record<'root' | 'inner', string>>;
const surfaceClasses = surfaceStyles as Readonly<Record<'card' | 'indicator' | 'label', string>>;
const tableClasses = tableStyles as Readonly<Record<'cell', string>>;

// Переменные схемы Mantine → роль токена. Значения — ссылками на tokens.css: цвет схемы
// подставляет браузер, а в расчёты цвета Mantine OKLCH не попадает — его darken и lighten читают
// OKLCH как чёрный. Поэтому theme.colors, white и black остаются библиотечными.
const SCHEME_ROLES = {
  '--mantine-color-body': 'surface',
  '--mantine-color-text': 'ink',
  '--mantine-color-bright': 'ink',
  '--mantine-color-dimmed': 'faint',
  '--mantine-color-placeholder': 'faint',
  '--mantine-color-anchor': 'accent',
  '--mantine-color-error': 'crit',
  '--mantine-color-default': 'surface',
  '--mantine-color-default-hover': 'tint',
  '--mantine-color-default-color': 'ink',
  '--mantine-color-default-border': 'edge',
  '--mantine-primary-color-filled': 'primary',
  // Под курсором заливка та же, как в образце владельца: отклик — светом, а не цветом библиотеки.
  '--mantine-primary-color-filled-hover': 'primary',
  '--mantine-primary-color-contrast': 'onPrimary',
  '--mantine-primary-color-light': 'tint',
  '--mantine-primary-color-light-hover': 'tint',
  '--mantine-primary-color-light-color': 'accent',
} as const;

// Роли палитры основного цвета: ими Mantine красит флажок, вкладки и виды кнопок. Имена — от
// `theme.primaryColor`; синий библиотеки дал бы тексту на светлой поверхности 3,56 : 1.
const PALETTE_ROLES = {
  filled: 'primary',
  'filled-hover': 'primary',
  light: 'tint',
  'light-hover': 'tint',
  'light-color': 'accent',
  outline: 'accent',
  'outline-hover': 'tint',
  text: 'accent',
} as const;

/** Ссылки одни в обеих схемах, но ставятся в обе: умолчания Mantine стоят по схемам и иначе
 *  перебили бы общий блок. */
export const cssVariablesResolver: CSSVariablesResolver = (theme) => {
  const palette = Object.entries(PALETTE_ROLES).map(
    ([part, role]) => [`--mantine-color-${theme.primaryColor}-${part}`, role] as const,
  );
  const schemeVariables = Object.fromEntries(
    [...Object.entries(SCHEME_ROLES), ...palette].map(([name, role]) => [name, cssVar(role)]),
  );
  return {
    variables: {},
    light: schemeVariables,
    dark: schemeVariables,
  };
};

// Ступени нейтральных палитр Mantine → роль токена в той схеме, где библиотека их берёт (F11): ими
// она красит рамки, линии, подложки и подписи компонентов. Таблица — та же, что в спеке «Схемы»;
// `gray` — в светлой схеме, `dark` — в тёмной. Белый библиотеки по схемам не переставляется.
const NEUTRAL_STEPS = {
  light: {
    'gray-0': 'sunken',
    'gray-1': 'sunken',
    'gray-2': 'line',
    'gray-3': 'line',
    'gray-4': 'edge',
    'gray-5': 'faint',
    'gray-6': 'faint',
    'gray-7': 'soft',
    'gray-8': 'ink',
    'gray-9': 'ink',
  },
  dark: {
    'dark-0': 'ink',
    'dark-1': 'soft',
    'dark-2': 'faint',
    'dark-3': 'edge',
    'dark-4': 'line',
    'dark-5': 'tint',
    'dark-6': 'surface',
    'dark-7': 'bg',
    'dark-8': 'sunken',
    'dark-9': 'bg',
  },
} as const;

const steps = (table: Readonly<Record<string, string>>): Record<string, string> =>
  Object.fromEntries(
    Object.entries(table).map(([step, role]) => [`--mantine-color-${step}`, cssVar(role)]),
  );

/** Ступени нейтральных палитр на токенах — отдельной функцией рядом с `cssVariablesResolver`:
 *  таблица ролей Ч1.4б и её тест не меняются, провайдеры сливают обе (F11). */
export const neutralStepsResolver: CSSVariablesResolver = () => ({
  variables: {},
  light: steps(NEUTRAL_STEPS.light),
  dark: steps(NEUTRAL_STEPS.dark),
});

/** Роли и ступени вместе — так их ставят провайдеры приложения и тестов (F9, F11). */
export const appVariablesResolver: CSSVariablesResolver = (theme) => {
  const [roles, neutral] = [cssVariablesResolver(theme), neutralStepsResolver(theme)];
  return {
    variables: { ...roles.variables, ...neutral.variables },
    light: { ...roles.light, ...neutral.light },
    dark: { ...roles.dark, ...neutral.dark },
  };
};

/** Кнопка-ссылка (Ч1.4г, F40): без подложки и кромки, подпись цвета действия — и под курсором:
 *  свой свет под курсором Mantine берёт из `hover`. Подчёркивание рисуют стили кнопок. */
const LINK = {
  background: 'transparent',
  hover: 'transparent',
  color: cssVar('accent'),
  hoverColor: cssVar('accent'),
  border: 'transparent',
};

/** Подпись на заливке основного цвета — `onPrimary`: умолчание Mantine — белый библиотеки, а он в
 *  тёмной схеме на `primary` даёт 1,99 : 1. Свой вид — кнопка-ссылка. Вид `subtle` серого цвета —
 *  кнопка показа пароля: `PasswordInput` ставит его после пропсов, а серый библиотеки в тёмной
 *  схеме и под курсором — мимо токенов (A711): значок — `soft`, под курсором подложка — `tint`.
 *  Остальные виды и цвета — как у умолчания. */
export const variantColorResolver: VariantColorsResolver = (input) => {
  if (input.variant === 'link') return LINK;
  const colors = defaultVariantColorsResolver(input);
  if (input.variant === 'subtle' && input.color === 'gray') {
    return { ...colors, color: cssVar('soft'), hover: cssVar('tint'), hoverColor: cssVar('soft') };
  }
  const own = input.variant === 'filled' && input.color === input.theme.primaryColor;
  return own ? { ...colors, color: cssVar('onPrimary') } : colors;
};

// Размеры `compact-*` тема не даёт: у них полоса блика заходит на буквы на 0,9–1,3 px (F45).
// Высота, поля и кегль сводятся к обычному размеру той же буквы.
const COMPACT = /^compact-(xs|sm|md|lg|xl)$/;

/**
 * Поля ввода (A711): кромка, фон и кольцо фокуса — переменными на обёртке, где их держит сам
 * Mantine; правила фокуса и ошибки переписывают `--input-bd` на самом поле, и значение поля сильнее
 * унаследованного. Инлайн на поле перебил бы их, а jsdom этого не видит (проба T0 4). При ошибке
 * кромку тема не пишет — её даёт правило ошибки Mantine, `crit` через роль; условие — как у
 * `data-error`. Текст ошибки — `crit` на `critTint`, подпись — `ink`, подсказка — `soft`.
 */
const fieldStyles = (_theme: unknown, props: { error?: unknown; withErrorStyles?: boolean }) => ({
  wrapper: {
    ...(props.error && props.withErrorStyles !== false ? {} : { '--input-bd': cssVar('edge') }),
    '--input-bg': cssVar('surface'),
    '--input-bd-focus': cssVar('ring'),
  },
  label: { color: cssVar('ink') },
  description: { color: cssVar('soft') },
  error: { color: cssVar('crit'), backgroundColor: cssVar('critTint') },
});

/** Значок на заливке флажка и радио — та же подпись; у контурного вида и своего цвета значка —
 *  как у библиотеки. */
const iconOnFill =
  (name: string) => (_theme: unknown, props: { variant?: string; iconColor?: unknown }) => ({
    root: props.variant === 'outline' || props.iconColor ? {} : { [name]: cssVar('onPrimary') },
  });

export const theme = createTheme({
  // Без флага Mantine двигает свои появления и при «меньше движения» в системе (F14).
  respectReducedMotion: true,
  // Класс нажатия Mantine сдвигает кнопку на 1 px тем же свойством, что наше вдавливание (F40).
  // Это настройка всей темы: у CloseButton и кнопок Pagination нажатие — без движения до их
  // поставок; у ActionIcon — класс кнопок темы (Ч1.10б, A1620).
  activeClassName: '',
  variantColorResolver,
  fontFamily: cssVar('font'),
  headings: { fontFamily: cssVar('font') },
  // Скруглений два: карточка и мелкое — кнопка, поле, метка статуса. Все ступени Mantine
  // разложены по ним, чтобы умолчание библиотеки нигде не всплыло.
  radius: {
    xs: cssVar('radiusControl'),
    sm: cssVar('radiusControl'),
    md: cssVar('radiusControl'),
    lg: cssVar('radiusCard'),
    xl: cssVar('radiusCard'),
  },
  defaultRadius: 'md',
  components: {
    // Кнопки (Ч1.4г, F40): по умолчанию — обычная, главная — `variant="filled"` явно, кнопка-ссылка
    // — `variant="link"`. Отклик, нажатие и «меньше движения» — button.module.css; волну ставит
    // ripple.ts из провайдеров.
    // Кнопки-значки (Ч1.10б, A1620): нажатие, волна и «меньше движения» — те же, что у кнопок;
    // среди них кнопка показа пароля у `PasswordInput`.
    ActionIcon: ActionIcon.extend({ classNames: { root: buttonClasses.root } }),
    Button: Button.extend({
      defaultProps: { variant: 'default' },
      classNames: { root: buttonClasses.root, inner: buttonClasses.inner },
      vars: (_theme, props) => {
        const letter = COMPACT.exec(String(props.size ?? ''))?.[1];
        return {
          root: letter
            ? {
                '--button-height': `var(--button-height-${letter})`,
                '--button-padding-x': `var(--button-padding-x-${letter})`,
                '--button-fz': `var(--mantine-font-size-${letter})`,
              }
            : {},
        };
      },
    }),
    // Card рисуется через Paper: умолчание здесь даёт карточке её 16 px.
    Paper: Paper.extend({ defaultProps: { radius: 'lg' } }),
    // Фон карточки — `surface` (F11): у Mantine он прямо `white` и `dark-6`, мимо переменных. Тень —
    // токеном своей схемы правилом surface.module.css (A816).
    Card: Card.extend({
      classNames: { root: surfaceClasses.card },
      styles: { root: { backgroundColor: cssVar('surface') } },
    }),
    // Рабочая область одна на все экраны: не шире 1360 px вместе с полями по 28 px.
    Container: Container.extend({
      vars: () => ({ root: { '--container-size': cssVar('workspace') } }),
      styles: { root: { paddingInline: cssVar('gutter') } },
    }),
    // Щит цвета текста (F10). У Text цвет — `var(--text-color)` без запасного значения, а
    // переменную он ставит себе только при пропсе цвета. Переменная наследуется: расширение
    // браузера, задавшее её выше по дереву, перекрасило бы каждый Text без пропса.
    // `currentColor` возвращает задуманное «как у родителя». Переменная пропса ложится позже
    // стилей темы и перекрывает щит.
    Text: Text.extend({ styles: { root: { '--text-color': 'currentColor' } } }),
    Checkbox: Checkbox.extend({ vars: iconOnFill('--checkbox-icon-color') }),
    Radio: Radio.extend({ vars: iconOnFill('--radio-icon-color') }),
    // Переключатель сегментами. Бегунок и подписи — токеном 260 мс и общей кривой (F19): у Mantine
    // 200 мс, а кривая бегунка — прямо `ease`; при «меньше движения» токен — 0. Выбранное положение
    // — `surface`, выбранная подпись — `ink` (F11): у Mantine белый и `dark-5`, чёрный и белый.
    // Подложка, подписи и разделители — ступенями палитр. Подпись — переменной корня: её пишет
    // только пропс `color`, а его у переключателя нет. Тень бегунка и подпись под курсором —
    // правилами surface.module.css (A816).
    SegmentedControl: SegmentedControl.extend({
      classNames: { indicator: surfaceClasses.indicator, label: surfaceClasses.label },
      vars: () => ({
        root: {
          '--sc-color': cssVar('surface'),
          '--sc-transition-duration': cssVar('motionSlow'),
          '--sc-transition-timing-function': cssVar('motionEase'),
        },
      }),
      styles: {
        root: { '--sc-label-color': cssVar('ink') },
        indicator: { transitionTimingFunction: cssVar('motionEase') },
      },
    }),
    // Таблица по центру умолчанием темы (F18): заголовок и ячейки, первая колонка тоже. Стиль
    // ложится на сам элемент — в месте вызова выравнивание не задаётся.
    // Цвета таблицы (F11): шапка — `sunken`, подписи колонок — `faint`, полоса строки — `sunken`;
    // подсветка строки — `tint` умолчанием `--table-hover-color`: пропс подсветки пишет свою
    // переменную, и она сильнее умолчания. Линии строк — ступенями палитр.
    // Подписи колонок (A850) — 600 прописными, кегль и разрядка — токенами. Строка в ячейке не
    // переносится: ширина колонки — по самому длинному содержимому, «62 %» не рвётся у знака. У
    // ячейки тела — классом table.module.css: на телефоне таблица экрана его снимает.
    Table: Table.extend({
      classNames: { td: tableClasses.cell },
      vars: () => ({ table: { '--table-striped-color': cssVar('sunken') } }),
      styles: {
        table: { '--table-hover-color': cssVar('tint') },
        thead: { backgroundColor: cssVar('sunken') },
        th: {
          textAlign: 'center',
          whiteSpace: 'nowrap',
          color: cssVar('faint'),
          fontSize: cssVar('tableHeadSize'),
          fontWeight: 600,
          letterSpacing: cssVar('tableHeadTracking'),
          textTransform: 'uppercase',
        },
        td: { textAlign: 'center' },
      },
    }),
    // Поля ввода (A711) — одной функцией стилей у обоих: у пароля те же обёртка, подпись и ошибка.
    TextInput: TextInput.extend({ styles: fieldStyles }),
    PasswordInput: PasswordInput.extend({ styles: fieldStyles }),
    // Список выбора (Ч2.4, A1660) — те же обёртка, подпись и ошибка, что у полей ввода.
    NativeSelect: NativeSelect.extend({ styles: fieldStyles }),
    Textarea: Textarea.extend({ styles: fieldStyles }),
  },
});
