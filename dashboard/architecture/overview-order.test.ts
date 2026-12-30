// ADR-grafico-prima-degli-asset-nella-panoramica (R6.5.7): the overview of the flow draws the equity curve right after
// what opens it (the summary of the results, or the readiness of a draft), before every other section.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const OVERVIEW = fileURLToPath(new URL('../src/app/routes/app/flow-overview.tsx', import.meta.url));
const OPENING = 'FlowOpening';
const CURVE = 'EquityCurve';

const sectionsOf = (source: string): string[] =>
  [...source.matchAll(/<([A-Z]\w*)\s+flowId=/g)].map((section) => section[1] ?? '');

const curveFollowsTheOpening = (source: string): boolean => {
  const sections = sectionsOf(source);
  return sections[0] === OPENING && sections[1] === CURVE;
};

const overview = (...sections: string[]): string =>
  sections.map((section) => `<${section} flowId={flowId} />`).join('\n');

describe('ADR-grafico-prima-degli-asset-nella-panoramica: the curve follows the summary', () => {
  it('is red when a section of the assets comes before the curve', () => {
    expect(curveFollowsTheOpening(overview(OPENING, 'LastDecision', CURVE))).toBe(false);
  });

  it('is silent when the curve follows what opens the overview', () => {
    expect(curveFollowsTheOpening(overview(OPENING, CURVE, 'LastDecision'))).toBe(true);
  });

  it('finds the curve right after the opening of the overview of the dashboard', () => {
    expect(curveFollowsTheOpening(readFileSync(OVERVIEW, 'utf8'))).toBe(true);
  });
});
