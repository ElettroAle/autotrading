// ADR-importi-ai-centesimi-nella-dashboard (Bug 919): the numbers of the dashboard are written by the shared functions of
// src/utils/format-amount.ts only, so an amount of money reads the same on every page. No other module of production
// builds a format of numbers of its own, or writes a number with toFixed or toLocaleString beside its currency.
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const SOURCES = fileURLToPath(new URL('../src', import.meta.url));
const SHARED = 'utils/format-amount.ts';

type SourceFile = { readonly path: string; readonly source: string };

const OWN_FORMAT = /Intl\.NumberFormat|\.toLocaleString\(/;
// A value of the API written as it is before its currency, as `${flow.allocated_capital} USDC`.
const RAW_AMOUNT = /\$\{[\w.?]+\} (?:USDC|USDT|USD)\b/;

const problemsOf = ({ path, source }: SourceFile): string[] => [
  ...(OWN_FORMAT.test(source) ? [`${path}: formato dei numeri proprio`] : []),
  ...(RAW_AMOUNT.test(source) ? [`${path}: importo scritto com'è`] : []),
];

const outsideTheSharedFunction = (files: readonly SourceFile[]): string[] =>
  files.filter((file) => file.path !== SHARED).flatMap(problemsOf);

const productionSources = (): SourceFile[] =>
  readdirSync(SOURCES, { recursive: true, encoding: 'utf8' })
    .filter((path) => /\.tsx?$/.test(path) && !/\.test\.|\.d\.ts$|^testing\//.test(path))
    .map((path) => ({ path, source: readFileSync(join(SOURCES, path), 'utf8') }));

const inAPage = (source: string): SourceFile[] => [{ path: 'features/page.tsx', source }];

describe('ADR-importi-ai-centesimi-nella-dashboard: one function writes the amounts', () => {
  it.each([
    "const format = new Intl.NumberFormat('it-IT');",
    "const text = (value: number) => value.toLocaleString('it-IT');",
  ])('is red when a module has a format of its own: %s', (source) => {
    expect(outsideTheSharedFunction(inAPage(source))).toEqual([
      'features/page.tsx: formato dei numeri proprio',
    ]);
  });

  it('is red when a value of the API stands as it is beside its currency', () => {
    const source = 'const text = `${flow.allocated_capital} USDC`;';

    expect(outsideTheSharedFunction(inAPage(source))).toEqual([
      "features/page.tsx: importo scritto com'è",
    ]);
  });

  it('is silent on the shared function, and on a page that calls it', () => {
    const shared = { path: SHARED, source: "new Intl.NumberFormat('it-IT');" };
    const page = inAPage('const text = `${formatMoney(flow.allocated_capital)} USDC`;');

    expect(outsideTheSharedFunction([shared, ...page])).toEqual([]);
  });

  it('finds every module of the dashboard writing its numbers with the shared functions', () => {
    expect(outsideTheSharedFunction(productionSources())).toEqual([]);
  });
});
