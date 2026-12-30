import { expect } from '@playwright/test';

import { fakePlatform } from '@/testing/mocks/platform';

import type { DashboardPages } from '../../../support/dashboard-pages';
import { Given, Then, When } from '../../../support/fixtures';

const ACCOUNT = 'anna';
const DAY = 24 * 60 * 60 * 1000;
const FLOWS_IN_RANKING = 12;

const flowName = (index: number): string => `flusso ${String(index).padStart(2, '0')}`;

const flowNames = (count: number): string[] =>
  Array.from({ length: count }, (_, index) => flowName(index + 1));

// Each flow grows by its own step, so no two curves lie on each other.
const giveFlowInRanking = (flow: string, step: number): void => {
  fakePlatform.addFlow(ACCOUNT, flow);
  const now = Date.now();
  [3, 2, 1].forEach((days, index) => {
    fakePlatform.recordEquity(flow, new Date(now - days * DAY), 1000 + index * step * 10);
  });
};

const openRanking = async (dashboard: DashboardPages) => {
  await dashboard.openRanking();
  await dashboard.signInAs(ACCOUNT);
  await expect(dashboard.rankingRows()).toHaveCount(FLOWS_IN_RANKING);
};

const chosenBoxes = (dashboard: DashboardPages) =>
  dashboard.ranking().getByRole('checkbox', { checked: true });

Given('che sono un utente con {int} flussi in classifica', async ({}, count: number) => {
  expect(count).toBe(FLOWS_IN_RANKING);
  fakePlatform.addUser(ACCOUNT, { hasUserRole: true });
  flowNames(count).forEach((flow, index) => giveFlowInRanking(flow, index + 1));
});

Given('che ho selezionato tutti i flussi', async ({ dashboard }) => {
  await openRanking(dashboard);
  await dashboard.chooseAllFlows().click();
  await expect(chosenBoxes(dashboard)).toHaveCount(FLOWS_IN_RANKING);
});

When('seleziono {int} flussi e apro il confronto', async ({ dashboard }, count: number) => {
  await openRanking(dashboard);
  for (const flow of flowNames(count)) {
    await dashboard.compareBox(flow).click();
    await expect(dashboard.compareBox(flow)).toBeChecked();
  }
  await dashboard.compareLink().click();
  await expect(dashboard.comparisonChart()).toBeVisible();
});

When('scelgo «Seleziona tutti» nella classifica', async ({ dashboard }) => {
  await openRanking(dashboard);
  await dashboard.chooseAllFlows().click();
});

When('scelgo «Deseleziona tutti»', async ({ dashboard }) => {
  await dashboard.chooseNoFlow().click();
});

Then(
  'il grafico mostra {int} curve, ciascuna distinguibile per colore o tratto e nominata in legenda',
  async ({ dashboard }, count: number) => {
    const inLegend: string[] = [];
    for (const flow of flowNames(count)) {
      await expect(dashboard.comparisonPoints(flow)).toHaveCount(3);
      await expect(dashboard.legendEntry(flow)).toBeVisible();
      inLegend.push(await dashboard.legendStyle(flow));
    }
    await expect(dashboard.comparisonCurves()).toHaveCount(count);
    const drawn = await dashboard.curveStyles();
    expect(new Set(drawn).size).toBe(count);
    expect(inLegend).toEqual(drawn);
  },
);

Then('i {int} flussi risultano selezionati', async ({ dashboard }, count: number) => {
  await expect(chosenBoxes(dashboard)).toHaveCount(count);
});

Then('nessun flusso risulta selezionato', async ({ dashboard }) => {
  await expect(chosenBoxes(dashboard)).toHaveCount(0);
  await expect(dashboard.compareLink()).toBeHidden();
});
