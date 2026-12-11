import { expect } from '@playwright/test';

import { aHistoryOrder, anExecution } from '@/testing/mocks/history';
import { fakePlatform, versionsWith } from '@/testing/mocks/platform';
import { aWaitingOrder } from '@/testing/mocks/positions';
import { formatInstant } from '@/utils/format-instant';

import type { DashboardPages } from '../../../support/dashboard-pages';
import { Given, Then, When } from '../../../support/fixtures';

// The execution at limit in the dashboard (R1.5.7, ADR esecuzione-a-limite-nella-dashboard): the orders still waiting
// under the open positions, how each order was executed in the history and the execution among the parts the
// versions compare. The API gives everything; the dashboard shows it and sums nothing.

// The scenarios name the user only when she acts: the flow they prepare beforehand is hers.
const OWNER = 'anna';
const FLOW = 'alfa';
const WAITING_ORDERS = 'Ordini in attesa';
const EXPIRY = '2026-11-12T14:00:00Z';
const LIMIT_WAIT_MINUTES = 15;
const AT_LIMIT = { price: '90000', size: '0.001' };
const AT_MARKET = { price: '90010', size: '0.001' };
const DAY = Date.UTC(2026, 10, 12, 11);
const MINUTE = 60_000;

const waitingOrders = (dashboard: DashboardPages) =>
  dashboard.page.getByRole('table', { name: WAITING_ORDERS });

Given("che il flusso ha un'apertura long di BTC in attesa", async ({ memory }) => {
  fakePlatform.giveFlowTo(OWNER, FLOW);
  fakePlatform.holdWaitingOrders(FLOW, [
    aWaitingOrder({
      asset: 'BTC',
      side: 'acquisto',
      kind: 'apertura',
      price: '90000',
      size: '0.002',
      filledSize: '0.001',
      expiresAt: EXPIRY,
    }),
  ]);
  memory.flow = FLOW;
});

Then(
  "vede l'elenco {string} con asset, lato, apertura o chiusura, prezzo, quantità, quantità eseguita e scadenza",
  async ({ dashboard }, title: string) => {
    const row = dashboard.page.getByRole('table', { name: title }).locator('tbody tr');
    await expect(row).toHaveCount(1);
    await expect(row.locator('td')).toHaveText([
      'AssetBTC',
      'Latoacquisto',
      'Tipoapertura',
      'Prezzo90.000',
      'Quantità0,002',
      'Quantità eseguita0,001',
      `Scadenza${formatInstant(EXPIRY)}`,
    ]);
  },
);

Then("senza ordini in attesa l'elenco non compare", async ({ dashboard, memory }) => {
  await expect(waitingOrders(dashboard)).toBeVisible();
  fakePlatform.holdWaitingOrders(memory.flow, []);
  await dashboard.openFlow(memory.flow);
  await expect(dashboard.page.getByText('Nessuna posizione aperta.')).toBeVisible();
  await expect(dashboard.page.getByText(WAITING_ORDERS)).toHaveCount(0);
});

Given(
  'che un ordine del flusso è stato concluso in parte a limite e in parte a mercato',
  async ({ memory }) => {
    const flow = fakePlatform.giveFlowTo(OWNER, FLOW);
    const account = fakePlatform.user(OWNER).accounts.find(({ id }) => id === flow.accountId);
    const owner = {
      flowId: flow.id,
      flow: FLOW,
      accountId: flow.accountId ?? '',
      account: account?.name ?? '',
      version: flow.version,
    };
    const waited = new Date(DAY);
    const expired = new Date(DAY + LIMIT_WAIT_MINUTES * MINUTE);
    fakePlatform
      .recordsOf(OWNER)
      .orders.push(
        aHistoryOrder(
          owner,
          'BTC',
          waited,
          [anExecution(waited, AT_LIMIT.price, AT_LIMIT.size, '0.01')],
          AT_LIMIT.price,
        ),
        aHistoryOrder(owner, 'BTC', expired, [
          anExecution(expired, AT_MARKET.price, AT_MARKET.size, '0.04'),
        ]),
      );
    memory.flow = FLOW;
  },
);

When('{string} apre le operazioni del flusso', async ({ dashboard, memory }, account: string) => {
  await dashboard.openHistory();
  await dashboard.signInAs(account);
  await dashboard.openHistoryTab('Ordini');
  await dashboard.chooseFilter('Flusso', memory.flow);
});

Then(
  "l'operazione riporta la quantità eseguita a limite e quella a mercato",
  async ({ dashboard }) => {
    const rows = dashboard.historyRows('Ordini');
    await expect(rows).toHaveCount(2);
    const executedIn = async (execution: string) => {
      const row = rows.filter({ hasText: execution });
      await expect(dashboard.cell(row, 'Asset')).toHaveText('AssetBTC');
      await expect(dashboard.cell(row, 'Esecuzione')).toHaveText(`Esecuzione${execution}`);
      await row.getByText('1 esecuzione').click();
      return row.getByRole('table', { name: 'Esecuzioni' }).locator('tbody td').nth(2);
    };
    await expect(await executedIn('A limite a 90.000')).toHaveText(AT_LIMIT.size);
    await expect(await executedIn('A mercato')).toHaveText(AT_MARKET.size);
  },
);

Given(
  "che {string} ha cambiato l'esecuzione del flusso da {string} a {string}",
  async ({ memory }, account: string, before: string, after: string) => {
    expect([before, after]).toEqual(['a mercato', 'a limite']);
    fakePlatform.ensureUser(account);
    fakePlatform.addFlow(account, FLOW, {
      versions: versionsWith(
        {},
        { execution: { mode: 'limit', limit_wait_minutes: LIMIT_WAIT_MINUTES } },
      ),
    });
    memory.account = account;
    memory.flow = FLOW;
  },
);

When('confronta le due versioni', async ({ dashboard, memory }) => {
  await dashboard.openAndSignInAs(memory.account);
  await dashboard.openVersionsOf(memory.flow);
  await dashboard.compare(1, 2);
});

Then(
  "il confronto mostra l'esecuzione e il tempo di attesa cambiati",
  async ({ dashboard, page }) => {
    const changed = dashboard
      .comparison()
      .getByRole('row')
      .filter({ has: page.locator('mark') });
    await expect(changed.getByRole('rowheader')).toHaveText(['esecuzione', 'tempo di attesa']);
    await expect(changed.locator('mark')).toHaveText([
      'a mercato',
      'a limite',
      'nessuno',
      `${LIMIT_WAIT_MINUTES} minuti`,
    ]);
  },
);
