import { expect, test } from '@playwright/test';

import { paths } from '@/config/paths';
import { fakePlatform } from '@/testing/mocks/platform';
import { anOpenPosition } from '@/testing/mocks/positions';

import { DashboardPages } from '../support/dashboard-pages';
import { measurePages, signInOnTheFlows } from '../support/every-page';
import { routeToFakes } from '../support/fake-network';

const ACCOUNT = 'anna';
const FLOWS = ['strategia-con-un-nome-molto-lungo-senza-spazi-alfa', 'beta'];
const DAY = Date.UTC(2026, 10, 14, 9, 0);
const HOUR = 3_600_000;

test.beforeEach(async ({ page, baseURL }) => {
  fakePlatform.reset();
  await routeToFakes(page, new URL(baseURL ?? 'http://127.0.0.1').origin);
});

// ADR scheda-totale-nella-pagina-del-conto: the tab Totale reads well on a phone, with the quotas of an asset open.
test('ADR scheda-totale-nella-pagina-del-conto: the tab Totale stays within a screen 360 pixels wide', async ({
  page,
}) => {
  const dashboard = new DashboardPages(page);
  await page.setViewportSize({ width: 360, height: 780 });
  fakePlatform.addUser(ACCOUNT, { hasUserRole: true });
  FLOWS.forEach((name) => {
    fakePlatform.addFlow(ACCOUNT, name, { currentCapital: 123456789 });
    fakePlatform.recordEquity(name, new Date(DAY - HOUR), 100);
    fakePlatform.recordEquity(name, new Date(DAY), 104);
    fakePlatform.holdPositions(name, [anOpenPosition({ asset: 'SOL', size: '123456.789' })]);
  });
  const accountId = fakePlatform.flowNamed('beta').accountId ?? '';
  await signInOnTheFlows(dashboard, ACCOUNT);

  const measured = await measurePages(dashboard, {
    accountTotal: paths.accountTotal.getHref(accountId, 'SOL'),
  });

  await expect(page.getByRole('table', { name: 'Quote su SOL' })).toBeVisible();
  expect(measured.get('accountTotal')).toEqual([]);
});
