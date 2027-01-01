// Was alle offenen Fenster zugleich erfahren, soll nur eines tun (ADR 0046).

/** So viele Millisekunden später erfahren alle offenen Fenster sicher dasselbe. */
const TOGETHER = 1500;

/**
 * @param {string} name worum es geht
 * @param {() => void} act
 * @param {LockManager} [locks]
 */
export function inOneWindow(name, act, locks = navigator.locks) {
  return locks.request(name, { ifAvailable: true }, async (mine) => {
    if (!mine) return;
    act();
    await new Promise((resolve) => setTimeout(resolve, TOGETHER));
  });
}
