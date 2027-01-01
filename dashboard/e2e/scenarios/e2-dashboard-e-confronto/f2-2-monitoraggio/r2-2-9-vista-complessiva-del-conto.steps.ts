import { expect, type Locator } from '@playwright/test';

import { paths } from '@/config/paths';
import { fakePlatform } from '@/testing/mocks/platform';
import { anOpenPosition } from '@/testing/mocks/positions';

import type { DashboardPages } from '../../../support/dashboard-pages';
import { Given, Then, When } from '../../../support/fixtures';

const USER = 'anna';
const ACCOUNT = 'principale';
const DAY = 24 * 60 * 60 * 1000;

// One start for every instant: two flows recording the same days ago record the same instant.
const STARTED = Date.now();
const daysAgo = (days: number): Date => new Date(STARTED - days * DAY);

/** A flow of the account worth `current` now, with the equity its cycles recorded, as days ago and value. */
const giveFlow = (name: string, current: number, equity: [number, number][] = []): void => {
  fakePlatform.addFlow(USER, name, { currentCapital: current });
  equity.forEach(([days, value]) => fakePlatform.recordEquity(name, daysAgo(days), value));
};

const giveUser = (): void => {
  fakePlatform.giveAccountTo(USER, ACCOUNT, 1000);
};

const accountId = (): string => `account-${ACCOUNT}`;

const openAccountPage = async (dashboard: DashboardPages, path: string): Promise<void> => {
  await dashboard.open(path);
  await dashboard.signInAs(USER);
  await expect(dashboard.pageHeading()).toHaveText(ACCOUNT);
};

const openTotal = async (dashboard: DashboardPages): Promise<void> => {
  await openAccountPage(dashboard, paths.account.getHref(accountId()));
  await dashboard.accountTab('Totale').click();
  await expect(dashboard.accountTab('Totale')).toHaveAttribute('aria-current', 'page');
};

const section = (dashboard: DashboardPages, name: string): Locator =>
  dashboard.content().getByRole('region', { name, exact: true });

const summary = (dashboard: DashboardPages, term: string): Locator =>
  section(dashboard, 'Totale del conto').getByLabel(term, { exact: true });

const flowRow = (dashboard: DashboardPages, name: string): Locator =>
  dashboard
    .content()
    .getByRole('table', { name: 'Elenco dei flussi del conto' })
    .getByRole('row')
    .filter({ has: dashboard.page.getByRole('link', { name, exact: true }) });

const assetRow = (dashboard: DashboardPages, asset: string): Locator =>
  dashboard
    .content()
    .getByRole('table', { name: 'Posizioni del conto per asset' })
    .locator(':scope > tbody > tr')
    .filter({ hasText: new RegExp(`^Asset\\s*${asset}`) });

const quotas = (dashboard: DashboardPages, asset: string): Locator =>
  dashboard.content().getByRole('table', { name: `Quote su ${asset}` });

const quotaRow = (dashboard: DashboardPages, asset: string, flow: string): Locator =>
  quotas(dashboard, asset)
    .getByRole('row')
    .filter({ hasText: new RegExp(`Flusso\\s*${flow}`) });

const chart = (dashboard: DashboardPages): Locator =>
  dashboard.page.getByRole('figure', { name: 'Valore del conto nel tempo' });

const linePoints = (dashboard: DashboardPages, line: string): Locator =>
  chart(dashboard).getByRole('img', { name: new RegExp(`^${line} `) });

Given('un conto con un solo flusso', async ({}) => {
  giveUser();
  giveFlow('alfa', 100);
});

When("l'utente apre la pagina del conto", async ({ dashboard }) => {
  await openAccountPage(dashboard, paths.account.getHref(accountId()));
  await dashboard.waitUntilRead();
});

Then('la scheda "Totale" non c\'è', async ({ dashboard }) => {
  await expect(dashboard.accountTab('Panoramica')).toBeVisible();
  await expect(dashboard.accountTab('Totale')).toHaveCount(0);
});

Given(
  'un conto con il flusso "alfa" che guadagna {int} USDC e il flusso "beta" che perde {int} USDC',
  async ({}, gain: number, loss: number) => {
    giveUser();
    giveFlow('alfa', 1000 + gain, [[2, 1000]]);
    giveFlow('beta', 1000 - loss, [[2, 1000]]);
  },
);

When('l\'utente apre la scheda "Totale"', async ({ dashboard }) => {
  await openTotal(dashboard);
});

Then('vede un guadagno complessivo di {int} USDC', async ({ dashboard }, gain: number) => {
  await expect(summary(dashboard, 'Guadagno nel periodo')).toHaveText(`+${gain} USDC`);
});

Then(
  'vede il guadagno di ciascun flusso e il collegamento alla sua pagina',
  async ({ dashboard }) => {
    await expect(flowRow(dashboard, 'alfa')).toContainText('+120 USDC');
    await expect(flowRow(dashboard, 'beta')).toContainText('-40 USDC');
    for (const name of ['alfa', 'beta']) {
      await expect(flowRow(dashboard, name).getByRole('link', { name })).toHaveAttribute(
        'href',
        `/dashboard${paths.flow.getHref(fakePlatform.flowNamed(name).id)}`,
      );
    }
  },
);

Given('un conto con due flussi con una storia di valori', async ({}) => {
  giveUser();
  giveFlow('alfa', 1100, [
    [3, 1000],
    [2, 1050],
  ]);
  giveFlow('beta', 500, [[1, 480]]);
});

Then('vede la linea del valore complessivo', async ({ dashboard }) => {
  // One point for each instant a flow recorded, and one for the value now.
  await expect(linePoints(dashboard, 'Totale')).toHaveCount(4);
  await expect(linePoints(dashboard, 'alfa')).toHaveCount(0);
});

Then('può aggiungere e togliere la linea di ogni flusso', async ({ dashboard, page }) => {
  for (const [name, points] of [
    ['alfa', 3],
    ['beta', 2],
  ] as const) {
    const choice = page.getByRole('checkbox', { name });
    await choice.check();
    await expect(linePoints(dashboard, name)).toHaveCount(points);
    await choice.uncheck();
    await expect(linePoints(dashboard, name)).toHaveCount(0);
  }
});

Given(
  '"alfa" con {int} SOL al rialzo e "beta" con {int} SOL al ribasso',
  async ({}, long: number, short: number) => {
    giveUser();
    giveFlow('alfa', 1000);
    giveFlow('beta', 1000);
    fakePlatform.holdPositions('alfa', [
      anOpenPosition({
        asset: 'SOL',
        size: String(long),
        entryPrice: '100',
        stop: '90',
        pnl: '7',
        shared: true,
      }),
    ]);
    fakePlatform.holdPositions('beta', [
      anOpenPosition({
        asset: 'SOL',
        side: 'short',
        size: String(short),
        entryPrice: '110',
        stop: '120',
        pnl: '-2',
        shared: true,
      }),
    ]);
  },
);

When('l\'utente guarda le posizioni della scheda "Totale"', async ({ dashboard }) => {
  await openTotal(dashboard);
  await expect(section(dashboard, 'Posizioni per asset')).toBeVisible();
});

Then('vede una sola riga "SOL" al rialzo di {int} SOL', async ({ dashboard }, size: number) => {
  await expect(assetRow(dashboard, 'SOL')).toHaveCount(1);
  await expect(assetRow(dashboard, 'SOL')).toContainText(/Direzione\s*long/);
  await expect(assetRow(dashboard, 'SOL')).toContainText(new RegExp(`Quantità\\s*${size}`));
});

Then(
  'aprendola vede le quote di "alfa" e di "beta" con ingresso, stop e risultato',
  async ({ dashboard, page }) => {
    await expect(quotas(dashboard, 'SOL')).toBeHidden();
    await page.getByText('Quote dei flussi su SOL').click();
    for (const [flow, entry, stop, result] of [
      ['alfa', '100', '90', '+7 USDC'],
      ['beta', '110', '120', '-2 USDC'],
    ] as const) {
      const row = quotaRow(dashboard, 'SOL', flow);
      await expect(row).toContainText(new RegExp(`Prezzo di ingresso\\s*${entry}`));
      await expect(row).toContainText(new RegExp(`Stop\\s*${stop}`));
      await expect(row).toContainText(result);
    }
  },
);

Given('"alfa" con una posizione su un asset che nessun altro flusso ha', async ({}) => {
  giveUser();
  giveFlow('alfa', 1000);
  giveFlow('beta', 1000);
  fakePlatform.holdPositions('alfa', [anOpenPosition({ asset: 'BTC', size: '0.5' })]);
});

Then('la riga dell\'asset mostra la posizione di "alfa"', async ({ dashboard }) => {
  await expect(assetRow(dashboard, 'BTC')).toContainText(/Flussi\s*alfa/);
  await expect(assetRow(dashboard, 'BTC')).toContainText(/Direzione\s*long/);
  await expect(assetRow(dashboard, 'BTC')).toContainText(/Quantità\s*0,5/);
});

Given('un asset condiviso fra "alfa" e "beta"', async ({}) => {
  giveUser();
  giveFlow('alfa', 1000);
  giveFlow('beta', 1000);
  for (const name of ['alfa', 'beta']) {
    fakePlatform.holdPositions(name, [anOpenPosition({ asset: 'SOL', size: '2', shared: true })]);
  }
});

When(
  'l\'utente, nella pagina di "alfa", segue la scritta "condiviso"',
  async ({ dashboard, page }) => {
    await dashboard.openFlow('alfa');
    await dashboard.signInAs(USER);
    await page.getByRole('link', { name: 'condiviso' }).click();
  },
);

Then(
  'arriva alla riga dell\'asset nella scheda "Totale" del conto',
  async ({ dashboard, page }) => {
    await expect(page).toHaveURL(
      (url) => url.pathname === `/dashboard${paths.accountTotal.getHref(accountId())}`,
    );
    await expect(dashboard.accountTab('Totale')).toHaveAttribute('aria-current', 'page');
    await expect(assetRow(dashboard, 'SOL')).toHaveAttribute('aria-current', 'true');
    await expect(assetRow(dashboard, 'SOL')).toBeInViewport();
    await expect(quotas(dashboard, 'SOL')).toBeVisible();
  },
);

Given('la scheda "Totale" aperta', async ({ dashboard }) => {
  giveUser();
  giveFlow('alfa', 1120, [
    [20, 900],
    [3, 1100],
  ]);
  giveFlow('beta', 960, [
    [20, 1000],
    [3, 970],
  ]);
  await openTotal(dashboard);
  await expect(summary(dashboard, 'Guadagno nel periodo')).toHaveText('+180 USDC');
});

When("l'utente sceglie il periodo di {int} giorni", async ({ page }, days: number) => {
  await page.getByLabel('Periodo', { exact: true }).selectOption(`${days}d`);
});

Then(
  'totale, grafico e guadagni dei flussi riguardano gli ultimi {int} giorni',
  async ({ dashboard }, days: number) => {
    await expect(dashboard.page.getByLabel('Periodo', { exact: true })).toHaveValue(`${days}d`);
    await expect(summary(dashboard, 'Guadagno nel periodo')).toHaveText('+10 USDC');
    // The instant of three days ago and the value now: the cycles of twenty days ago are out.
    await expect(linePoints(dashboard, 'Totale')).toHaveCount(2);
    await expect(flowRow(dashboard, 'alfa')).toContainText('+20 USDC');
    await expect(flowRow(dashboard, 'beta')).toContainText('-10 USDC');
  },
);
