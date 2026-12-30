/** The points the line of an equity curve goes through: it moves to the first and draws to each of the others. The line
 * has no role to look it up by.
 */
export const stopsOfTheLine = (chart: Element): number =>
  chart.querySelector('.recharts-area-curve')?.getAttribute('d')?.match(/[ML]/g)?.length ?? 0;
