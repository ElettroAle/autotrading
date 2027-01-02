import { expect } from '@playwright/test';

import { fakePlatform } from '@/testing/mocks/platform';
import { fakeTrials } from '@/testing/mocks/trials';

import type { DashboardPages } from '../../../support/dashboard-pages';
import { Given, Then, When } from '../../../support/fixtures';
import { dayOf } from '../../../support/italian-day';

const CAPITAL = 8000;
const PROVIDER = 'openrouter';

// The last day is included in the period, so the one before «al» is written.
const prepare = async (
  dashboard: DashboardPages,
  account: string,
  flow: string,
  { since, until }: { since: string; until: string },
): Promise<void> => {
  await dashboard.open(`/trials/new?flow=flow-${flow}`);
  await dashboard.signInAs(account);
  // The radio is drawn as its label.
  await dashboard.page.getByText('Date…').click();
  await dashboard.page.getByLabel('Dal', { exact: true }).fill(since);
  await dashboard.page.getByLabel('Al', { exact: true }).fill(until);
};

const estimate = (dashboard: DashboardPages) =>
  dashboard.page.getByRole('group', { name: 'Stima' });

const startButton = (dashboard: DashboardPages) =>
  dashboard.page.getByRole('button', { name: 'Avvia la prova' });

// The new trial is still the one of the flow.
const ofFlow = (dashboard: DashboardPages, flow: string) =>
  expect(dashboard.page.getByRole('combobox', { name: 'Flusso' })).toHaveValue(`flow-${flow}`);

Given(
  'che {string} ha il flusso {string} che decide con il modello {string} ogni {int} minuti',
  async ({ memory }, account: string, flow: string, model: string, minutes: number) => {
    fakePlatform.addUser(account, { hasUserRole: true });
    fakePlatform.addFlow(account, flow, {
      model,
      cycleMinutes: minutes,
      allocatedCapital: CAPITAL,
    });
    fakePlatform.saveProviderKey(account, PROVIDER, '2026-09-01T00:00:00Z');
    memory.account = account;
    memory.flow = flow;
  },
);

Given(
  'che {string} ha poi tolto la chiave del fornitore del modello',
  async ({}, account: string) => {
    fakePlatform.removeProviderKey(account, PROVIDER);
  },
);

Given(
  'che {string} ha una prova di {string} conclusa col modello',
  async ({}, account: string, flow: string) => {
    fakeTrials.add(
      account,
      { id: `flow-${flow}`, name: flow },
      { model: 'openrouter/deepseek-chat' },
    );
  },
);

When(
  '{string} prepara la prova di {string} dal {int} al {int} {word} {int}',
  async (
    { dashboard },
    account: string,
    flow: string,
    from: number,
    to: number,
    month: string,
    year: number,
  ) => {
    // «dal 1 al 3» is two days: the last one written in the field is included.
    await prepare(dashboard, account, flow, {
      since: dayOf(from, month, year),
      until: dayOf(to - 1, month, year),
    });
  },
);

When('{string} avvia la prova di {string}', async ({ dashboard }, _: string, flow: string) => {
  await ofFlow(dashboard, flow);
  await startButton(dashboard).click();
});

When('{string} conferma il costo della prova', async ({ dashboard, memory }, account: string) => {
  expect(account).toBe(memory.account);
  await dashboard.page.getByRole('button', { name: 'Conferma e avvia' }).click();
});

When('{string} apre la prova di {string}', async ({ dashboard }, account: string, flow: string) => {
  const trial = fakeTrials.of(account).find((each) => each.flowName === flow);
  await dashboard.open(`/trials/${trial?.id ?? ''}`);
  await dashboard.signInAs(account);
});

Then(
  'la pagina mostra {int} cicli, {int} chiamate al modello e il costo stimato',
  async ({ dashboard }, cycles: number, calls: number) => {
    await expect(estimate(dashboard)).toContainText(
      `${cycles} cicli · ${calls} chiamate al modello · costo IA stimato`,
    );
  },
);

Then('la pagina chiede di confermare il costo', async ({ dashboard }) => {
  const dialog = dashboard.page.getByRole('alertdialog', { name: 'Avviare la prova?' });
  await expect(dialog).toContainText('costo IA stimato');
});

Then('nessuna prova di {string} è partita', async ({}, account: string) => {
  expect(fakeTrials.of(account)).toHaveLength(0);
});

Then('la pagina segue la prova di {string}', async ({ dashboard, memory }, flow: string) => {
  await expect(dashboard.page.getByRole('progressbar')).toBeVisible();
  await expect(dashboard.page.getByRole('heading', { name: flow })).toBeVisible();
  expect(fakeTrials.of(memory.account)).toHaveLength(1);
});

Then(
  'la pagina dice che la prova non è possibile perché manca la chiave del fornitore',
  async ({ dashboard }) => {
    await expect(dashboard.page.getByRole('alert')).toContainText(
      'Prova non possibile: manca la chiave del fornitore',
    );
  },
);

Then('la prova di {string} non si può avviare', async ({ dashboard }, flow: string) => {
  await ofFlow(dashboard, flow);
  await expect(startButton(dashboard)).toBeDisabled();
});

Then('il risultato mostra il costo delle chiamate al modello', async ({ dashboard }) => {
  await expect(dashboard.page.getByLabel('Statistiche')).toContainText('Costo IA0,096 USD');
});

Then('ogni ciclo della prova mostra il suo costo', async ({ dashboard }) => {
  await dashboard.page.getByRole('tab', { name: 'Cicli' }).click();
  const cycles = dashboard.page
    .getByRole('list', { name: 'Cicli della prova' })
    .getByRole('listitem')
    .filter({ hasText: 'concluso' });
  await expect(cycles.first()).toContainText('costo IA 0,002 USD');
  await expect(cycles.filter({ hasNotText: 'costo IA' })).toHaveCount(0);
});
