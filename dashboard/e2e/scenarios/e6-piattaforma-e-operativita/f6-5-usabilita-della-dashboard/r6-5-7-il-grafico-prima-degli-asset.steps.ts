import { expect, type Locator } from '@playwright/test';

import { DEFAULT_ASSET_UNIVERSE } from '@/testing/mocks/asset-universe';
import { aStrategyCycle } from '@/testing/mocks/cycles';
import { fakePlatform } from '@/testing/mocks/platform';

import type { DashboardPages } from '../../../support/dashboard-pages';
import { Given, Then } from '../../../support/fixtures';

// R6.5.7, ADR grafico-prima-degli-asset-nella-panoramica: a classic flow with an automatic universe, whose overview has
// every section of the assets.

const OWNER = 'anna';
const FLOW = 'alfa';
const CAPITAL = 1000;
const ASSETS = ['BTC', 'ETH'];
const HOUR = 60 * 60_000;

const summary = (dashboard: DashboardPages): Locator => dashboard.results();

const equityCurve = (dashboard: DashboardPages): Locator => dashboard.zone('Equity curve');

const ranking = (dashboard: DashboardPages): Locator =>
  dashboard.content().getByRole('table', { name: 'Classifica di Forza relativa' });

const coins = (dashboard: DashboardPages): Locator => dashboard.zone('Universo automatico');

const lastDecision = (dashboard: DashboardPages): Locator => dashboard.zone('Ultima decisione');

const follows = async (first: Locator, second: Locator): Promise<boolean> => {
  const later = await second.elementHandle();
  return first.evaluate(
    (element, other) =>
      other !== null &&
      (element.compareDocumentPosition(other) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0,
    later,
  );
};

const aFlowWithExecutedCycles = (): void => {
  const ranAt = new Date(Date.now() - HOUR);
  fakePlatform.addUser(OWNER, { hasUserRole: true });
  fakePlatform.addFlow(OWNER, FLOW, {
    status: 'attivo',
    allocatedCapital: CAPITAL,
    currentCapital: CAPITAL,
    assets: ASSETS,
    strategyKind: 'classica',
    assetUniverse: DEFAULT_ASSET_UNIVERSE,
    universeUpdate: {
      updated_at: ranAt.toISOString(),
      next_update: ranAt.toISOString(),
      assets: ASSETS,
      entered: [],
      exited: [],
    },
  });
  fakePlatform.recordEquity(FLOW, ranAt, CAPITAL);
  fakePlatform.recordCycles(FLOW, [
    aStrategyCycle(ranAt, {
      strategia: 'Forza relativa',
      valore: 'variazione 336h',
      nota: null,
      asset: ASSETS.map((asset, index) => ({
        asset,
        posto: index + 1,
        valore: '1',
        categoria: 'neutro',
        posizione: null,
        azione: 'mantieni',
        motivo: 'senza posizione, mantiene',
      })),
    }),
  ]);
};

Given('che apro la panoramica di un flusso con cicli eseguiti', async ({ dashboard, memory }) => {
  aFlowWithExecutedCycles();
  memory.account = OWNER;
  memory.flow = FLOW;
  await dashboard.openFlowAs(OWNER, FLOW);
  await expect(dashboard.flowName()).toHaveText(FLOW);
});

Then("l'equity curve compare subito dopo il riepilogo", async ({ dashboard }) => {
  await expect(summary(dashboard)).toBeVisible();
  await expect(equityCurve(dashboard)).toBeVisible();
  const next = await summary(dashboard).evaluate((element) =>
    element.nextElementSibling?.getAttribute('aria-labelledby'),
  );
  expect(next).toBe('equity-curve');
});

Then(
  "classifica, lista delle monete e ultima decisione compaiono dopo l'equity curve",
  async ({ dashboard }) => {
    for (const section of [ranking(dashboard), coins(dashboard), lastDecision(dashboard)]) {
      await expect(section).toBeVisible();
      expect(await follows(equityCurve(dashboard), section)).toBe(true);
    }
  },
);
