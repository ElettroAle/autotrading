import { expect } from '@playwright/test';

import { DEFAULT_ASSET_UNIVERSE } from '@/testing/mocks/asset-universe';
import { fakePlatform } from '@/testing/mocks/platform';

import { Given, Then, When } from '../../../support/fixtures';

// The automatic universe of the assets in the form of the flow and in its overview (R7.2.4, ADR
// universo-automatico-degli-asset-per-volume): the API chooses the assets, the dashboard sends the parameters typed
// and shows what the API gives.

const LIST_OF_TODAY = 'Lista di oggi';
const UNIVERSE = 'Universo automatico';

Given(
  'che {string} ha il conto simulato {string}',
  async ({ memory }, account: string, name: string) => {
    fakePlatform.ensureUser(account);
    fakePlatform.addSimulatedAccount(account, name, 1000);
    memory.account = account;
    memory.tradingAccount = name;
  },
);

When(
  '{string} sceglie {string} con {int} asset e chiede {string}',
  async ({ dashboard, memory }, account: string, choice: string, size: number, command: string) => {
    await dashboard.openNewFlowChoice();
    await dashboard.signInAs(account);
    await dashboard.page.getByRole('radio', { name: 'Discrezionale', exact: true }).click();
    const page = dashboard.page;
    await page.getByLabel('Conto', { exact: true }).selectOption({ label: memory.tradingAccount });
    await page.getByLabel('Scelta degli asset', { exact: true }).selectOption({ label: choice });
    await page.getByLabel('Numero di asset', { exact: true }).fill(String(size));
    await dashboard.button(command).click();
  },
);

Then(
  'la dashboard mostra {int} asset con posto, volume ed età',
  async ({ dashboard }, size: number) => {
    const list = dashboard.page.getByRole('table', { name: LIST_OF_TODAY });
    await expect(list.getByRole('row')).toHaveCount(size + 1);
    await expect(list.getByRole('columnheader')).toHaveText([
      'Posto',
      'Asset',
      'Volume',
      'Età (giorni)',
    ]);
  },
);

Given(
  /^che l'universo di "([^"]+)" si è aggiornato lunedì 15\/12 con "([^"]+)" entrato e "([^"]+)" uscito$/,
  async ({ memory }, flow: string, entered: string, exited: string) => {
    const owner = memory.account;
    const assets = [
      ...Array.from(
        { length: DEFAULT_ASSET_UNIVERSE.size - 1 },
        (_, index) => `A${String(index + 1).padStart(2, '0')}`,
      ),
      entered,
    ];
    fakePlatform.addFlow(owner, flow, {
      assets,
      assetUniverse: DEFAULT_ASSET_UNIVERSE,
      universeUpdate: {
        updated_at: '2025-12-15T00:00:00Z',
        next_update: '2025-12-22T00:00:00Z',
        assets,
        entered: [entered],
        exited: [exited],
      },
    });
  },
);

// The overview opens with the step of R1.1.9.

Then(
  '{string} fra gli entrati e {string} fra gli usciti',
  async ({ dashboard }, entered: string, exited: string) => {
    const universe = dashboard.page.getByRole('region', { name: UNIVERSE });
    await expect(universe.getByRole('definition').first()).toHaveText(entered);
    await expect(universe.getByRole('definition').nth(1)).toHaveText(exited);
  },
);
