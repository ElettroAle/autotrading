// ADR-confronto-senza-limite-di-flussi (R2.4.4): nothing on the way from the ranking to the chart caps the compared
// flows: no maximum, no cut of the list and no box disabled. The equity is still read once per flow.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const COMPARISON_PATH = [
  'utils/compared-flows.ts',
  'features/ranking/hooks/use-compared-flows.ts',
  'features/ranking/components/flow-ranking.tsx',
  'features/equity-comparison/hooks/use-compared-flow-ids.ts',
  'features/equity-comparison/api/get-compared-equities.ts',
  'features/equity-comparison/components/equity-comparison.tsx',
  'components/charts/comparison-chart.tsx',
] as const;

const CAPS: ReadonlyArray<readonly [RegExp, string]> = [
  [/\bMAX_\w*(?:COMPARED|FLOW|CURVE|SERIES)/, 'massimo di flussi'],
  [/\.(?:slice|splice)\(/, 'taglio di un elenco'],
  [/\bdisabled\b/, 'scelta disattivata'],
];

const capsOf = (path: string, source: string): string[] =>
  CAPS.filter(([cap]) => cap.test(source)).map(([, reason]) => `${path}: ${reason}`);

describe('ADR-confronto-senza-limite-di-flussi: no maximum of compared flows', () => {
  it.each([
    ['export const MAX_COMPARED_FLOWS = 5;', 'massimo di flussi'],
    ['return [...new Set(ids)].slice(0, 5);', 'taglio di un elenco'],
    ['<input type="checkbox" disabled={chosen.length >= 5} />', 'scelta disattivata'],
  ])('is red on %s', (source, reason) => {
    expect(capsOf('x.ts', source)).toEqual([`x.ts: ${reason}`]);
  });

  it('is silent on a choice without a maximum', () => {
    expect(capsOf('x.ts', 'return [...new Set(ids)];')).toEqual([]);
  });

  it('finds no maximum from the ranking to the chart', () => {
    const found = COMPARISON_PATH.flatMap((path) =>
      capsOf(path, readFileSync(fileURLToPath(new URL(`../src/${path}`, import.meta.url)), 'utf8')),
    );

    expect(found).toEqual([]);
  });
});
