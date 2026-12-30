import { expect, test } from '@playwright/test';

import { fakePlatform } from '@/testing/mocks/platform';

import { DashboardPages } from '../support/dashboard-pages';
import { routeToFakes } from '../support/fake-network';

const ACCOUNT = 'anna';
const PHONE = { width: 360, height: 780 } as const;
const HOUR = 60 * 60 * 1000;
const INITIAL_CAPITAL = 1000;
const FLOWS = Array.from(
  { length: 30 },
  (_, index) => `flusso-con-un-nome-lungo-numero-${index + 1}`,
);

test.beforeEach(async ({ page, baseURL }) => {
  fakePlatform.reset();
  await routeToFakes(page, new URL(baseURL ?? 'http://127.0.0.1').origin);
});

// ADR-confronto-senza-limite-di-flussi: with many curves on a phone, legend and tooltip stay readable and inside.
test('many curves keep legend and tooltip within the screen of a phone', async ({ page }) => {
  const dashboard = new DashboardPages(page);
  await page.setViewportSize(PHONE);
  fakePlatform.ensureUser(ACCOUNT);
  const now = Date.now();
  const ids = FLOWS.map((flow, index) => {
    fakePlatform.addFlow(ACCOUNT, flow, { allocatedCapital: INITIAL_CAPITAL });
    fakePlatform.recordEquity(flow, new Date(now - 2 * HOUR), INITIAL_CAPITAL);
    fakePlatform.recordEquity(flow, new Date(now - HOUR), INITIAL_CAPITAL + index);
    return fakePlatform.flowNamed(flow).id;
  });
  await dashboard.open(`/comparison?${ids.map((id) => `flow=${id}`).join('&')}`);
  await dashboard.signInAs(ACCOUNT);
  await expect(dashboard.comparisonCurves()).toHaveCount(FLOWS.length);
  expect(new Set(await dashboard.curveStyles()).size).toBe(FLOWS.length);
  for (const flow of FLOWS) {
    await expect(dashboard.legendEntry(flow)).toBeVisible();
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
    PHONE.width,
  );

  const figure = dashboard.comparisonChart();
  const plot = figure.locator('.recharts-cartesian-grid');
  await plot.scrollIntoViewIfNeeded();
  const area = await plot.boundingBox();
  await page.touchscreen.tap(
    (area?.x ?? 0) + (area?.width ?? 0) - 4,
    (area?.y ?? 0) + (area?.height ?? 0) / 2,
  );
  const tooltip = figure.locator('.recharts-default-tooltip');
  await expect(tooltip).toBeVisible();
  await expect(tooltip.locator('li')).toHaveCount(FLOWS.length);

  const box = await tooltip.boundingBox();
  const chart = await figure.locator('svg.recharts-surface').boundingBox();
  expect(box?.x).toBeGreaterThanOrEqual(0);
  expect((box?.x ?? 0) + (box?.width ?? 0)).toBeLessThanOrEqual(PHONE.width);
  expect(box?.y).toBeGreaterThanOrEqual(chart?.y ?? 0);
  expect((box?.y ?? 0) + (box?.height ?? 0)).toBeLessThanOrEqual(
    (chart?.y ?? 0) + (chart?.height ?? 0),
  );
  // What does not fit scrolls inside the tooltip, down to the last curve.
  await tooltip.locator('li').last().scrollIntoViewIfNeeded();
  await expect(tooltip.locator('li').last()).toBeInViewport();
  expect(await tooltip.evaluate((element) => element.scrollTop)).toBeGreaterThan(0);
});
