import { expect, type Locator } from '@playwright/test';

import { fakePlatform } from '@/testing/mocks/platform';

import { Given, Then, When } from '../../../support/fixtures';

const USER = 'anna';
const FLOW = 'alfa';
const DAY = 24 * 60 * 60 * 1000;
const READ_EQUITY = 330;
// The cycles of the last three days, and the instant halfway between the last two, from the start of the scenario.
const NOW = Date.now();
const CYCLES = [3, 2, 1].map((days) => new Date(NOW - days * DAY));
const READ_AT = new Date(NOW - 1.5 * DAY);

const boxOf = async (locator: Locator) => {
  const box = await locator.boundingBox();
  if (box === null) {
    throw new Error('il pallino non è disegnato');
  }
  return box;
};

Given('un flusso con posizioni aperte e un ciclo al giorno', async ({}) => {
  fakePlatform.addUser(USER, { hasUserRole: true });
  fakePlatform.addFlow(USER, FLOW, { allocatedCapital: 300 });
  CYCLES.forEach((plannedAt, index) => {
    fakePlatform.recordEquity(FLOW, plannedAt, 305 + index);
  });
});

When('il controllo dei conti legge il conto fra due cicli', async ({}) => {
  fakePlatform.recordReading(FLOW, READ_AT, READ_EQUITY);
});

Then(
  "l'equity curve del flusso ha un punto a quell'istante, senza pallino",
  async ({ dashboard, page }) => {
    await dashboard.openFlow(FLOW);
    await dashboard.signInAs(USER);
    await expect(dashboard.equityPoints()).toHaveCount(CYCLES.length);
    await expect(dashboard.equityPoint(READ_EQUITY)).toHaveCount(0);
    // The point of the line at that instant shows under the pointer, halfway between the dots of the cycles around it.
    const figure = page.getByRole('figure', { name: 'Equity curve' });
    await figure.scrollIntoViewIfNeeded();
    const before = await boxOf(dashboard.equityPoint(306));
    const after = await boxOf(dashboard.equityPoint(307));
    await page.mouse.move((before.x + after.x + before.width) / 2, before.y);
    await expect(figure).toContainText(`Equity : ${READ_EQUITY}`);
  },
);

Then('i punti dei cicli hanno il pallino', async ({ dashboard }) => {
  const shown = await dashboard
    .equityPoints()
    .evaluateAll((points) =>
      points.map((point) => Date.parse(point.getAttribute('data-planned-at') ?? '')),
    );
  expect(shown).toEqual(CYCLES.map((plannedAt) => plannedAt.getTime()));
});
