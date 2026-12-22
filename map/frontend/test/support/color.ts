/** Compare hex colors with the inline colors that jsdom reports. */

/** Return the CSS rgb() text that jsdom gives a six-digit hex color. */
export function cssRgb(hex: string): string {
  const [r, g, b] = [1, 3, 5].map((index) => parseInt(hex.slice(index, index + 2), 16));
  return `rgb(${r}, ${g}, ${b})`;
}
