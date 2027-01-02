import { expect } from '@playwright/test';

import { fakePlatform } from '@/testing/mocks/platform';
import { fakeTrials, type FakeTrialStatus } from '@/testing/mocks/trials';

import type { DashboardPages } from '../../../support/dashboard-pages';
import { Given, Then, When } from '../../../support/fixtures';

const CAPITAL = 8000;
const DAY = 24 * 60 * 60 * 1000;

const STATES: Readonly<Record<string, FakeTrialStatus>> = {
  'in coda': 'in coda',
  'in corso': 'in esecuzione',
};

const classicStrategy = (strong: string) => ({
  strategy: 'forza_relativa',
  name: 'Forza relativa',
  parameters: { forti: strong },
  preset: null,
  modified: false,
  summary: '',
  warnings: [],
});

const flowOf = (name: string) => ({ id: `flow-${name}`, name });

const trialOf = (account: string, status: FakeTrialStatus = 'conclusa') =>
  fakeTrials.of(account).find((trial) => trial.status === status);

const openTrials = async (dashboard: DashboardPages, account: string): Promise<void> => {
  await dashboard.open('/trials');
  await dashboard.signInAs(account);
};

const openTrial = async (dashboard: DashboardPages, account: string): Promise<void> => {
  await dashboard.open(`/trials/${trialOf(account)?.id ?? ''}`);
  await dashboard.signInAs(account);
};

const ranking = (dashboard: DashboardPages) =>
  dashboard.page.getByRole('table', { name: 'Classifica dei flussi' });

Given(
  'che {string} ha la prova {string} conclusa e il flusso live {string}',
  async ({ memory }, account: string, _: string, flow: string) => {
    fakePlatform.addUser(account, { hasUserRole: true });
    fakePlatform.addFlow(account, flow, {
      strategyKind: 'classica',
      classicStrategy: classicStrategy('5'),
      allocatedCapital: CAPITAL,
    });
    const started = Date.now() - 2 * DAY;
    fakePlatform.recordEquity(flow, new Date(started), CAPITAL);
    fakePlatform.recordEquity(flow, new Date(started + DAY), CAPITAL * 1.1);
    fakeTrials.add(account, flowOf(flow));
    memory.account = account;
    memory.flow = flow;
  },
);

Given(
  'che {string} ha anche la prova {string} conclusa',
  async ({ memory }, account: string, trial: string) => {
    // The trial is of the same flow as the first, over the month before.
    expect(trial.startsWith(memory.flow)).toBe(true);
    fakeTrials.add(account, flowOf(memory.flow), {
      since: new Date('2026-09-01T00:00:00Z'),
      gain: -2,
    });
  },
);

Given(
  'che {string} ha il flusso {string} con {int} forti',
  async ({}, account: string, flow: string, strong: number) => {
    fakePlatform.addFlow(account, flow, {
      strategyKind: 'classica',
      classicStrategy: classicStrategy(String(strong)),
      allocatedCapital: CAPITAL,
    });
  },
);

Given('che {string} ha una prova in coda', async ({ memory }, account: string) => {
  fakeTrials.add(account, flowOf(memory.flow), { status: STATES['in coda'] });
});

Given('che {string} ha una prova in corso', async ({ memory }, account: string) => {
  fakeTrials.add(account, flowOf(memory.flow), {
    status: STATES['in corso'],
    cyclesDone: 30,
    cyclesTotal: 48,
  });
});

When('{string} apre la prova', async ({ dashboard }, account: string) => {
  await openTrial(dashboard, account);
});

When('{string} apre le prove', async ({ dashboard }, account: string) => {
  await openTrials(dashboard, account);
});

When('{string} apre la classifica includendo le prove', async ({ dashboard }, account: string) => {
  await dashboard.openRanking();
  await dashboard.signInAs(account);
  await dashboard.page.getByRole('switch', { name: 'Mostra anche le prove' }).click();
});

When('{string} apre il riepilogo dei conti', async ({ dashboard }, account: string) => {
  await dashboard.openAccounts();
  await dashboard.signInAs(account);
});

When('{string} cancella la prova', async ({ dashboard }, account: string) => {
  await openTrial(dashboard, account);
  await dashboard.page.getByRole('button', { name: 'Cancella' }).click();
  await dashboard.page.getByRole('button', { name: 'Conferma la cancellazione' }).click();
  await expect(dashboard.page).toHaveURL((url) => url.pathname.endsWith('/trials'));
});

When(
  '{string} sceglie {string} dalla pagina di {string}',
  async ({ dashboard }, account: string, command: string, flow: string) => {
    await dashboard.openFlowAs(account, flow);
    await dashboard.page.getByRole('link', { name: command }).click();
  },
);

When(
  '{string} porta i forti di {string} da {int} a {int} senza salvare e avvia la prova',
  async ({ dashboard }, account: string, flow: string, from: number, to: number) => {
    await dashboard.openFlowEditor(flow);
    await dashboard.signInAs(account);
    const strong = dashboard.page.getByRole('textbox', { name: /forti/i });
    await expect(strong).toHaveValue(String(from));
    await strong.fill(String(to));
    await dashboard.page.getByRole('button', { name: 'Prova sullo storico' }).click();
    await dashboard.page.getByRole('button', { name: 'Avvia la prova' }).click();
    await expect(dashboard.page.getByRole('progressbar')).toBeVisible();
  },
);

When('{string} prepara una nuova prova di {string}', async ({ dashboard }, account, flow) => {
  await openTrials(dashboard, account as string);
  await dashboard.page.getByRole('link', { name: 'Nuova prova' }).click();
  await dashboard.page
    .getByRole('combobox', { name: 'Flusso' })
    .selectOption({ label: flow as string });
});

When('{string} sceglie le due prove concluse', async ({ dashboard }, account: string) => {
  await openTrials(dashboard, account);
  const boxes = dashboard.page.getByRole('checkbox', { name: /^Confronta/ });
  await expect(boxes).toHaveCount(2);
  await boxes.nth(0).click();
  await expect(boxes.nth(0)).toBeChecked();
  await boxes.nth(1).click();
  await dashboard.page.getByRole('link', { name: 'Confronta', exact: true }).click();
});

Then('vede curva, posizioni chiuse, statistiche e cicli', async ({ dashboard }) => {
  const { page } = dashboard;
  await expect(page.getByRole('figure', { name: /contro BTC/ })).toBeVisible();
  await expect(page.getByLabel('Statistiche')).toContainText('Calo massimo');
  await page.getByRole('tab', { name: 'Posizioni' }).click();
  await expect(page.getByRole('table', { name: 'Posizioni chiuse della prova' })).toBeVisible();
  await page.getByRole('tab', { name: 'Cicli' }).click();
  await expect(page.getByRole('list', { name: 'Cicli della prova' })).toContainText(
    'posto 1 in classifica',
  );
});

Then('la prova compare marcata accanto ad {string}', async ({ dashboard }, flow: string) => {
  await expect(ranking(dashboard).getByRole('link', { name: flow, exact: true })).toBeVisible();
  await expect(ranking(dashboard).getByRole('link', { name: `${flow} PROVA` })).toBeVisible();
});

Then('senza chiederle non compare', async ({ dashboard }) => {
  await dashboard.page.getByRole('switch', { name: 'Mostra anche le prove' }).click();
  await expect(ranking(dashboard).getByText('PROVA')).toHaveCount(0);
});

Then('i risultati della prova non sono sommati a nessun conto', async ({ dashboard, memory }) => {
  // The time of the last reading is not a figure of an account.
  const figures = async () => {
    await dashboard.waitUntilRead();
    const text = await dashboard.page.getByRole('main').innerText();
    return text.replace(/Ultimo aggiornamento: [\d:]+/, '');
  };
  await expect(dashboard.page.getByText('Riconciliazione')).toBeVisible();
  const withTrial = await figures();
  fakeTrials.remove(trialOf(memory.account)?.id ?? '');
  await dashboard.page.reload();
  await expect(dashboard.page.getByText('Riconciliazione')).toBeVisible();
  await expect.poll(figures).toBe(withTrial);
  expect(withTrial).not.toContain('PROVA');
});

Then('la prova e i suoi cicli non esistono più', async ({ dashboard, memory }) => {
  await expect(dashboard.page.getByText('Nessuna prova.')).toBeVisible();
  expect(fakeTrials.of(memory.account)).toHaveLength(0);
});

Then('si apre la nuova prova col flusso {string} scelto', async ({ dashboard }, flow: string) => {
  await expect(dashboard.pageHeading()).toHaveText('Nuova prova');
  await expect(dashboard.page.getByRole('combobox', { name: 'Flusso' })).toHaveValue(
    `flow-${flow}`,
  );
});

Then('la prova usa {int} forti', async ({ memory }, strong: number) => {
  expect(fakeTrials.of(memory.account)[0]?.request.parameters).toEqual({ forti: String(strong) });
});

Then('{string} non cambia', async ({}, flow: string) => {
  expect(fakePlatform.flowNamed(flow).classicStrategy?.parameters).toEqual({ forti: '5' });
});

Then('la nuova prova mostra quanti cicli farà', async ({ dashboard }) => {
  await expect(dashboard.page.getByLabel('Stima')).toContainText(/[1-9]\d* cicli/);
});

Then('per una strategia classica nessun costo IA', async ({ dashboard }) => {
  await expect(dashboard.page.getByLabel('Stima')).toContainText('nessun costo IA');
});

Then("la prova mostra l'avanzamento", async ({ dashboard }) => {
  await expect(dashboard.page.getByRole('progressbar')).toBeVisible();
  await expect(dashboard.page.getByText('puoi chiudere la pagina')).toBeVisible();
});

Then('si annulla', async ({ dashboard }) => {
  await dashboard.page.getByRole('button', { name: 'Annulla la prova' }).click();
  await expect(dashboard.page.getByRole('progressbar')).toHaveCount(0);
});

Then('ne vede le curve sovrapposte', async ({ dashboard }) => {
  await expect(
    dashboard.page.getByRole('figure', { name: 'Equity curve sovrapposte' }),
  ).toBeVisible();
});

Then('le cifre affiancate', async ({ dashboard }) => {
  const figures = dashboard.page.getByRole('table', { name: 'Cifre a confronto' });
  await expect(figures.getByRole('columnheader')).toHaveCount(2);
});

Then(
  'il risultato mostra il rendimento del solo tenere BTC nello stesso periodo',
  async ({ dashboard }) => {
    await expect(
      dashboard.page.getByRole('region', { name: 'Rendimento della prova' }),
    ).toContainText('Solo tenere BTC: +3,00%');
  },
);

// Bug 919: the scenario names no user and no flow.
const USER = 'utente';
const FLOW = 'alfa';

Given('una prova conclusa con commissioni {string} USDC', async ({ memory }, fees: string) => {
  fakePlatform.ensureUser(USER);
  fakeTrials.add(USER, flowOf(FLOW), { fees });
  memory.account = USER;
});

When("l'utente apre la prova", async ({ dashboard, memory }) => {
  await openTrial(dashboard, memory.account);
});

Then('le commissioni sono {string}', async ({ dashboard }, fees: string) => {
  const figures = dashboard.page.getByLabel('Statistiche');
  await expect(figures.getByRole('definition').filter({ hasText: 'USDC' })).toHaveText(fees);
});
