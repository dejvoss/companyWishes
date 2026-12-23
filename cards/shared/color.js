/** WCAG 2.x contrast helpers — used to keep brand colours readable on any template. */

const HEX = /^#[0-9a-f]{6}$/i;

export const isHex = (value) => typeof value === "string" && HEX.test(value);

function toRgb(hex) {
  return [1, 3, 5].map((i) => Number.parseInt(hex.slice(i, i + 2), 16));
}

function toHex(rgb) {
  return `#${rgb
    .map((c) =>
      Math.round(Math.min(255, Math.max(0, c)))
        .toString(16)
        .padStart(2, "0"),
    )
    .join("")}`;
}

function channel(value) {
  const c = value / 255;
  return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
}

export function luminance(hex) {
  const [r, g, b] = toRgb(hex);
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

export function contrastRatio(a, b) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

function mix(hex, target, amount) {
  const from = toRgb(hex);
  const to = toRgb(target);
  return toHex(from.map((c, i) => c + (to[i] - c) * amount));
}

/**
 * Return `color` unchanged if it reaches `minRatio` against `background`,
 * otherwise the closest darker (on light backgrounds) or lighter variant that does.
 */
export function ensureContrast(color, background, minRatio = 4.5) {
  if (!isHex(color) || !isHex(background)) return color;
  if (contrastRatio(color, background) >= minRatio) return color;
  const target = luminance(background) > 0.4 ? "#000000" : "#ffffff";
  for (let step = 1; step <= 20; step += 1) {
    const candidate = mix(color, target, step / 20);
    if (contrastRatio(candidate, background) >= minRatio) return candidate;
  }
  return target;
}
