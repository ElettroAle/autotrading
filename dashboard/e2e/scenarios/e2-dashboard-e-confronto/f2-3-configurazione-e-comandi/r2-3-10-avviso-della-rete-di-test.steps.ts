import { expect } from '@playwright/test';

import { REAL_EXCHANGE, TEST_EXCHANGE, fakePlatform } from '@/testing/mocks/platform';

import type { DashboardPages } from '../../../support/dashboard-pages';
import { Given, Then, When, type ScenarioMemory } from '../../../support/fixtures';

const TEST_NETWORK_NOTICE = /rete di test/;

// The user acting in a step is the one the background signed in.
const expectSignedIn = (memory: ScenarioMemory, account: string): void => {
  expect(account).toBe(memory.account);
};

const testNetworkNotice = (subject: string, networkName: string): string =>
  `${subject} opererà sulla rete di test "${networkName}", senza denaro reale`;

// The network of an account is the one of its exchange, never one set on the exchange (Bug 874).
const accountOn = async (
  dashboard: DashboardPages,
  account: string,
  name: string,
  exchange: string,
): Promise<void> => {
  fakePlatform.addAccountOn(account, name, exchange);
  await dashboard.openAccounts();
};

// The test network the scenario names is the one the exchange of the test network declares.
const expectTestNetwork = (exchange: string, networkName: string): void => {
  expect(fakePlatform.networkOfExchange(exchange)).toEqual({ network: 'test', name: networkName });
};

// A flow of the user on an account of its own on the exchange given.
const flowOn = (memory: ScenarioMemory, flow: string, exchange: string): void => {
  const accountName = `conto-${flow}`;
  fakePlatform.addAccountOn(memory.account, accountName, exchange);
  fakePlatform.addFlow(memory.account, flow, { accountName });
};

Given(
  "che l'exchange {string} è sulla rete di test {string}",
  async ({ dashboard }, exchange: string, networkName: string) => {
    expectTestNetwork(exchange, networkName);
    await dashboard.openAccounts();
  },
);

Then(
  'la registrazione avvisa che il conto opererà sulla rete di test {string} senza denaro reale',
  async ({ dashboard }, networkName: string) => {
    const form = dashboard.page.getByRole('region', { name: 'Nuovo conto' });
    await expect(form.getByRole('note')).toHaveText(testNetworkNotice('Il conto', networkName));
  },
);

Given(
  "che {string} ha il conto {string} sull'exchange {string}",
  async ({ dashboard }, account: string, name: string, exchange: string) => {
    await accountOn(dashboard, account, name, exchange);
  },
);

Given(
  'che {string} ha il conto {string} su un exchange della rete reale',
  async ({ dashboard }, account: string, name: string) => {
    await accountOn(dashboard, account, name, REAL_EXCHANGE);
  },
);

When('{string} apre i suoi conti', async ({ dashboard, memory }, account: string) => {
  expectSignedIn(memory, account);
  await dashboard.openAccounts();
});

Then(
  'il conto {string} è segnato come rete di test {string}',
  async ({ dashboard }, name: string, networkName: string) => {
    await expect(dashboard.accountNetwork(name)).toHaveText(`TEST · ${networkName}`, {
      useInnerText: true,
    });
    // In the detail too: the head of the page of the account (ADR elenco-dei-conti-e-pagina-del-conto).
    await dashboard.openAccount(name);
    await expect(dashboard.accountNetwork(name)).toHaveText(`TEST · ${networkName}`, {
      useInnerText: true,
    });
  },
);

Then('il conto {string} è segnato come rete reale', async ({ dashboard }, name: string) => {
  await expect(dashboard.accountNetwork(name)).toHaveText(/^REALE · /, {
    useInnerText: true,
  });
});

Given(
  'che il flusso {string} è assegnato a un conto sulla rete di test {string}',
  ({ memory }, flow: string, networkName: string) => {
    expectTestNetwork(TEST_EXCHANGE, networkName);
    flowOn(memory, flow, TEST_EXCHANGE);
  },
);

Given(
  'che il flusso {string} è assegnato a un conto sulla rete reale',
  ({ memory }, flow: string) => {
    flowOn(memory, flow, REAL_EXCHANGE);
  },
);

Then(
  'la pagina avvisa che il flusso opera sulla rete di test {string} senza denaro reale',
  async ({ dashboard }, networkName: string) => {
    await expect(dashboard.page.getByRole('note')).toHaveText(
      testNetworkNotice('Il flusso', networkName),
    );
  },
);

Then("la pagina non mostra l'avviso della rete di test", async ({ dashboard }) => {
  await expect(dashboard.flowName()).toBeVisible();
  await expect(dashboard.page.getByText(TEST_NETWORK_NOTICE)).toHaveCount(0);
});

// Yellow for the test network, red for real money: the same colours wherever the network matters (R2.3.10).
Then(
  'il segno della rete del conto {string} è {word}',
  async ({ dashboard }, name: string, colour: string) => {
    const tone = colour === 'giallo' ? /bg-yellow-/ : /bg-red-/;
    expect(['giallo', 'rosso']).toContain(colour);
    await expect(dashboard.accountNetwork(name)).toHaveClass(tone);
  },
);
