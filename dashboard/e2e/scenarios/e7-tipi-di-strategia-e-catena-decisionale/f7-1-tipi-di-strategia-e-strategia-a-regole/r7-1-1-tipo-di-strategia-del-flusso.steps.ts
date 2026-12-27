import { expect } from '@playwright/test';

import { configurationOf, fakePlatform } from '@/testing/mocks/platform';
import { anOpenPosition } from '@/testing/mocks/positions';

import type { DashboardPages } from '../../../support/dashboard-pages';
import { Given, Then, When, type ScenarioMemory } from '../../../support/fixtures';

const MODEL = 'openrouter/deepseek-chat';
const CREATE = 'Crea il flusso';
const SAVE = 'Salva le modifiche';
const TEN_ASSETS = ['BTC', 'ETH', 'SOL', 'DOGE', 'XRP', 'ADA', 'AVAX', 'LINK', 'DOT', 'LTC'];
// What only a flow that decides with the agent shows: provider and key go with the choice of the model.
const AGENT_FIELDS = [
  'Modello',
  'Memoria attiva',
  'Istruzioni',
  'System prompt',
  'Confidenza minima (0-100)',
  "Esposizione degli altri flussi del conto nel contesto dell'agente",
  "Commissioni nel contesto dell'agente",
];

// The user acting in a step is the one the background signed in.
const expectSignedIn = (memory: ScenarioMemory, account: string): void => {
  expect(account).toBe(memory.account);
};

const summary = (dashboard: DashboardPages) =>
  dashboard.page.getByLabel('Riepilogo della strategia');

const chooseStrategy = async (dashboard: DashboardPages, strategy: string): Promise<void> => {
  await dashboard.openNewFlowChoice();
  await dashboard.page.getByRole('radio', { name: strategy, exact: true }).click();
  await expect(dashboard.field('Forti')).toBeVisible();
};

const setParameter = async (dashboard: DashboardPages, label: string, value: number) => {
  await dashboard.field(label).fill(String(value));
};

// What a creation needs besides the strategy: name, account, assets, risk and capital.
const fillTheRest = async (
  dashboard: DashboardPages,
  memory: ScenarioMemory,
  assets: readonly string[],
): Promise<void> => {
  await dashboard.field('Nome').fill('beta');
  await dashboard.field('Conto').selectOption({ label: memory.tradingAccount });
  for (const asset of assets) {
    await dashboard.chooseAsset(asset);
  }
  await dashboard.field('Leva massima').fill('3');
  await dashboard.field('Esposizione massima del margine (%)').fill('10');
  await dashboard.field('Capitale allocato').fill('1000');
};

Given(
  'che {string} ha il conto simulato {string} con {int} di saldo',
  async ({ dashboard, memory }, account: string, name: string, balance: number) => {
    memory.account = account;
    memory.tradingAccount = name;
    fakePlatform.addUser(account, { hasUserRole: true });
    fakePlatform.addSimulatedAccount(account, name, balance);
    fakePlatform.saveProviderKey(account, 'openrouter', '2026-11-14T09:00:00+00:00');
    await dashboard.openAndSignInAs(account);
    await expect(dashboard.pageHeading()).toHaveText('I tuoi flussi');
  },
);

Given(
  'che {string} ha il flusso {string} creato prima di questo requisito',
  async ({ memory }, account: string, name: string) => {
    expectSignedIn(memory, account);
    fakePlatform.addConfiguredFlow(account, name, {
      account_id: fakePlatform.accountNamed(memory.tradingAccount).id,
      model: { name: MODEL, parameters: { temperature: '1' } },
    });
  },
);

When(
  '{string} apre la pagina di {string}',
  async ({ dashboard, memory }, account: string, name: string) => {
    expectSignedIn(memory, account);
    await dashboard.openFlow(name);
  },
);

Then("{string} ha l'etichetta {string}", async ({ dashboard }, name: string, label: string) => {
  await expect(dashboard.page.getByRole('region', { name })).toBeVisible();
  await expect(dashboard.page.getByLabel('Tipo di strategia')).toHaveText(label);
});

Then("{string} decide con l'agente come oggi", async ({ dashboard }, name: string) => {
  expect(configurationOf(fakePlatform.flowNamed(name))).toMatchObject({
    strategy_kind: 'discrezionale',
    classic_strategy: null,
    model: { name: MODEL },
  });
  await dashboard.openFlowEditor(name);
  await expect(dashboard.page.getByRole('radio', { name: 'Discrezionale' })).toBeChecked();
  await expect(dashboard.field('Modello')).toHaveValue(MODEL);
});

When(
  '{string} apre la creazione di un flusso nella dashboard',
  async ({ dashboard, memory }, account: string) => {
    expectSignedIn(memory, account);
    await dashboard.openNewFlowChoice();
  },
);

Then(
  'il form mostra solo la sezione {string} con i gruppi {string}, {string} e {string}',
  async ({ dashboard }, section: string, first: string, second: string, third: string) => {
    const form = dashboard.page.getByRole('form', { name: 'Configurazione del flusso' });
    const choice = form.getByRole('group', { name: section, exact: true });
    await expect(choice).toBeVisible();
    for (const group of [first, second, third]) {
      await expect(choice.getByRole('group', { name: group, exact: true })).toBeVisible();
    }
    await expect(form.getByLabel('Nome', { exact: true })).toHaveCount(0);
    await expect(form.getByRole('button', { name: CREATE })).toHaveCount(0);
  },
);

Then('nessuna scheda è selezionata', async ({ dashboard }) => {
  const radios = dashboard.page.getByRole('radio');
  await expect(radios).not.toHaveCount(0);
  for (const radio of await radios.all()) {
    await expect(radio).not.toBeChecked();
  }
});

When(
  '{string} sceglie nella creazione la scheda {string}',
  async ({ dashboard, memory }, account: string, strategy: string) => {
    expectSignedIn(memory, account);
    await chooseStrategy(dashboard, strategy);
  },
);

Then(
  'il form mostra la lista delle configurazioni predefinite e il pannello dei parametri della strategia',
  async ({ dashboard }) => {
    await expect(dashboard.field('Configurazione predefinita')).toBeVisible();
    await expect(
      dashboard.page.getByRole('group', { name: 'Classifica', exact: true }),
    ).toBeVisible();
    await expect(
      dashboard.page.getByRole('group', { name: 'Posizioni', exact: true }),
    ).toBeVisible();
    await expect(summary(dashboard)).not.toBeEmpty();
  },
);

Then(
  "il form non mostra fornitore, chiave, modello, memoria, istruzioni, system prompt, confidenza minima e contesti per l'agente",
  async ({ dashboard }) => {
    for (const label of AGENT_FIELDS) {
      await expect(dashboard.page.getByLabel(label, { exact: true })).toHaveCount(0);
    }
    await expect(dashboard.page.getByRole('link', { name: 'Chiavi dei fornitori IA' })).toHaveCount(
      0,
    );
  },
);

Then(
  'la fonte {string} compare in sola lettura con la dicitura {string}',
  async ({ dashboard }, source: string, wording: string) => {
    const sources = dashboard.page.getByRole('list', { name: 'Fonti della strategia' });
    await expect(sources.getByRole('listitem').filter({ hasText: source })).toContainText(wording);
    await expect(dashboard.page.getByRole('checkbox', { name: source, exact: true })).toHaveCount(
      0,
    );
  },
);

Given(
  'che {string} ha scelto nella creazione la strategia {string} con i valori predefiniti',
  async ({ dashboard, memory }, account: string, strategy: string) => {
    expectSignedIn(memory, account);
    await chooseStrategy(dashboard, strategy);
    await expect(dashboard.field('Forti')).toHaveValue('5');
  },
);

When(
  '{string} porta i forti da {int} a {int}',
  async ({ dashboard, memory }, account: string, from: number, to: number) => {
    expectSignedIn(memory, account);
    await expect(summary(dashboard)).toContainText(`va long sui ${from} più forti`);
    await setParameter(dashboard, 'Forti', to);
  },
);

Then('la frase in cima al pannello dice {string}', async ({ dashboard }, text: string) => {
  await expect(summary(dashboard)).toContainText(text);
});

Given(
  'che {string} ha scelto nella creazione la strategia {string}',
  async ({ dashboard, memory }, account: string, strategy: string) => {
    expectSignedIn(memory, account);
    await chooseStrategy(dashboard, strategy);
  },
);

When(
  '{string} scrive {int} nei forti e salva',
  async ({ dashboard, memory }, account: string, strong: number) => {
    expectSignedIn(memory, account);
    await fillTheRest(dashboard, memory, ['BTC']);
    await setParameter(dashboard, 'Forti', strong);
    await dashboard.button(CREATE).click();
  },
);

Then('sotto il campo compare {string}', async ({ dashboard }, reason: string) => {
  await expect(dashboard.page.locator('#flow-strategy-forti-error')).toHaveText(reason);
  await expect(dashboard.field('Forti')).toHaveAttribute('aria-invalid', 'true');
});

Then('il flusso non è creato', async ({ dashboard, memory }) => {
  await expect(dashboard.pageHeading()).toHaveText('Nuovo flusso');
  expect(fakePlatform.flowsOf(memory.account)).toEqual([]);
});

Given(
  'che {string} ha scelto la strategia {string} con {int} forti, {int} deboli e quota {int}%',
  async (
    { dashboard, memory },
    account: string,
    strategy: string,
    strong: number,
    weak: number,
    quota: number,
  ) => {
    expectSignedIn(memory, account);
    fakePlatform.offerTradableAssets(TEN_ASSETS);
    await chooseStrategy(dashboard, strategy);
    await setParameter(dashboard, 'Forti', strong);
    await setParameter(dashboard, 'Deboli', weak);
    await setParameter(dashboard, 'Quota per posizione', quota);
  },
);

Given(
  'che il rischio del flusso ha esposizione complessiva massima {int}%',
  async ({ dashboard }, percent: number) => {
    await dashboard.field('Esposizione complessiva massima del margine (%)').fill(String(percent));
  },
);

// The warnings the form shows when the user saves: the form leaves the page once the flow is created.
When('{string} salva il flusso', async ({ dashboard, memory }, account: string) => {
  expectSignedIn(memory, account);
  await fillTheRest(dashboard, memory, TEN_ASSETS);
  const warnings = dashboard.page.getByRole('list', { name: 'Avvisi della strategia' });
  await expect(warnings).toBeVisible();
  memory.strategyWarnings = await warnings.getByRole('listitem').allTextContents();
  await dashboard.button(CREATE).click();
});

Then('il form avvisa {string}', ({ memory }, warning: string) => {
  expect(memory.strategyWarnings).toContain(warning);
});

Then('il flusso è creato', async ({ dashboard, memory }) => {
  await expect(dashboard.pageHeading()).toHaveText('I tuoi flussi');
  expect(fakePlatform.flowsOf(memory.account).map((flow) => flow.name)).toEqual(['beta']);
});

Given(
  'che {string} ha il flusso discrezionale {string} con un long aperto su {string} con stop loss a {int}',
  async ({ memory }, account: string, name: string, asset: string, stop: number) => {
    expectSignedIn(memory, account);
    memory.flow = name;
    fakePlatform.addConfiguredFlow(account, name, {
      account_id: fakePlatform.accountNamed(memory.tradingAccount).id,
      assets: TEN_ASSETS,
      model: { name: MODEL, parameters: { temperature: '1' } },
      risk_limits: {
        max_leverage: 3,
        max_margin_exposure_percent: '10',
        max_value_exposure_percent: null,
        max_total_margin_exposure_percent: null,
        max_total_value_exposure_percent: null,
      },
      allocated_capital: '1000',
    });
    fakePlatform.changeFlow(name, { status: 'attivo' });
    fakePlatform.holdPositions(name, [anOpenPosition({ asset, side: 'long', stop: String(stop) })]);
  },
);

When(
  '{string} sceglie per {string} la strategia {string}',
  async ({ dashboard, memory }, account: string, name: string, strategy: string) => {
    expectSignedIn(memory, account);
    await dashboard.openFlowEditor(name);
    await dashboard.page.getByRole('radio', { name: strategy, exact: true }).click();
    await expect(dashboard.field('Forti')).toBeVisible();
    await dashboard.button(SAVE).click();
  },
);

Then('la conferma elenca il long su {string}', async ({ dashboard }, asset: string) => {
  const confirmation = dashboard.page.getByRole('alertdialog');
  await expect(confirmation.getByRole('list', { name: 'Posizioni aperte' })).toContainText(
    `long su ${asset}`,
  );
});

When('{string} conferma', async ({ dashboard, memory }, account: string) => {
  expectSignedIn(memory, account);
  await dashboard.page
    .getByRole('alertdialog')
    .getByRole('button', { name: 'Conferma il cambio' })
    .click();
});

Then(
  '{string} ha una versione nuova della configurazione con tipo {string}',
  async ({ dashboard }, name: string, kind: string) => {
    await expect(dashboard.message('Modifiche salvate: versione 2')).toBeVisible();
    const configuration = configurationOf(fakePlatform.flowNamed(name));
    expect(configuration.version).toBe(2);
    expect(configuration.strategy_kind).toBe(kind.toLowerCase());
  },
);

Then(
  'il long su {string} tiene lo stop loss a {int}',
  async ({ dashboard, memory }, asset: string, stop: number) => {
    const held = fakePlatform.openPositionsOf(fakePlatform.flowNamed(memory.flow).id);
    expect(held.find((position) => position.asset === asset)?.stop_price).toBe(String(stop));
    await dashboard.openPositionsOf(memory.flow);
    await expect(dashboard.openPositionRows().filter({ hasText: asset })).toBeVisible();
  },
);

Then(
  'dal ciclo successivo {string} decide con la strategia {string}',
  async ({ dashboard }, name: string, strategy: string) => {
    expect(configurationOf(fakePlatform.flowNamed(name)).classic_strategy?.name).toBe(strategy);
    await dashboard.openFlow(name);
    await expect(dashboard.page.getByLabel('Tipo di strategia')).toContainText(
      `Classica · ${strategy}`,
    );
  },
);
