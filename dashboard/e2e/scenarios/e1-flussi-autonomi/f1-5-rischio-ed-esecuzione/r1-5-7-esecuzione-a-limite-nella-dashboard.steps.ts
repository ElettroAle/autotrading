import { expect } from '@playwright/test';

import { FLOW_FIELD_INFO } from '@/features/flow-editor/utils/field-info';
import { aHistoryOrder, anExecution } from '@/testing/mocks/history';
import { defaultLimitWaitOf, fakePlatform, versionsWith } from '@/testing/mocks/platform';
import { aWaitingOrder } from '@/testing/mocks/positions';
import { formatInstant } from '@/utils/format-instant';

import type { DashboardPages } from '../../../support/dashboard-pages';
import { Given, Then, When } from '../../../support/fixtures';

// The execution at limit in the dashboard (R1.5.7, ADR esecuzione-a-limite-nella-dashboard): its choice and its wait in
// the configuration of the flow, the orders still waiting under the open positions, how each order was executed in the
// history and the execution among the parts the versions compare. The API gives everything, the default wait and the
// reason of a refusal included; the dashboard shows it and sums nothing.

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

const EXECUTION = 'Esecuzione';
const LIMIT_WAIT = 'Tempo di attesa (minuti)';
const INFO_OF_FIELD: Readonly<Record<string, string>> = {
  [EXECUTION]: FLOW_FIELD_INFO.execution,
  [LIMIT_WAIT]: FLOW_FIELD_INFO.limitWait,
};

const field = (dashboard: DashboardPages, label: string) =>
  dashboard.page.getByLabel(label, { exact: true });

// The scenarios of the configuration name no flow beforehand: the user edits one of hers.
const editFlow = async (dashboard: DashboardPages, account: string) => {
  fakePlatform.ensureUser(account);
  fakePlatform.addFlow(account, FLOW);
  await dashboard.openFlowEditor(FLOW);
  await dashboard.signInAs(account);
};

When(
  '{string} apre la configurazione di un flusso nella dashboard',
  async ({ dashboard }, account: string) => {
    await editFlow(dashboard, account);
  },
);

Then(
  'vede il campo {string} con le scelte {string} e {string}',
  async ({ dashboard }, label: string, first: string, second: string) => {
    await expect(field(dashboard, label)).toBeVisible();
    // The first option leaves the field empty: it is the placeholder of the shared choice field, never a choice.
    await expect(field(dashboard, label).locator('option:not([value=""])')).toHaveText([
      first,
      second,
    ]);
  },
);

Then(
  'scegliendo {string} vede il campo {string} col valore predefinito',
  async ({ dashboard }, choice: string, label: string) => {
    await expect(field(dashboard, label)).toHaveCount(0);
    await field(dashboard, EXECUTION).selectOption({ label: choice });
    const cycleMinutes = fakePlatform.flowNamed(FLOW).cycleMinutes;
    await expect(field(dashboard, label)).toHaveValue(String(defaultLimitWaitOf(cycleMinutes)));
  },
);

Then("ogni campo ha il pulsante di informazioni che ne spiega l'effetto", async ({ dashboard }) => {
  for (const [label, info] of Object.entries(INFO_OF_FIELD)) {
    await dashboard.button(`Informazioni su ${label}`).click();
    await expect(dashboard.page.getByRole('note', { name: `Informazioni su ${label}` })).toHaveText(
      info,
    );
  }
});

When(
  "{string} salva un tempo di attesa oltre l'intervallo del ciclo",
  async ({ dashboard, memory }, account: string) => {
    await editFlow(dashboard, account);
    const cycleMinutes = fakePlatform.flowNamed(FLOW).cycleMinutes;
    await field(dashboard, EXECUTION).selectOption({ label: 'A limite' });
    await field(dashboard, LIMIT_WAIT).fill(String(cycleMinutes + 1));
    await dashboard.button('Salva le modifiche').click();
    memory.flow = FLOW;
  },
);

Then('vede il motivo del rifiuto accanto al campo', async ({ dashboard, memory }) => {
  const cycleMinutes = fakePlatform.flowNamed(memory.flow).cycleMinutes;
  await expect(field(dashboard, LIMIT_WAIT)).toHaveAccessibleDescription(
    `il tempo di attesa non supera l'intervallo del ciclo: ${cycleMinutes} minuti`,
  );
});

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
