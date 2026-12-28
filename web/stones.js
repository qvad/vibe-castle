// Stones that fall from the roof of a mine when a command fails. They lie on the floor for as long as the screen is red.
const GRAVITY = 30, LIE = 3.5, FADE = 0.4;   // tiles per second squared, seconds, seconds

/** A few stones over something that is w tiles wide and h tiles high. */
export function rockfall({ x, y, w = 1, h = 1 }) {
  const wide = w + 0.8, count = 8;
  return Array.from({ length: count }, (_, n) => {
    const floor = y + h - 0.65 + Math.random() * 0.5;
    return { kind: (n * 3) % 4, x: x - 0.9 + wide * (n + Math.random()) / count, floor, high: floor - y + 0.9, age: -Math.random() * 0.5, left: LIE };
  });
}

/** The stones after so many more seconds, without those whose time is over. */
export function settle(stones, seconds) {
  for (const s of stones) { s.age += seconds; s.left -= seconds; }
  return stones.filter(s => s.left > 0);
}

/** So many tiles high is a stone above the floor. It bounces once. Before it breaks loose there is nothing to see. */
export function lift({ age, high }) {
  if (age < 0) return null;
  const drop = Math.sqrt(2 * high / GRAVITY), after = age - drop;
  if (after < 0) return high - GRAVITY * age * age / 2;
  return Math.max(0, GRAVITY * after * (drop / 4 - after / 2));
}

export const fade = s => Math.min(1, s.left / FADE);
