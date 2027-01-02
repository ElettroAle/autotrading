import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';

import { FAKE_SYSTEM_PROMPT } from '@/testing/mocks/catalogs';
import { configurationOf, fakePlatform } from '@/testing/mocks/platform';
import { anOpenPosition } from '@/testing/mocks/positions';
import { server } from '@/testing/mocks/server';
import { renderApp } from '@/testing/test-utils';

const EDIT_ALFA = '/flows/flow-alfa/edit';
const TRY = 'Prova sullo storico';
const SAVE = 'Salva le modifiche';
const RESTORE = 'Ripristina predefinito';
const WAIT = 'Tempo di attesa (minuti)';
const START_TIME = 'Orario di partenza';

const field = (label: string) => screen.getByLabelText(label, { exact: true });

/** The panel that holds the system prompt, named by its summary. */
const systemPromptPanel = () => screen.findByRole('group', { name: /^System prompt/ });

const openSystemPrompt = async () => {
  await userEvent.click(await screen.findByText('System prompt', { selector: 'summary *' }));
};

const giveAlfa = () =>
  fakePlatform.addConfiguredFlow('anna', 'alfa', {
    account_id: 'account-principale',
    assets: ['BTC'],
    model: { name: 'openrouter/deepseek-chat', parameters: { temperature: '1' } },
    sources: [
      {
        name: 'indicatori',
        adapters: [{ name: 'Hyperliquid', weight: 2, parameters: { lunghezza_serie: 10 } }],
      },
      { name: 'sentiment', adapters: [{ name: 'alternative.me', weight: 1, parameters: {} }] },
    ],
    risk_limits: {
      max_leverage: 3,
      max_margin_exposure_percent: '10',
      max_value_exposure_percent: null,
      max_total_margin_exposure_percent: null,
      max_total_value_exposure_percent: null,
    },
    allocated_capital: '300',
  });

describe('EditFlow', () => {
  beforeEach(() => {
    fakePlatform.addUser('anna', { hasUserRole: true });
    fakePlatform.giveAccountTo('anna', 'principale', 500);
    fakePlatform.saveProviderKey('anna', 'openrouter', '2026-11-14T09:00:00+00:00');
  });

  it('opens from the settings of the flow, behind the gear of its page, with the configuration in force', async () => {
    giveAlfa();
    const { router } = await renderApp({ account: 'anna', url: '/flows/flow-alfa' });

    await userEvent.click(await screen.findByRole('link', { name: 'Impostazioni del flusso' }));
    await userEvent.click(await screen.findByRole('link', { name: 'Modifica' }));

    expect(router.state.location.pathname).toBe(EDIT_ALFA);
    expect(await screen.findByText('Versione in vigore: 1')).toBeInTheDocument();
    expect(await screen.findByLabelText('Nome')).toHaveValue('alfa');
    expect(field('Nome')).not.toHaveAttribute('readonly');
    // Out of draft the account never changes: it reads, it is not chosen (ADR assegnazione-della-bozza).
    expect(field('Conto')).toHaveValue('principale');
    expect(field('Conto')).toHaveAttribute('readonly');
    expect(
      within(screen.getByRole('list', { name: 'Asset scelti' })).getByRole('listitem'),
    ).toHaveTextContent('BTC');
    expect(screen.getByRole('checkbox', { name: 'indicatori' })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: 'alternative.me' })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: 'CoinMarketCap' })).not.toBeChecked();
    expect(field('Peso di sentiment · alternative.me')).toHaveValue(1);
    expect(await screen.findByLabelText('lunghezza serie di indicatori · Hyperliquid')).toHaveValue(
      10,
    );
    expect(field('temperatura')).toHaveValue('1');
    expect(field('Capitale allocato')).toHaveValue('300');
  });

  it('names by its identifier the account of a flow that the accounts no longer list', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', {});
    fakePlatform.changeFlow('alfa', { accountId: 'account-rimosso' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    expect(await screen.findByLabelText('Conto')).toHaveValue('account-rimosso');
  });

  it('keeps the model of the flow chosen when its provider has no key, as the current choice', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', {
      account_id: 'account-principale',
      model: { name: 'anthropic/claude-sonnet', parameters: {} },
    });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const models = await screen.findByLabelText('Modello');
    expect(models).toHaveValue('anthropic/claude-sonnet');
    const missing = within(models).getByRole('group', { name: 'anthropic · chiave mancante' });
    expect(within(missing).getByRole('option', { name: 'anthropic/claude-sonnet' })).toBeEnabled();
    expect(within(models).getByRole('option', { name: 'openai/gpt-4o' })).toBeDisabled();
  });

  it('saves a change as the next version, sending only what changed', async () => {
    giveAlfa();
    const sent: unknown[] = [];
    server.events.on('request:start', ({ request }) => {
      if (request.method === 'PATCH') {
        void request
          .clone()
          .json()
          .then((body) => sent.push(body));
      }
    });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const weight = await screen.findByLabelText('Peso di sentiment · alternative.me');
    await userEvent.clear(weight);
    await userEvent.type(weight, '3');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(await screen.findByText('Versione in vigore: 2')).toBeInTheDocument();
    expect(sent).toEqual([
      {
        sources: [
          {
            name: 'indicatori',
            adapters: [{ name: 'Hyperliquid', weight: 2, parameters: { lunghezza_serie: 10 } }],
          },
          { name: 'sentiment', adapters: [{ name: 'alternative.me', weight: 3, parameters: {} }] },
        ],
      },
    ]);
    server.events.removeAllListeners();
  });

  // R7.2.4, ADR universo-automatico-degli-asset-per-volume.
  it('opens a flow on the universe with its parameters, changes them and turns it back into the list', async () => {
    giveAlfa();
    fakePlatform.changeFlow('alfa', {
      assets: ['BTC', 'ETH'],
      assetUniverse: { size: 34, volume_days: 30, minimum_age_days: 90 },
    });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    expect(await screen.findByLabelText('Scelta degli asset')).toHaveDisplayValue(
      'Universo automatico',
    );
    expect(field('Numero di asset')).toHaveValue('34');
    await userEvent.clear(field('Età minima (giorni)'));
    await userEvent.type(field('Età minima (giorni)'), '30');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).asset_universe).toEqual({
      size: 34,
      volume_days: 30,
      minimum_age_days: 30,
    });

    await userEvent.selectOptions(field('Scelta degli asset'), 'Lista');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 3'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa'))).toMatchObject({
      asset_universe: null,
      assets: ['BTC', 'ETH'],
    });
  });

  // ADR pannello-del-system-prompt-chiuso: the system prompt waits in a closed panel, opened to change it.
  it('keeps the system prompt in a closed panel that says the flow follows the default', async () => {
    giveAlfa();
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const panel = await systemPromptPanel();
    expect(panel).not.toHaveAttribute('open');
    expect(within(panel).getByText('System prompt', { selector: 'summary *' })).toBeVisible();
    expect(within(panel).getByText('predefinito')).toBeVisible();
    expect(screen.getByLabelText('System prompt')).not.toBeVisible();
  });

  it('says in the closed panel that the flow follows a system prompt of its own', async () => {
    giveAlfa();
    fakePlatform.flowNamed('alfa').systemPrompt = 'Leva {max_leverage}';
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const panel = await systemPromptPanel();
    expect(panel).not.toHaveAttribute('open');
    expect(within(panel).getByText('personalizzato')).toBeVisible();
    expect(within(panel).queryByText('predefinito')).not.toBeInTheDocument();
  });

  it('shows, once opened, the default system prompt with the placeholders the API declares', async () => {
    giveAlfa();
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    await openSystemPrompt();

    const prompt = screen.getByLabelText('System prompt');
    expect(prompt).toBeVisible();
    expect(prompt).toHaveValue(FAKE_SYSTEM_PROMPT.system_prompt);
    expect(screen.getByText('predefinito')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: RESTORE })).not.toBeInTheDocument();
    for (const placeholder of FAKE_SYSTEM_PROMPT.system_prompt_placeholders) {
      expect(screen.getByText(`{${placeholder.name}}`)).toBeVisible();
      expect(screen.getByText(placeholder.description)).toBeVisible();
    }
  });

  it('saves the system prompt the user writes, then goes back to the default', async () => {
    giveAlfa();
    const sent: unknown[] = [];
    server.events.on('request:start', ({ request }) => {
      if (request.method === 'PATCH') {
        void request
          .clone()
          .json()
          .then((body) => sent.push(body));
      }
    });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    await openSystemPrompt();
    const prompt = screen.getByLabelText('System prompt');
    await userEvent.clear(prompt);
    await userEvent.type(prompt, 'Leva {{max_leverage}');
    expect(screen.getByText('personalizzato')).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: SAVE }));
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(screen.queryByText('predefinito')).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: RESTORE }));
    expect(screen.getByLabelText('System prompt')).toHaveValue(FAKE_SYSTEM_PROMPT.system_prompt);
    expect(screen.getByText('predefinito')).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 3'),
    );
    expect(sent).toEqual([{ system_prompt: 'Leva {max_leverage}' }, { system_prompt: null }]);
    server.events.removeAllListeners();
  });

  it('opens the panel of the system prompt by itself to show why the system prompt is refused', async () => {
    giveAlfa();
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    await openSystemPrompt();
    const prompt = screen.getByLabelText('System prompt');
    await userEvent.clear(prompt);
    await userEvent.type(prompt, 'Leva al massimo {{leverage}');
    await userEvent.click(screen.getByText('System prompt', { selector: 'summary *' }));
    expect(prompt).not.toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(prompt).toHaveAccessibleDescription(
        expect.stringContaining('il segnaposto "leverage" non esiste'),
      ),
    );
    expect(await systemPromptPanel()).toHaveAttribute('open');
    expect(prompt).toBeVisible();
    expect(fakePlatform.flowNamed('alfa').systemPrompt).toBeNull();
  });

  it('keeps the panel of the system prompt open while the user corrects the refused text', async () => {
    giveAlfa();
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    await openSystemPrompt();
    const prompt = screen.getByLabelText('System prompt');
    await userEvent.clear(prompt);
    await userEvent.type(prompt, 'Leva al massimo {{leverage}');
    await userEvent.click(screen.getByText('System prompt', { selector: 'summary *' }));
    await userEvent.click(screen.getByRole('button', { name: SAVE }));
    await waitFor(() => expect(prompt).toHaveAttribute('aria-invalid', 'true'));
    await userEvent.clear(prompt);
    await userEvent.type(prompt, 'Leva al massimo {{max_leverage}');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(await systemPromptPanel()).toHaveAttribute('open');
  });

  it('changes the capital through its own request, as one more version', async () => {
    giveAlfa();
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const capital = await screen.findByLabelText('Capitale allocato');
    await userEvent.clear(capital);
    await userEvent.type(capital, '400');
    await userEvent.type(field('Istruzioni'), 'audace');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 3'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa'))).toMatchObject({
      instructions: 'audace',
      allocated_capital: '400',
      version: 3,
    });
  });

  it('changes the stop loss and take profit defaults as new versions, and removes the take profit', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const stopLoss = await screen.findByLabelText('Stop loss predefinito (%)');
    expect(stopLoss).toHaveValue('5');
    await userEvent.clear(stopLoss);
    await userEvent.type(stopLoss, '3,5');
    await userEvent.type(field('Take profit predefinito (%)'), '8');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa'))).toMatchObject({
      default_stop_loss_percent: '3.5',
      default_take_profit_percent: '8',
    });
    await userEvent.clear(field('Take profit predefinito (%)'));
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 3'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa'))).toMatchObject({
      default_stop_loss_percent: '3.5',
      default_take_profit_percent: null,
    });
  });

  it('sets the minimum confidence as a new version, refuses one out of range and removes it', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const minimum = await screen.findByLabelText('Confidenza minima (0-100)');
    expect(minimum).toHaveValue('');
    await userEvent.type(minimum, '60');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).minimum_confidence).toBe(60);
    await userEvent.clear(field('Confidenza minima (0-100)'));
    await userEvent.type(field('Confidenza minima (0-100)'), '101');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(field('Confidenza minima (0-100)')).toHaveAccessibleDescription(
        'la confidenza minima va da 0 a 100',
      ),
    );
    await userEvent.clear(field('Confidenza minima (0-100)'));
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 3'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).minimum_confidence).toBeNull();
  });

  // R5.5.1, ADR stop-che-segue-il-prezzo-nella-dashboard.
  it('places the stop that follows the price right after the default protections, with what each part admits', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const risk = await screen.findByRole('group', { name: 'Rischio' });
    const labels = within(risk)
      .getAllByRole('textbox')
      .map((control) => control.getAttribute('id'));
    const takeProfit = labels.indexOf('flow-default-take-profit');
    expect(labels.slice(takeProfit + 1, takeProfit + 4)).toEqual([
      'flow-trailing-distance',
      'flow-trailing-activation',
      'flow-trailing-breakeven',
    ]);
    expect(field('Distanza dello stop che segue (%)')).toHaveValue('');
    expect(field('Distanza dello stop che segue (%)')).toHaveAccessibleDescription(
      'da 0,1 a 50, dal miglior prezzo raggiunto; vuota: lo stop non segue il prezzo',
    );
    expect(field('Attivazione (%)')).toHaveAccessibleDescription(
      "maggiore di 0, solo con la distanza; vuota: lo stop segue dall'apertura",
    );
    expect(field('Pareggio (%)')).toHaveAccessibleDescription(
      "maggiore di 0; raggiunta, lo stop va al prezzo d'ingresso",
    );
    const maxProfit = within(risk).getByRole('checkbox', {
      name: "Massimo profitto raggiunto nel contesto dell'agente",
    });
    expect(maxProfit).not.toBeChecked();
    expect(maxProfit).toHaveAccessibleDescription('ha effetto solo con la distanza o il pareggio');
  });

  it('sets the stop that follows the price as a new version, with the reason of a refusal under its part', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    await userEvent.type(await screen.findByLabelText('Attivazione (%)'), '3');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(field('Attivazione (%)')).toHaveAccessibleDescription(
        "maggiore di 0, solo con la distanza; vuota: lo stop segue dall'apertura l'attivazione richiede la distanza dello stop che segue",
      ),
    );
    await userEvent.type(field('Distanza dello stop che segue (%)'), '2');
    await userEvent.type(field('Pareggio (%)'), '1,5');
    await userEvent.click(
      screen.getByRole('checkbox', { name: "Massimo profitto raggiunto nel contesto dell'agente" }),
    );
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).trailing_stop).toEqual({
      distance_percent: '2',
      activation_percent: '3',
      breakeven_percent: '1.5',
      max_profit_in_context: true,
    });
  });

  // R5.5.2, ADR blocco-delle-riaperture-nella-dashboard.
  it('places the block of the reopenings right after the resume of the openings, with what each part admits', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const risk = await screen.findByRole('group', { name: 'Rischio' });
    const ids = (role: 'textbox' | 'combobox') =>
      within(risk)
        .getAllByRole(role)
        .map((control) => control.getAttribute('id'));
    const numbers = ids('textbox');
    const drawdown = numbers.indexOf('flow-max-drawdown');
    expect(numbers.slice(drawdown + 1, drawdown + 5)).toEqual([
      'flow-loss-limit-losses',
      'flow-loss-limit-window',
      'flow-loss-limit-block',
      'flow-default-stop-loss',
    ]);
    const choices = ids('combobox');
    expect(choices.slice(choices.indexOf('flow-openings-resume') + 1)[0]).toBe(
      'flow-loss-limit-scope',
    );
    expect(field('Perdite consecutive massime')).toHaveValue('');
    expect(field('Perdite consecutive massime')).toHaveAccessibleDescription(
      'intero da 1 in su, con finestra e durata; vuote tutte e tre: nessun blocco',
    );
    expect(field('Finestra delle perdite (ore)')).toHaveAccessibleDescription(
      'intero da 1 in su: le chiusure più vecchie non contano',
    );
    expect(field('Durata del blocco (minuti)')).toHaveAccessibleDescription(
      "intero da 1 in su, dall'ultima perdita contata",
    );
    expect(field('Ambito del conteggio')).toHaveValue('asset');
    expect(field('Ambito del conteggio')).toHaveAccessibleDescription(
      'le perdite si contano e si bloccano su ogni asset, o su tutti gli asset del flusso',
    );
  });

  it('sets the block of the reopenings as a new version, with the reason of a refusal under its part', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    await userEvent.type(await screen.findByLabelText('Perdite consecutive massime'), '2');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(field('Perdite consecutive massime')).toHaveAccessibleDescription(
        'intero da 1 in su, con finestra e durata; vuote tutte e tre: nessun blocco perdite consecutive massime, finestra delle perdite e durata del blocco si impostano insieme',
      ),
    );
    await userEvent.type(field('Finestra delle perdite (ore)'), '24');
    await userEvent.type(field('Durata del blocco (minuti)'), '120');
    await userEvent.selectOptions(field('Ambito del conteggio'), 'flusso');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).consecutive_loss_limit).toEqual({
      max_consecutive_losses: 2,
      loss_window_hours: 24,
      block_minutes: 120,
      count_scope: 'flusso',
    });
  });

  // R5.3.4, ADR memoria-del-flusso-dalle-decisioni-operative-precedenti.
  it('turns the memory on with its decisions and days as a new version, refusing them out of range', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const memory = await screen.findByRole('group', { name: 'Memoria' });
    const active = within(memory).getByRole('checkbox', { name: 'Memoria attiva' });
    expect(active).not.toBeChecked();
    expect(field('Decisioni per asset')).toBeDisabled();
    expect(field('Decisioni per asset')).toHaveValue('10');
    expect(field('Giorni')).toBeDisabled();
    await userEvent.click(active);
    expect(field('Decisioni per asset')).toBeEnabled();
    await userEvent.clear(field('Decisioni per asset'));
    await userEvent.type(field('Decisioni per asset'), '51');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(field('Decisioni per asset')).toHaveAccessibleDescription(
        'le decisioni della memoria vanno da 1 a 50',
      ),
    );
    await userEvent.clear(field('Decisioni per asset'));
    await userEvent.type(field('Decisioni per asset'), '5');
    await userEvent.clear(field('Giorni'));
    await userEvent.type(field('Giorni'), '14');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).memory).toEqual({
      active: true,
      decisions: 5,
      days: 14,
      text_length: 160,
      all_decisions: false,
      summary: false,
      other_assets: false,
    });
  });

  // R5.3.5, ADR memoria-del-flusso-con-motivo-lunghezza-e-scelta-delle-decisioni.
  it('sets the length of the motive, whole or positive, and every decision in the memory as a new version', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const memory = await screen.findByRole('group', { name: 'Memoria' });
    const unlimited = within(memory).getByRole('checkbox', { name: 'Lunghezza illimitata' });
    const everyDecision = within(memory).getByRole('checkbox', { name: 'Tutte le decisioni' });
    expect(field('Lunghezza del motivo')).toHaveValue('160');
    expect(field('Lunghezza del motivo')).toHaveAccessibleDescription(
      'caratteri del motivo di ogni decisione ricordata',
    );
    expect(everyDecision).toHaveAccessibleDescription(
      'spenta: solo aperture, chiusure e inversioni; accesa: anche aggiornamenti e decisioni di mantenere',
    );
    expect(field('Lunghezza del motivo')).toBeDisabled();
    expect(unlimited).toBeDisabled();
    expect(everyDecision).toBeDisabled();
    await userEvent.click(within(memory).getByRole('checkbox', { name: 'Memoria attiva' }));
    await userEvent.clear(field('Lunghezza del motivo'));
    await userEvent.type(field('Lunghezza del motivo'), '0');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(field('Lunghezza del motivo')).toHaveAccessibleDescription(
        'caratteri del motivo di ogni decisione ricordata la lunghezza del motivo della memoria è un intero positivo',
      ),
    );
    await userEvent.click(unlimited);
    expect(field('Lunghezza del motivo')).toBeDisabled();
    await userEvent.click(everyDecision);
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).memory).toEqual({
      active: true,
      decisions: 10,
      days: 30,
      text_length: null,
      all_decisions: true,
      summary: false,
      other_assets: false,
    });
  });

  // R5.3.7, ADR opzioni-della-memoria-nella-dashboard.
  it('switches on the summary and the other assets of the memory, each with its help, as a new version', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const memory = await screen.findByRole('group', { name: 'Memoria' });
    const summary = within(memory).getByRole('checkbox', {
      name: 'Riepilogo per asset e direzione',
    });
    const otherAssets = within(memory).getByRole('checkbox', { name: 'Altri asset del flusso' });
    expect(summary).toHaveAccessibleDescription(
      'in testa alla memoria di ogni asset, una riga per direzione con le posizioni chiuse nei giorni della memoria',
    );
    expect(otherAssets).toHaveAccessibleDescription(
      'nella memoria di ogni asset, le righe di riepilogo degli altri asset del flusso, senza le loro decisioni',
    );
    expect(summary).toBeDisabled();
    expect(otherAssets).toBeDisabled();
    await userEvent.click(within(memory).getByRole('checkbox', { name: 'Memoria attiva' }));
    await userEvent.click(summary);
    await userEvent.click(otherAssets);
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).memory).toMatchObject({
      active: true,
      summary: true,
      other_assets: true,
    });
  });

  it('removes an exposure limit the user empties, and refuses emptying both', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', {
      account_id: 'account-principale',
      risk_limits: {
        max_leverage: 3,
        max_margin_exposure_percent: '20',
        max_value_exposure_percent: '40',
        max_total_margin_exposure_percent: null,
        max_total_value_exposure_percent: null,
      },
    });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    await userEvent.clear(await screen.findByLabelText('Esposizione massima del valore (%)'));
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).risk_limits).toEqual({
      max_leverage: 3,
      max_margin_exposure_percent: '20',
      max_value_exposure_percent: null,
      max_total_margin_exposure_percent: null,
      max_total_value_exposure_percent: null,
    });
    await userEvent.clear(field('Esposizione massima del margine (%)'));
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(field('Esposizione massima del margine (%)')).toHaveAccessibleDescription(
        'almeno un limite di esposizione è obbligatorio',
      ),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).version).toBe(2);
  });

  // ADR esposizione-complessiva-nel-controllo-del-rischio: the overall limits beside the limits per operation.
  it('changes and removes an overall exposure limit, as a new version', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', {
      account_id: 'account-principale',
      risk_limits: {
        max_leverage: 3,
        max_margin_exposure_percent: '10',
        max_value_exposure_percent: null,
        max_total_margin_exposure_percent: '30',
        max_total_value_exposure_percent: null,
      },
    });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const totalMargin = await screen.findByLabelText(
      'Esposizione complessiva massima del margine (%)',
    );
    expect(totalMargin).toHaveValue('30');
    await userEvent.clear(totalMargin);
    await userEvent.type(field('Esposizione complessiva massima del valore (%)'), '150,5');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).risk_limits).toMatchObject({
      max_total_margin_exposure_percent: null,
      max_total_value_exposure_percent: '150.5',
    });
  });

  it('renames the flow without a new version (ADR nome-del-flusso-modificabile)', async () => {
    giveAlfa();
    const sent: unknown[] = [];
    server.events.on('request:start', ({ request }) => {
      if (request.method === 'PATCH') {
        void request
          .clone()
          .json()
          .then((body) => sent.push(body));
      }
    });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const name = await screen.findByLabelText('Nome');
    await userEvent.clear(name);
    await userEvent.type(name, 'gamma');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate'));
    expect(await screen.findByRole('heading', { level: 2, name: 'gamma' })).toBeInTheDocument();
    expect(screen.getByText('Versione in vigore: 1')).toBeInTheDocument();
    expect(sent).toEqual([{ name: 'gamma' }]);
    server.events.removeAllListeners();
  });

  it('shows beside the name that another flow has it', async () => {
    giveAlfa();
    fakePlatform.addConfiguredFlow('anna', 'beta', { account_id: 'account-principale' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const name = await screen.findByLabelText('Nome');
    await userEvent.clear(name);
    await userEvent.type(name, 'beta');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(field('Nome')).toHaveAccessibleDescription('nome già usato da un altro flusso'),
    );
  });

  it('preselects the account of a copy and saves account, capital and assets of the draft with the configuration', async () => {
    giveAlfa();
    fakePlatform.giveAccountTo('anna', 'secondario', 1000);
    fakePlatform.duplicate(fakePlatform.user('anna'), 'flow-alfa');
    const sent: { method: string; body: unknown }[] = [];
    server.events.on('request:start', ({ request }) => {
      if (request.method === 'PATCH' || request.method === 'PUT') {
        void request
          .clone()
          .json()
          .then((body) => sent.push({ method: request.method, body }));
      }
    });
    await renderApp({ account: 'anna', url: '/flows/flow-alfa%20(copia)/edit' });

    const account = await screen.findByLabelText('Conto');
    expect(account).toHaveValue('account-principale');
    expect(account).not.toHaveAttribute('readonly');
    await userEvent.selectOptions(account, 'secondario');
    const capital = field('Capitale allocato');
    await userEvent.clear(capital);
    await userEvent.type(capital, '200');
    await userEvent.type(field('Asset'), 'ETH');
    await userEvent.click(
      within(screen.getByRole('list', { name: 'Asset negoziabili' })).getByRole('button', {
        name: 'ETH',
      }),
    );
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(sent).toEqual([
      {
        method: 'PATCH',
        body: { account_id: 'account-secondario', assets: ['ETH'], allocated_capital: '200' },
      },
    ]);
    expect(fakePlatform.flowNamed('alfa (copia)')).toMatchObject({
      accountId: 'account-secondario',
      allocatedCapital: 200,
      assets: ['ETH'],
    });
    server.events.removeAllListeners();
  });

  it('shows beside the capital of a draft that it exceeds the free capital', async () => {
    giveAlfa();
    fakePlatform.duplicate(fakePlatform.user('anna'), 'flow-alfa');
    await renderApp({ account: 'anna', url: '/flows/flow-alfa%20(copia)/edit' });

    const capital = await screen.findByLabelText('Capitale allocato');
    await userEvent.clear(capital);
    await userEvent.type(capital, '900');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(field('Capitale allocato')).toHaveAccessibleDescription(
        'capitale allocato oltre il capitale libero: 200 USDC',
      ),
    );
  });

  it('says there is nothing to save when nothing changed', async () => {
    giveAlfa();
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    await userEvent.click(await screen.findByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Nessuna modifica da salvare'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).version).toBe(1);
  });

  it('shows beside the capital why the new capital is refused', async () => {
    giveAlfa();
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const capital = await screen.findByLabelText('Capitale allocato');
    await userEvent.clear(capital);
    await userEvent.type(capital, '900');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(field('Capitale allocato')).toHaveAccessibleDescription(
        'capitale allocato oltre il capitale disponibile: 500 USDC',
      ),
    );
  });

  // R5.5.5, ADR esposizione-del-conto-nella-dashboard.
  it('turns on the exposure of the other flows of the account beside the options of the memory', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const option = await screen.findByRole('checkbox', {
      name: "Esposizione degli altri flussi del conto nel contesto dell'agente",
    });
    const memory = screen.getByRole('group', { name: 'Memoria' });
    expect(option).not.toBeChecked();
    expect(memory.compareDocumentPosition(option) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(option).toHaveAccessibleDescription(
      "lo stato inviato all'agente riporta il valore long e short delle posizioni degli altri flussi dello stesso conto",
    );
    await userEvent.click(option);
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).account_exposure_for_agent).toBe(true);
  });

  // R5.5.6, ADR costo-di-andata-e-ritorno-nel-contesto-dell-agente.
  it('turns on the fees in the context of the agent beside the exposure of the account', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const option = await screen.findByRole('checkbox', {
      name: "Commissioni nel contesto dell'agente",
    });
    const exposure = screen.getByRole('checkbox', {
      name: "Esposizione degli altri flussi del conto nel contesto dell'agente",
    });
    expect(option).not.toBeChecked();
    expect(
      exposure.compareDocumentPosition(option) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(option).toHaveAccessibleDescription(
      "lo stato inviato all'agente riporta il costo di andata e ritorno: la commissione del conto per un ordine a mercato, contata per l'apertura e per la chiusura",
    );
    await userEvent.click(option);
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).fees_for_agent).toBe(true);
    expect(configurationOf(fakePlatform.flowNamed('alfa')).account_exposure_for_agent).toBe(false);
  });

  // R1.5.7, ADR esecuzione-a-limite-nella-dashboard.
  it('offers the execution after the minimum confidence, the wait only at limit with the default of the API', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const risk = await screen.findByRole('group', { name: 'Rischio' });
    const execution = within(risk).getByLabelText('Esecuzione', { exact: true });
    expect(execution).toHaveValue('market');
    expect(within(execution).getAllByRole('option', { hidden: true })).toHaveLength(3);
    expect(within(execution).getByRole('option', { name: 'A mercato' })).toHaveValue('market');
    expect(within(execution).getByRole('option', { name: 'A limite' })).toHaveValue('limit');
    expect(
      field('Confidenza minima (0-100)').compareDocumentPosition(execution) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(screen.queryByLabelText(WAIT)).not.toBeInTheDocument();

    await userEvent.selectOptions(execution, 'limit');

    expect(field(WAIT)).toHaveValue('15');
    await userEvent.click(screen.getByRole('button', { name: 'Informazioni su Esecuzione' }));
    expect(screen.getByRole('note')).toHaveTextContent(/A mercato o a limite\. Predefinito/);
    await userEvent.click(screen.getByRole('button', { name: `Informazioni su ${WAIT}` }));
    expect(screen.getByRole('note')).toHaveTextContent(/Intero da 1 all'intervallo del ciclo/);
  });

  it('saves the limit with its wait as a new version, and the market again without a wait (R1.5.7)', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    await userEvent.selectOptions(await screen.findByLabelText('Esecuzione'), 'limit');
    await userEvent.clear(field(WAIT));
    await userEvent.type(field(WAIT), '10');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).execution).toEqual({
      mode: 'limit',
      limit_wait_minutes: 10,
      default_limit_wait_minutes: 15,
    });
    await waitFor(() => expect(field(WAIT)).toHaveValue('10'));

    await userEvent.selectOptions(field('Esecuzione'), 'market');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 3'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).execution.limit_wait_minutes).toBeNull();
  });

  it.each([
    ['16', "il tempo di attesa non supera l'intervallo del ciclo: 15 minuti"],
    ['0', 'il tempo di attesa è di almeno 1 minuto'],
  ])(
    'shows why a wait of %s minutes is refused beside its field (R1.5.7)',
    async (wait, reason) => {
      fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
      await renderApp({ account: 'anna', url: EDIT_ALFA });

      await userEvent.selectOptions(await screen.findByLabelText('Esecuzione'), 'limit');
      await userEvent.clear(field(WAIT));
      await userEvent.type(field(WAIT), wait);
      await userEvent.click(screen.getByRole('button', { name: SAVE }));

      await waitFor(() => expect(field(WAIT)).toHaveAccessibleDescription(reason));
      expect(fakePlatform.flowNamed('alfa').version).toBe(1);
    },
  );

  it('takes the default wait of the API for a limit saved with a blank wait (R1.5.7)', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    await userEvent.selectOptions(await screen.findByLabelText('Esecuzione'), 'limit');
    await userEvent.clear(field(WAIT));
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).execution.limit_wait_minutes).toBe(15);
  });

  // R1.1.9, ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca.
  it('offers the start time after the interval, with its info, filled with the one of the flow', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    fakePlatform.changeFlow('alfa', { cycleMinutes: 1440, cycleStartTime: '00:00' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    const startTime = await screen.findByLabelText(START_TIME, { exact: true });
    expect(startTime).toHaveValue('00:00');
    expect(
      field('Intervallo del ciclo in minuti').compareDocumentPosition(startTime) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    await userEvent.click(screen.getByRole('button', { name: `Informazioni su ${START_TIME}` }));
    expect(screen.getByRole('note')).toHaveTextContent(/ore e minuti UTC.*Vuoto: i cicli partono/);
  });

  it('saves the start time as a new version, and takes it away when emptied (R1.1.9)', async () => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    await userEvent.type(await screen.findByLabelText(START_TIME, { exact: true }), '04:00');
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 2'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).cycle_start_time).toBe('04:00');

    await userEvent.clear(field(START_TIME));
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Modifiche salvate: versione 3'),
    );
    expect(configurationOf(fakePlatform.flowNamed('alfa')).cycle_start_time).toBeNull();
  });

  it.each([
    ['00:00', "con un orario di partenza l'intervallo divide 24 ore o ne è un multiplo"],
    ['9.30', 'Inserisci ore e minuti, per esempio 00:00'],
  ])('shows why a start time %s is refused beside its field (R1.1.9)', async (typed, reason) => {
    fakePlatform.addConfiguredFlow('anna', 'alfa', { account_id: 'account-principale' });
    fakePlatform.changeFlow('alfa', { cycleMinutes: 50 });
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    await userEvent.type(await screen.findByLabelText(START_TIME, { exact: true }), typed);
    await userEvent.click(screen.getByRole('button', { name: SAVE }));

    await waitFor(() => expect(field(START_TIME)).toHaveAccessibleDescription(reason));
    expect(fakePlatform.flowNamed('alfa').version).toBe(1);
  });

  it('says a flow outside the tenant of the user does not exist', async () => {
    await renderApp({ account: 'anna', url: '/flows/flow-omega/edit' });

    expect(await screen.findByText('Flusso non trovato.')).toBeInTheDocument();
  });

  it('tells why the flow could not be read', async () => {
    server.use(
      http.get('*/flows', () => HttpResponse.json({ detail: 'errore interno' }, { status: 500 })),
    );
    await renderApp({ account: 'anna', url: EDIT_ALFA });

    expect(await screen.findByRole('alert')).toHaveTextContent('errore interno');
  });

  // R7.1.1: changing how the flow decides asks a confirmation with the positions the new strategy will manage.
  describe('the change of strategy', () => {
    const confirmation = () =>
      screen.findByRole('alertdialog', { name: 'Cambiare come decide il flusso?' });

    const chooseRelativeStrength = async () => {
      await renderApp({ account: 'anna', url: EDIT_ALFA });
      await userEvent.click(await screen.findByRole('radio', { name: 'Forza relativa' }));
      await screen.findByLabelText('Forti');
      await userEvent.click(screen.getByRole('button', { name: SAVE }));
    };

    // Strong and weak of the strategy within the assets of the flow.
    beforeEach(() => {
      giveAlfa();
      fakePlatform.changeFlow('alfa', {
        assets: ['BTC', 'ETH', 'SOL', 'DOGE', 'XRP', 'ADA', 'AVAX', 'LINK', 'DOT', 'LTC'],
      });
    });

    it('lists the open positions and saves the new version once confirmed', async () => {
      fakePlatform.holdPositions('alfa', [anOpenPosition({ asset: 'BTC', stop: '97' })]);
      await chooseRelativeStrength();

      const dialog = await confirmation();
      expect(
        await within(dialog).findByRole('list', { name: 'Posizioni aperte' }),
      ).toHaveTextContent('long su BTC, stop loss a 97');
      expect(configurationOf(fakePlatform.flowNamed('alfa')).version).toBe(1);

      await userEvent.click(within(dialog).getByRole('button', { name: 'Conferma il cambio' }));

      expect(await screen.findByText('Modifiche salvate: versione 2')).toBeInTheDocument();
      expect(configurationOf(fakePlatform.flowNamed('alfa'))).toMatchObject({
        strategy_kind: 'classica',
        classic_strategy: { strategy: 'forza_relativa' },
      });
      expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    });

    it('says the flow holds no position, and changes nothing when cancelled', async () => {
      await chooseRelativeStrength();

      const dialog = await confirmation();
      expect(await within(dialog).findByText('Il flusso non ha posizioni aperte.')).toBeVisible();
      await userEvent.click(within(dialog).getByRole('button', { name: 'Annulla' }));

      expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
      expect(configurationOf(fakePlatform.flowNamed('alfa')).strategy_kind).toBe('discrezionale');
    });

    it('shows in the confirmation why the API refused the change', async () => {
      server.use(
        http.patch('*/flows/:flowId', () =>
          HttpResponse.json({ detail: 'modifica rifiutata' }, { status: 422 }),
        ),
      );
      await chooseRelativeStrength();

      const dialog = await confirmation();
      await userEvent.click(within(dialog).getByRole('button', { name: 'Conferma il cambio' }));

      expect(await within(dialog).findByRole('alert')).toHaveTextContent('modifica rifiutata');
    });

    it('asks nothing when only a parameter of the strategy changes', async () => {
      fakePlatform.changeFlow('alfa', {
        strategyKind: 'classica',
        classicStrategy: {
          strategy: 'forza_relativa',
          name: 'Forza relativa',
          parameters: { forti: '5', deboli: '5', quota: '6', leva: '2' },
          preset: null,
          modified: false,
          summary: '',
          warnings: [],
        },
      });
      await renderApp({ account: 'anna', url: EDIT_ALFA });
      await userEvent.clear(await screen.findByLabelText('Forti'));
      await userEvent.type(screen.getByLabelText('Forti'), '4');
      await userEvent.click(screen.getByRole('button', { name: SAVE }));

      expect(await screen.findByText('Modifiche salvate: versione 2')).toBeInTheDocument();
      expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
      expect(
        configurationOf(fakePlatform.flowNamed('alfa')).classic_strategy?.parameters,
      ).toMatchObject({
        forti: '4',
      });
    });
  });

  it('tries the classic strategy as the form holds it, without saving it (R4.2.4)', async () => {
    fakePlatform.addFlow('anna', 'beta', {
      strategyKind: 'classica',
      classicStrategy: {
        strategy: 'forza_relativa',
        name: 'Forza relativa',
        parameters: { forti: '5' },
        preset: null,
        modified: false,
        summary: '',
        warnings: [],
      },
    });
    const { router } = await renderApp({ account: 'anna', url: '/flows/flow-beta/edit' });
    const strong = await screen.findByRole('textbox', { name: /forti/i });

    await userEvent.clear(strong);
    await userEvent.type(strong, '4');
    await userEvent.click(screen.getByRole('button', { name: TRY }));

    await waitFor(() => expect(router.state.location.pathname).toBe('/trials/new'));
    const search = new URLSearchParams(router.state.location.search);
    expect(search.get('flow')).toBe('flow-beta');
    expect(search.get('p.forti')).toBe('4');
    expect(fakePlatform.flowNamed('beta').classicStrategy?.parameters).toEqual({ forti: '5' });
  });

  it('offers no trial to a discretionary flow from its form (R4.2.4)', async () => {
    giveAlfa();
    await renderApp({ account: 'anna', url: EDIT_ALFA });
    await screen.findByRole('button', { name: SAVE });

    expect(screen.queryByRole('button', { name: TRY })).not.toBeInTheDocument();
  });
});
