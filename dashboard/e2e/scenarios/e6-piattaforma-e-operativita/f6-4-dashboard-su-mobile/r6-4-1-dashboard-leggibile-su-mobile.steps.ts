import { expect, type Locator } from '@playwright/test';

import { paths } from '@/config/paths';
import { TEST_EXCHANGE, fakePlatform, versionsWith } from '@/testing/mocks/platform';
import { fakeTrials } from '@/testing/mocks/trials';

import { colourOf, isRed, isWhite } from '../../../support/colours';
import type { DashboardPages } from '../../../support/dashboard-pages';
import {
  aStoppedFlow,
  measurePages,
  preparePagesWithLongWords,
  signInOnTheFlows,
} from '../../../support/every-page';
import { Given, Then, When, type ScenarioMemory } from '../../../support/fixtures';

// The scenarios name no user: the user is one, signed in on the first page opened.
const USER = 'utente';
// The flow the scenarios open when they name none.
const THE_FLOW = 'prova-btc';
// The least a command or a view needs to be touched with a finger (ADR viste-e-comandi-della-pagina-del-flusso).
const TOUCHABLE_HEIGHT = 44;
// The tabs of the page of the flow; versions and Modifica are in its settings, behind the gear (Bug 560).
const FLOW_VIEWS = ['Panoramica', 'Posizioni chiuse', 'Cicli'];
const HISTORY_FILTERS = ['Flusso', 'Versione', 'Conto', 'Asset', 'Periodo'];

type Box = {
  readonly x: number;
  readonly y: number;
  readonly width: number;
  readonly height: number;
};

const boxOf = async (locator: Locator): Promise<Box> => {
  const box = await locator.boundingBox();
  expect(box).not.toBeNull();
  return box ?? { x: 0, y: 0, width: 0, height: 0 };
};

/** The flow the scenario named, or the flow of the feature: a stopped flow of the user, created when missing. */
const flowOfScenario = (memory: ScenarioMemory, name = memory.flow || THE_FLOW): string => {
  memory.flow = name;
  fakePlatform.ensureUser(USER);
  if (!fakePlatform.flowsOf(USER).some((flow) => flow.name === name)) {
    aStoppedFlow(USER, name);
  }
  return name;
};

/** Opens a page as the user: the first page asks to sign in and brings the user back to it. */
const openSignedIn = async (
  dashboard: DashboardPages,
  memory: ScenarioMemory,
  open: () => Promise<void>,
): Promise<void> => {
  fakePlatform.ensureUser(USER);
  await open();
  if (memory.account !== USER) {
    memory.account = USER;
    await dashboard.signInAs(USER);
  }
};

const openFlowPage = async (
  dashboard: DashboardPages,
  memory: ScenarioMemory,
  name?: string,
): Promise<void> => {
  const flow = flowOfScenario(memory, name);
  await openSignedIn(dashboard, memory, () => dashboard.openFlow(flow));
  await expect(dashboard.flowName()).toHaveText(flow);
};

const filterLabel = (dashboard: DashboardPages, label: string): Locator =>
  dashboard.page
    .getByRole('group', { name: 'Filtri' })
    .locator('label')
    .filter({ hasText: new RegExp(`^${label}$`) });

When("l'utente apre una qualsiasi pagina della dashboard", async ({ dashboard, memory }) => {
  const pages = preparePagesWithLongWords(USER, THE_FLOW);
  memory.account = USER;
  await signInOnTheFlows(dashboard, USER);
  memory.spilledByPage = await measurePages(dashboard, pages);
});

Then('la pagina non scorre in orizzontale', ({ memory }) => {
  expect([...memory.spilledByPage.keys()]).toContain('flow');
  expect(
    Object.fromEntries([...memory.spilledByPage].filter(([, spilled]) => spilled.length > 0)),
  ).toEqual({});
});

Given('il flusso {string} con il modello {string}', ({ memory }, flow: string, model: string) => {
  memory.flow = flow;
  aStoppedFlow(USER, flow, model);
});

When("l'utente apre la pagina del flusso", async ({ dashboard, memory }) => {
  await openFlowPage(dashboard, memory);
});

When("l'utente apre la pagina del flusso {string}", async ({ dashboard, memory }, flow: string) => {
  await openFlowPage(dashboard, memory, flow);
});

Then(
  'il nome del modello resta entro il riquadro ed è leggibile per intero',
  async ({ dashboard, memory }) => {
    const model = fakePlatform.flowNamed(memory.flow).model;
    await dashboard.openConfiguration();
    const value = dashboard.detail('Modello');
    await expect(value).toHaveText(model);
    const frame = await boxOf(dashboard.page.getByRole('region', { name: memory.flow }));
    const box = await boxOf(value);
    expect(box.x).toBeGreaterThanOrEqual(frame.x);
    expect(box.x + box.width).toBeLessThanOrEqual(frame.x + frame.width);
    expect(
      await value.evaluate((element) => element.scrollWidth - element.clientWidth),
    ).toBeLessThanOrEqual(0);
  },
);

Then(
  'posizioni, cicli e versioni compaiono come schede o comandi separati da Modifica',
  async ({ dashboard }) => {
    const views = dashboard.content().getByRole('navigation', { name: 'Dati del flusso' });
    for (const view of FLOW_VIEWS) {
      const link = views.getByRole('link', { name: view, exact: true });
      await expect(link).toBeVisible();
      expect((await boxOf(link)).height).toBeGreaterThanOrEqual(TOUCHABLE_HEIGHT);
    }
    const settings = dashboard.settingsGear();
    await expect(views.getByRole('link', { name: /Modifica/ })).toHaveCount(0);
    await expect(views.getByRole('link', { name: 'Impostazioni del flusso' })).toHaveCount(0);
    await expect(settings).toBeVisible();
    expect((await boxOf(settings)).height).toBeGreaterThanOrEqual(TOUCHABLE_HEIGHT);
  },
);

// Archivia stands in the zone of danger of the settings of the flow, behind the gear (Bug 560).
Then('Avvia risalta come comando principale e Archivia come distruttivo', async ({ dashboard }) => {
  const start = dashboard.flowCommand('Avvia');
  const gear = dashboard.settingsGear();
  expect(isWhite(await colourOf(start, 'backgroundColor'))).toBe(false);
  expect(isWhite(await colourOf(start, 'color'))).toBe(true);
  expect(isWhite(await colourOf(gear, 'backgroundColor'))).toBe(true);
  await gear.click();
  const archive = dashboard.zone('Zona pericolosa').getByRole('button', { name: 'Archivia' });
  const other = dashboard.button('Duplica');
  expect(isRed(await colourOf(archive, 'color'))).toBe(true);
  expect(isRed(await colourOf(other, 'color'))).toBe(false);
});

Then(
  'il titolo è {string} e lo stato viene prima della configurazione',
  async ({ dashboard }, title: string) => {
    await expect(dashboard.pageHeading()).toHaveText(title);
    // The configuration is in the settings, behind the gear that follows the status (Bug 560).
    const status = await boxOf(dashboard.flowStatus());
    const configuration = await boxOf(dashboard.settingsGear());
    await expect(dashboard.page.getByLabel('Configurazione', { exact: true })).toHaveCount(0);
    expect(status.x + status.width).toBeLessThanOrEqual(configuration.x);
  },
);

When("l'utente apre i cicli del flusso {string}", async ({ dashboard, memory }, flow: string) => {
  flowOfScenario(memory, flow);
  await openSignedIn(dashboard, memory, () => dashboard.openCyclesOf(flow));
});

Then('la pagina mostra che sono i cicli di {string}', async ({ dashboard }, flow: string) => {
  // The tab Cicli under the name of the flow, the title of its page (R6.4.3).
  await expect(dashboard.pageHeading()).toHaveText(flow);
  await expect(dashboard.flowTab('Cicli')).toHaveAttribute('aria-current', 'page');
});

When("l'utente apre lo storico", async ({ dashboard, memory }) => {
  flowOfScenario(memory);
  await openSignedIn(dashboard, memory, () => dashboard.openHistory());
  await expect(dashboard.filter('Flusso').locator('option')).not.toHaveCount(1);
});

Then('ogni filtro ha la sua etichetta sopra il proprio campo', async ({ dashboard }) => {
  for (const label of HISTORY_FILTERS) {
    const caption = await boxOf(filterLabel(dashboard, label));
    const field = await boxOf(dashboard.filter(label));
    expect(caption.y + caption.height, label).toBeLessThanOrEqual(field.y);
    expect(Math.abs(caption.x - field.x), label).toBeLessThanOrEqual(1);
  }
});

Given('che il flusso {string} ha una sola versione', ({ memory }, flow: string) => {
  flowOfScenario(memory, flow);
  fakePlatform.changeFlow(flow, { version: 1, versions: versionsWith({}) });
});

When("l'utente apre le versioni della configurazione", async ({ dashboard, memory }) => {
  await openFlowPage(dashboard, memory);
  await dashboard.openConfiguration();
  await expect(dashboard.versions()).toBeVisible();
});

Then('il comando Confronta è disattivato', async ({ dashboard }) => {
  await expect(dashboard.versions().getByRole('listitem')).toHaveCount(1);
  await expect(dashboard.button('Confronta')).toBeDisabled();
});

Given("che l'utente non ha collegato Telegram", () => {
  fakePlatform.ensureUser(USER);
  expect(fakePlatform.linkedChatOf(USER)).toBeUndefined();
});

When('apre la pagina Notifiche', async ({ dashboard, memory }) => {
  await openSignedIn(dashboard, memory, () => dashboard.openNotifications());
});

Then('legge i passi per collegare la chat con il codice', async ({ dashboard }) => {
  const steps = dashboard.page.getByRole('list', { name: 'Come collegare Telegram' });
  await expect(steps.getByRole('listitem')).toHaveText([
    /codice di collegamento/,
    /Invia il codice al bot/,
    /conferma/,
  ]);
});

Then("l'impaginazione su più colonne resta", async ({ dashboard }) => {
  const menu = await boxOf(dashboard.menu());
  const content = await boxOf(dashboard.content());
  expect(menu.x + menu.width).toBeLessThanOrEqual(content.x);
  await dashboard.openConfiguration();
  const label = await boxOf(
    dashboard.page.getByLabel('Configurazione', { exact: true }).locator('dt').first(),
  );
  const value = await boxOf(dashboard.detail('Versione'));
  expect(label.x + label.width).toBeLessThanOrEqual(value.x);
  expect(Math.abs(label.y - value.y)).toBeLessThanOrEqual(1);
});

Given(
  'che il flusso {string} è su un conto della rete di test {string}',
  ({ memory }, flow: string, networkName: string) => {
    // The flow is on an account of the exchange of the test network, which names it (Bug 874).
    expect(fakePlatform.networkOfExchange(TEST_EXCHANGE)).toEqual({
      network: 'test',
      name: networkName,
    });
    flowOfScenario(memory, flow);
  },
);

Then(
  "l'avviso della rete nomina {string} tra virgolette senza ripetere la parola",
  async ({ dashboard }, networkName: string) => {
    const notice = dashboard.page.getByRole('note');
    await expect(notice).toHaveText(
      `Il flusso opererà sulla rete di test "${networkName}", senza denaro reale`,
    );
    await expect(notice).not.toContainText(`test ${networkName}`);
  },
);

When("l'utente apre l'elenco dei suoi flussi", async ({ dashboard, memory }) => {
  flowOfScenario(memory);
  await openSignedIn(dashboard, memory, () => dashboard.open());
  await expect(dashboard.flows().getByRole('listitem')).toHaveCount(1);
});

Then("l'elenco non ha la legenda degli esiti dei cicli recenti", async ({ dashboard }) => {
  await dashboard.waitUntilRead();
  await expect(dashboard.page.getByRole('list', { name: 'Legenda degli esiti' })).toHaveCount(0);
  await expect(dashboard.page.getByRole('list', { name: 'Legenda' })).toHaveCount(0);
});

// Bug 919: a value the platform computes has tens of digits, and a name may have no space to break it.
const LONG_AMOUNT = '123456789012.66769753948285';
const LONG_FLOW_NAME = 'prova-btc-con-un-nome-lunghissimo-senza-spazi-per-andare-a-capo';

When(
  "l'utente apre le pagine della dashboard con importi, nomi e valori lunghi",
  async ({ dashboard, memory }) => {
    const pages = preparePagesWithLongWords(USER, LONG_FLOW_NAME);
    const flow = fakePlatform.flowNamed(LONG_FLOW_NAME);
    fakeTrials.add(USER, flow, { fees: LONG_AMOUNT });
    memory.account = USER;
    await signInOnTheFlows(dashboard, USER);
    const latest = fakeTrials.of(USER)[0];
    memory.spilledByPage = await measurePages(dashboard, {
      ...pages,
      trialWithLongAmounts: paths.trial.getHref(latest?.id ?? ''),
    });
  },
);

Then('nessun testo esce dal suo riquadro', ({ memory }) => {
  expect([...memory.spilledByPage.keys()]).toContain('trialWithLongAmounts');
  expect(
    Object.fromEntries([...memory.spilledByPage].filter(([, spilled]) => spilled.length > 0)),
  ).toEqual({});
});
