import { readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';

import { describe, expect, it } from 'vitest';

// ADR-pallino-solo-sui-cicli-nell-equity-curve-del-flusso: the chart of a flow reads the detailed curve and draws a dot
// only on the points of a cycle; the comparison of the flows stays on the cycles.
const SRC = path.resolve(import.meta.dirname, '../src');

const read = (file: string): string => readFileSync(path.join(SRC, file), 'utf8');

const asksTheDetail = (source: string): boolean => /detail[=:]\s*true/.test(source);

const productionFiles = (folder: string): string[] =>
  readdirSync(path.join(SRC, folder), { recursive: true, encoding: 'utf8' })
    .filter((file) => /\.tsx?$/.test(file) && !file.includes('.test.'))
    .map((file) => `${folder}/${file.replaceAll(path.sep, '/')}`);

describe('ADR-pallino-solo-sui-cicli-nell-equity-curve-del-flusso', () => {
  it('asks for the detailed curve only where the curve of one flow is read', () => {
    const asking = productionFiles('features').filter((file) => asksTheDetail(read(file)));

    expect(asking).toEqual(['features/flows/api/get-flow-equity.ts']);
  });

  it('draws the dot of the curve of a flow only on a cycle', () => {
    expect(read('components/charts/equity-chart.tsx')).toMatch(/if \(!point\.cycle && !lone\)/);
  });

  it('tells a request of the detail from one without it', () => {
    expect(asksTheDetail('querySerializer: () => `${search}&detail=true`')).toBe(true);
    expect(asksTheDetail('querySerializer: () => search')).toBe(false);
  });
});
