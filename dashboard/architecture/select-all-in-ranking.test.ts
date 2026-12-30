// ADR-seleziona-tutti-nella-classifica (R2.4.4): the ranking has the two commands, and the choice they make lives in
// the query string only (ADR 0136), with no state of its own and no call to the API.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const sourceOf = (path: string): string =>
  readFileSync(fileURLToPath(new URL(`../src/features/ranking/${path}`, import.meta.url)), 'utf8');

const OUTSIDE_THE_QUERY_STRING: ReadonlyArray<readonly [RegExp, string]> = [
  [/\buse(?:State|Reducer)\b/, 'stato proprio'],
  [/@\/lib\/api-client|useApiClient|useMutation|useQuery/, "chiamata all'API"],
];

const problemsOfTheChoice = (source: string): string[] => [
  ...OUTSIDE_THE_QUERY_STRING.filter(([part]) => part.test(source)).map(([, reason]) => reason),
  ...(/\bwithComparedFlows\(/.test(source) ? [] : ['scelta fuori dalla query string']),
];

const missingCommands = (source: string): string[] =>
  ['Seleziona tutti', 'Deseleziona tutti'].filter(
    (command) => !new RegExp(`>\\s*${command}\\s*<`).test(source),
  );

describe('ADR-seleziona-tutti-nella-classifica: two commands on the query string', () => {
  it('is red when the choice has a state of its own, or calls the API', () => {
    expect(problemsOfTheChoice('const [chosen] = useState([]); useApiClient();')).toEqual([
      'stato proprio',
      "chiamata all'API",
      'scelta fuori dalla query string',
    ]);
  });

  it('is red when a command is missing', () => {
    expect(missingCommands('<button>Seleziona tutti</button>')).toEqual(['Deseleziona tutti']);
  });

  it('keeps the choice of the ranking in the query string', () => {
    expect(problemsOfTheChoice(sourceOf('hooks/use-compared-flows.ts'))).toEqual([]);
  });

  it('offers both commands in the ranking', () => {
    expect(missingCommands(sourceOf('components/flow-ranking.tsx'))).toEqual([]);
  });
});
