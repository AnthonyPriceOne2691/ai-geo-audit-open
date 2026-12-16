// Вид «кто я» — свой модуль: его берут экран входа, провайдер, форма пароля и контекст сеанса,
// а «кто я» на странице заглушки тянет форму и контекст. Вид в экране входа замкнул бы круг
// «вход → страница → кто я → вход» (правило `no-circular` считает и импорт типа).

/** «Кто я» договора Ч1.9: учётка, почта, роль, права и признак «сменить пароль». */
export interface Me {
  id: number;
  email: string;
  role: string;
  rights: readonly string[];
  must_change_password: boolean;
}

/** Вид «кто я» — каждое поле своей проверкой: сверка одного поля не проходит за все (L252). */
export const isMe = (body: unknown): body is Me =>
  typeof body === 'object' &&
  body !== null &&
  typeof (body as Me).id === 'number' &&
  typeof (body as Me).email === 'string' &&
  typeof (body as Me).role === 'string' &&
  Array.isArray((body as Me).rights) &&
  typeof (body as Me).must_change_password === 'boolean'; // pragma: allowlist secret
