// Серверы на петле для тестов в среде Node: порт — свободный от системы, после теста — закрыты.
import { createServer, type RequestListener, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';

const open: Server[] = [];

/** Сервер на петле, порт — свободный от системы; закрывает его `closeServers()` после теста. */
export function listen(handler: RequestListener): Promise<{ port: number; url: string }> {
  const server = createServer(handler);
  open.push(server);
  return new Promise((resolve) => {
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address() as AddressInfo;
      resolve({ port, url: `http://127.0.0.1:${port}` });
    });
  });
}

/** Сервер без обработчика держит свободный от системы порт, пока его не отпустят. */
async function hold(): Promise<{ server: Server; port: number }> {
  const server = createServer();
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
  return { server, port: (server.address() as AddressInfo).port };
}

const release = ({ server }: { server: Server }): Promise<void> =>
  new Promise((resolve) => server.close(() => resolve()));

/** Свободный от системы порт, где никто не слушает: сервер взял его и сразу отпустил. */
export async function freePort(): Promise<number> {
  const held = await hold();
  await release(held);
  return held.port;
}

/**
 * Два свободных порта, где никто не слушает, и всегда разные: оба держатся, пока не взят второй.
 * Два `freePort()` подряд на Linux дают тот же номер — 30 пар из 200 000 (проба 2026-12-09), и
 * тогда прокси фронта на «порт API» шёл бы сам на себя до конца временных портов — 5,3–5,8 с.
 */
export async function freePortPair(): Promise<[number, number]> {
  const first = await hold();
  const second = await hold();
  await Promise.all([release(first), release(second)]);
  return [first.port, second.port];
}

/** После теста: все серверы `listen()` закрыты. */
export async function closeServers(): Promise<void> {
  await Promise.all(
    open.splice(0).map((s) => new Promise<void>((resolve) => s.close(() => resolve()))),
  );
}
