import { startMotif } from "./index.js";

/** Motif colours default to the company's brand tokens. */
export function mountConfetti({ motif, colors, reducedMotion }) {
  const styles = getComputedStyle(document.documentElement);
  const brand = ["--brand-accent", "--brand-primary"]
    .map((name) => styles.getPropertyValue(name).trim())
    .filter(Boolean);
  return startMotif({ motif, reducedMotion, colors: colors ?? [...brand, "#ffd166", "#06d6a0"] });
}
