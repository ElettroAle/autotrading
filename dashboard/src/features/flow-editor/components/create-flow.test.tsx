import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';

import { FAKE_SYSTEM_PROMPT, type FakeSourceParameter } from '@/testing/mocks/catalogs';
import { configurationOf, fakePlatform } from '@/testing/mocks/platform';
import { server } from '@/testing/mocks/server';
import { fakeSourceCredentials } from '@/testing/mocks/source-credentials';
import { renderApp } from '@/testing/test-utils';

const NEW_FLOW = '/flows/new';
// A parameter with choices, as a source may declare one (ADR orizzonti-lunghi-del-forecast).
const HORIZON: FakeSourceParameter = {
  key: 'orizzonte',
  label: 'orizzonte',
  kind: 'number',
  default: 0,
  minimum: 0,
  maximum: 10080,
  choices: [
    { value: 0, label: 'nessuno' },
    { value: 1440, label: '1 giorno' },
    { value: 10080, label: '1 settimana' },
  ],
  maximum_values: null,
  description: 'Orizzonte della previsione. Nessuno, 1 giorno o 1 settimana. Predefinito: nessuno.',
};
const MODEL = 'openrouter/deepseek-chat';

/** The creation of a flow with the kind Discrezionale chosen: the rest of the form follows the choice (R7.1.1). */
const openNewFlow = async () => {
  const view = await renderApp({ account: 'anna', url: NEW_FLOW });
  await userEvent.click(await screen.findByRole('radio', { name: 'Discrezionale' }));
  return view;
};

const field = (label: string) => screen.getByLabelText(label, { exact: true });

/** Chooses an asset as a user does: typing part of its name and picking it among the tradable ones. */
const chooseAsset = async (search: string, asset: string) => {
  await userEvent.type(field('Asset'), search);
  await userEvent.click(
    within(screen.getByRole('list', { name: 'Asset negoziabili' })).getByRole('button', {
      name: asset,
    }),
  );
};

const fillValidFlow = async ({ capital = '300' }: { capital?: string } = {}) => {
  await userEvent.type(await screen.findByLabelText('Nome'), 'alfa');
  await userEvent.selectOptions(field('Conto'), 'principale');
  await chooseAsset('bt', 'BTC');
  await chooseAsset('eth', 'ETH');
  await userEvent.clear(field('Intervallo del ciclo in minuti'));
  await userEvent.type(field('Intervallo del ciclo in minuti'), '30');
  await userEvent.click(screen.getByRole('checkbox', { name: 'indicatori' }));
  await userEvent.type(field('Peso di indicatori · Hyperliquid'), '2');
  await userEvent.type(
    await screen.findByLabelText('lunghezza serie di indicatori · Hyperliquid'),
    '20',
  );
  await userEvent.click(screen.getByRole('checkbox', { name: 'sentiment' }));
  await userEvent.click(screen.getByRole('checkbox', { name: 'alternative.me' }));
  await userEvent.selectOptions(field('Modello'), MODEL);
  await userEvent.type(field('temperatura'), '0,5');
  await userEvent.selectOptions(field('livello di ragionamento'), 'high');
  await userEvent.type(field('Istruzioni'), 'prudente');
  await userEvent.type(field('Leva massima'), '3');
  await userEvent.type(field('Esposizione massima del margine (%)'), '10');
  await userEvent.type(field('Capitale allocato'), capital);
};

describe('CreateFlow', () => {
  beforeEach(() => {
    fakePlatform.addUser('anna', { hasUserRole: true });
    fakePlatform.giveAccountTo('anna', 'principale', 500);
    fakePlatform.saveProviderKey('anna', 'openrouter', '2026-11-14T09:00:00+00:00');
  });

  it('opens from the list of the flows', async () => {
    const { router } = await renderApp({ account: 'anna' });

    await userEvent.click(await screen.findByRole('link', { name: 'Nuovo flusso' }));

    expect(router.state.location.pathname).toBe(NEW_FLOW);
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Nuovo flusso');
  });

  // ADR pannello-del-system-prompt-chiuso: a new flow follows the default, in a closed panel.
  it('keeps the system prompt of a new flow in a closed panel that says it follows the default', async () => {
    await openNewFlow();

    const summary = await screen.findByText('System prompt', { selector: 'summary *' });
    const panel = screen.getByRole('group', { name: /^System prompt/ });
    expect(panel).not.toHaveAttribute('open');
    expect(within(panel).getByText('predefinito')).toBeVisible();
    expect(screen.getByLabelText('System prompt')).not.toBeVisible();

    await userEvent.click(summary);

    expect(screen.getByLabelText('System prompt')).toHaveValue(FAKE_SYSTEM_PROMPT.system_prompt);
  });

  it('offers the choices of the catalogs of the API', async () => {
    await openNewFlow();

    const models = within(await screen.findByLabelText('Modello'));
    expect(models.getByRole('option', { name: MODEL })).toBeInTheDocument();
    expect(models.getByRole('option', { name: 'openai/gpt-4o' })).toBeInTheDocument();
    const sources = within(screen.getByRole('group', { name: 'Fonti' }));
    expect(sources.getAllByRole('checkbox').map((source) => source.getAttribute('id'))).toEqual([
      'flow-source-indicatori',
      'flow-source-forecast',
      'flow-source-sentiment',
      'flow-source-notizie',
    ]);
    expect(screen.getByRole('checkbox', { name: 'notizie' })).toHaveAccessibleDescription(
      'Le notizie recenti sugli asset del flusso.',
    );
  });

  it('sends nothing while the API cannot list the assets', async () => {
    server.use(
      http.get('*/assets', () =>
        HttpResponse.json(
          { detail: 'exchange non raggiungibile, riprovare' },
          { status: 503, headers: { 'Content-Type': 'application/problem+json' } },
        ),
      ),
    );
    await openNewFlow();

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Impossibile leggere gli asset negoziabili: exchange non raggiungibile, riprovare',
    );
    expect(field('Asset')).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Crea il flusso' })).toBeDisabled();
  });

  it('groups the models by provider, naming whether the key of each provider is registered', async () => {
    await openNewFlow();

    const models = within(await screen.findByLabelText('Modello'));
    const groups = models.getAllByRole('group').map((group) => ({
      label: group.getAttribute('label'),
      models: within(group)
        .getAllByRole('option')
        .map((option) => option.textContent),
    }));
    expect(groups).toEqual([
      {
        label: 'openrouter · chiave registrata',
        models: [
          MODEL,
          'openrouter/nvidia/llama-3.1-nemotron-ultra-253b-v1-instruct-extended-reasoning-preview',
        ],
      },
      { label: 'openai · chiave mancante', models: ['openai/gpt-4o'] },
      { label: 'anthropic · chiave mancante', models: ['anthropic/claude-sonnet'] },
    ]);
  });

  it('shows but does not let choose a model whose provider misses the key, pointing to the keys', async () => {
    await openNewFlow();

    const models = within(await screen.findByLabelText('Modello'));
    expect(models.getByRole('option', { name: 'anthropic/claude-sonnet' })).toBeDisabled();
    expect(models.getByRole('option', { name: MODEL })).toBeEnabled();
    expect(screen.getByRole('link', { name: 'Chiavi dei fornitori IA' })).toHaveAttribute(
      'href',
      '/provider-keys',
    );
  });

  it('points to the keys only while a provider misses its key', async () => {
    fakePlatform.saveProviderKey('anna', 'openai', '2026-11-14T09:00:00+00:00');
    fakePlatform.saveProviderKey('anna', 'anthropic', '2026-11-14T09:00:00+00:00');
    await openNewFlow();

    const models = within(await screen.findByLabelText('Modello'));
    expect(models.getByRole('option', { name: 'anthropic/claude-sonnet' })).toBeEnabled();
    expect(screen.queryByRole('link', { name: 'Chiavi dei fornitori IA' })).toBeNull();
  });

  it('builds the parameters of the chosen model from the catalog, starting again for a new model', async () => {
    fakePlatform.saveProviderKey('anna', 'openai', '2026-11-14T09:00:00+00:00');
    await openNewFlow();

    await userEvent.selectOptions(await screen.findByLabelText('Modello'), MODEL);
    expect(field('limite di lunghezza della risposta')).toHaveAttribute('placeholder', '4096');
    await userEvent.type(field('temperatura'), '0.3');
    await userEvent.selectOptions(field('Modello'), 'openai/gpt-4o');

    expect(screen.queryByLabelText('livello di ragionamento')).toBeNull();
    expect(field('temperatura')).toHaveValue('');
  });

  it('creates the flow with the configuration filled, and shows it among the flows', async () => {
    const { router } = await openNewFlow();

    await fillValidFlow();
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    await waitFor(() => expect(router.state.location.pathname).toBe('/'));
    expect(configurationOf(fakePlatform.flowNamed('alfa'))).toEqual({
      account_id: 'account-principale',
      version: 1,
      strategy_kind: 'discrezionale',
      classic_strategy: null,
      assets: ['BTC', 'ETH'],
      cycle_minutes: 30,
      model: {
        name: MODEL,
        parameters: { temperature: '0.5', max_tokens: '4096', reasoning_effort: 'high' },
      },
      sources: [
        {
          name: 'indicatori',
          adapters: [
            {
              name: 'Hyperliquid',
              weight: 2,
              parameters: {
                lunghezza_serie: 20,
                medie_periodi: [20, 50],
                rsi_periodi: [7, 14],
                tendenza_giorni: [],
                estremi_ore: [],
                variazione_ore: [],
                serie_chiusure: 0,
              },
            },
          ],
        },
        { name: 'sentiment', adapters: [{ name: 'alternative.me', weight: 5, parameters: {} }] },
      ],
      instructions: 'prudente',
      risk_limits: {
        max_leverage: 3,
        max_margin_exposure_percent: '10',
        max_value_exposure_percent: null,
        max_total_margin_exposure_percent: null,
        max_total_value_exposure_percent: null,
      },
      default_stop_loss_percent: '5',
      default_take_profit_percent: null,
      minimum_confidence: null,
      allocated_capital: '300',
      bring_to_minimum: false,
      partial_close: false,
      system_prompt: FAKE_SYSTEM_PROMPT.system_prompt,
      system_prompt_is_default: true,
      system_prompt_placeholders: FAKE_SYSTEM_PROMPT.system_prompt_placeholders,
      max_consecutive_failures: null,
      max_daily_loss_percent: null,
      max_drawdown_percent: null,
      openings_resume: 'manual',
      // Left untouched, the memory stays off with the defaults of the platform (R5.3.4).
      memory: {
        active: false,
        decisions: 10,
        days: 30,
        text_length: 160,
        all_decisions: false,
        summary: false,
        other_assets: false,
      },
      // Left untouched, the stop does not follow the price: the flow behaves as before (R5.5.1).
      trailing_stop: {
        distance_percent: null,
        activation_percent: null,
        breakeven_percent: null,
        max_profit_in_context: false,
      },
      // Left untouched, no reopening is ever blocked: the flow behaves as before (R5.5.2).
      consecutive_loss_limit: null,
      // Left untouched, the agent sees the flow alone: the flow behaves as before (R5.5.5).
      account_exposure_for_agent: false,
      // Left untouched, the agent does not see the cost of a position: the flow behaves as before (R5.5.6).
      fees_for_agent: false,
      // Left untouched, every order goes at market: the flow behaves as before (R1.5.6).
      execution: { mode: 'market', limit_wait_minutes: null, default_limit_wait_minutes: 30 },
      // Left untouched, the cycles start from the start of the flow: the flow behaves as before (R1.1.9).
      cycle_start_time: null,
      // Left untouched, the flow trades the list chosen: the flow behaves as before (R7.2.4).
      asset_universe: null,
    });
    const row = within(await screen.findByRole('list', { name: 'Flussi' })).getByRole('listitem');
    expect(row).toHaveTextContent('alfa');
    expect(row).toHaveTextContent('fermo');
  });

  // R7.2.4, ADR universo-automatico-degli-asset-per-volume.
  it('creates a flow on the automatic universe after showing its list of today with place, volume and age', async () => {
    await openNewFlow();

    await fillValidFlow();
    await userEvent.selectOptions(field('Scelta degli asset'), 'Universo automatico');
    expect(screen.queryByLabelText('Asset', { exact: true })).not.toBeInTheDocument();
    await userEvent.type(field('Numero di asset'), '3');
    await userEvent.click(screen.getByRole('button', { name: 'Mostra la lista di oggi' }));

    const list = await screen.findByRole('table', { name: 'Lista di oggi' });
    const rows = within(list).getAllByRole('row');
    expect(rows.map((row) => row.textContent)).toEqual([
      'PostoAssetVolumeEtà (giorni)',
      'Posto1AssetA01Volume30.000.000Età (giorni)366',
      'Posto2AssetA02Volume29.700.000Età (giorni)366',
      'Posto3AssetA03Volume29.400.000Età (giorni)366',
    ]);
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    await screen.findByRole('list', { name: 'Flussi' });
    const created = configurationOf(fakePlatform.flowNamed('alfa'));
    expect(created.asset_universe).toEqual({ size: 3, volume_days: 30, minimum_age_days: 90 });
    expect(created.assets).toEqual([]);
  });

  it('refuses beside its field a number of assets out of range', async () => {
    await openNewFlow();

    await fillValidFlow();
    await userEvent.selectOptions(field('Scelta degli asset'), 'Universo automatico');
    await userEvent.type(field('Numero di asset'), '150');
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    await waitFor(() =>
      expect(field('Numero di asset')).toHaveAccessibleDescription('numero di asset da 1 a 100'),
    );
    expect(fakePlatform.flowsOf('anna')).toEqual([]);
  });

  it('shows why the list of today could not be read', async () => {
    await openNewFlow();

    await fillValidFlow();
    await userEvent.selectOptions(field('Scelta degli asset'), 'Universo automatico');
    await userEvent.type(field('Giorni di volume'), '5');
    await userEvent.click(screen.getByRole('button', { name: 'Mostra la lista di oggi' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Impossibile leggere i dati: giorni di volume da 7 a 90',
    );
  });

  it('shows the reason of a refusal beside the field it concerns and creates nothing', async () => {
    await openNewFlow();

    await fillValidFlow({ capital: '600' });
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    await waitFor(() =>
      expect(field('Capitale allocato')).toHaveAccessibleDescription(
        'capitale allocato oltre il capitale libero: 500 USDC',
      ),
    );
    expect(field('Capitale allocato')).toHaveAttribute('aria-invalid', 'true');
    expect(fakePlatform.flowsOf('anna')).toEqual([]);
  });

  it('saves the maximum of consecutive failed cycles, refusing it beside its field out of range', async () => {
    await openNewFlow();

    await fillValidFlow();
    await userEvent.type(field('Massimo di cicli falliti consecutivi'), '101');
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    await waitFor(() =>
      expect(field('Massimo di cicli falliti consecutivi')).toHaveAccessibleDescription(
        'il massimo di cicli falliti consecutivi va da 1 a 100',
      ),
    );
    expect(fakePlatform.flowsOf('anna')).toEqual([]);

    await userEvent.clear(field('Massimo di cicli falliti consecutivi'));
    await userEvent.type(field('Massimo di cicli falliti consecutivi'), '3');
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    await waitFor(() =>
      expect(configurationOf(fakePlatform.flowNamed('alfa')).max_consecutive_failures).toBe(3),
    );
  });

  // ADR perdita-massima-nella-dashboard: the maximum losses and the resume among the risk limits, the range as the API's.
  it('saves the maximum losses and the resume, refusing a loss out of range beside its field', async () => {
    await openNewFlow();

    await fillValidFlow();
    await userEvent.type(field('Perdita giornaliera massima (%)'), '101');
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    expect(await screen.findByText('la perdita massima va da 0,1 a 100')).toBeInTheDocument();
    expect(field('Perdita giornaliera massima (%)')).toHaveAttribute('aria-invalid', 'true');
    expect(fakePlatform.flowsOf('anna')).toEqual([]);

    await userEvent.clear(field('Perdita giornaliera massima (%)'));
    await userEvent.type(field('Perdita giornaliera massima (%)'), '5');
    await userEvent.type(field('Perdita massima dal picco (%)'), '12,5');
    await userEvent.selectOptions(field('Ripresa delle aperture'), 'il giorno dopo');
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    await waitFor(() =>
      expect(configurationOf(fakePlatform.flowNamed('alfa'))).toMatchObject({
        max_daily_loss_percent: '5',
        max_drawdown_percent: '12.5',
        openings_resume: 'next_day',
      }),
    );
  });

  // ADR esposizione-complessiva-nel-controllo-del-rischio: the overall limits beside the limits per operation.
  it('saves the overall exposure limits, refusing one out of range beside its field', async () => {
    await openNewFlow();

    await fillValidFlow();
    await userEvent.type(field('Esposizione complessiva massima del margine (%)'), '1001');
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    await waitFor(() =>
      expect(field('Esposizione complessiva massima del margine (%)')).toHaveAccessibleDescription(
        "l'esposizione complessiva massima va da 0,1 a 1000",
      ),
    );
    expect(fakePlatform.flowsOf('anna')).toEqual([]);

    await userEvent.clear(field('Esposizione complessiva massima del margine (%)'));
    await userEvent.type(field('Esposizione complessiva massima del margine (%)'), '30');
    await userEvent.type(field('Esposizione complessiva massima del valore (%)'), '0,5');
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    await waitFor(() =>
      expect(configurationOf(fakePlatform.flowNamed('alfa')).risk_limits).toMatchObject({
        max_total_margin_exposure_percent: '30',
        max_total_value_exposure_percent: '0.5',
      }),
    );
  });

  it('shows beside its field a value the API cannot read', async () => {
    await openNewFlow();

    await fillValidFlow();
    await userEvent.clear(field('Capitale allocato'));
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    expect(
      await screen.findByText('Field required', { selector: '#flow-allocated-capital-error' }),
    ).toBeInTheDocument();
  });

  it('shows the refusals of sources and model parameters beside their group', async () => {
    server.use(
      http.post('*/flows', () =>
        HttpResponse.json(
          { detail: 'fonte ripetuta: indicatori', field: 'sources' },
          { status: 422 },
        ),
      ),
    );
    await openNewFlow();

    await fillValidFlow();
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    expect(await screen.findByRole('group', { name: 'Fonti' })).toHaveAccessibleDescription(
      'fonte ripetuta: indicatori',
    );
  });

  it('shows the refusal of a parameter of the model beside the parameters', async () => {
    server.use(
      http.post('*/flows', () =>
        HttpResponse.json(
          {
            detail: 'parametro fuori dai valori ammessi: temperatura',
            field: 'model_parameters',
          },
          { status: 422 },
        ),
      ),
    );
    await openNewFlow();

    await fillValidFlow();
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    expect(
      await screen.findByRole('group', { name: 'Parametri del modello' }),
    ).toHaveAccessibleDescription('parametro fuori dai valori ammessi: temperatura');
  });

  it('shows at the head of the form a refusal that names no field', async () => {
    server.use(
      http.post('*/flows', () =>
        HttpResponse.json({ detail: 'conto non trovato' }, { status: 404 }),
      ),
    );
    await openNewFlow();

    await fillValidFlow();
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('conto non trovato');
  });

  it('refuses beside its field a number that is not one, without asking the API', async () => {
    await openNewFlow();

    await fillValidFlow();
    await userEvent.type(field('Leva massima'), 'x');
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    await waitFor(() =>
      expect(field('Leva massima')).toHaveAccessibleDescription('Inserisci un numero'),
    );
    expect(fakePlatform.flowsOf('anna')).toEqual([]);
  });

  it('tells why the catalogs could not be read', async () => {
    server.use(
      http.get('*/models', () =>
        HttpResponse.json({ detail: 'catalogo dei modelli non disponibile' }, { status: 503 }),
      ),
    );
    await renderApp({ account: 'anna', url: NEW_FLOW });

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'catalogo dei modelli non disponibile',
    );
  });

  // R4.1.1, ADR scelta-degli-adapter-nell-editor-del-flusso.
  it('shows the adapters of an active source as they declare themselves, the only one already chosen', async () => {
    await openNewFlow();

    await userEvent.click(await screen.findByRole('checkbox', { name: 'indicatori' }));
    await userEvent.click(screen.getByRole('checkbox', { name: 'sentiment' }));

    expect(screen.getByRole('checkbox', { name: 'Hyperliquid' })).toBeChecked();
    expect(field('Peso di indicatori · Hyperliquid')).toBeInTheDocument();
    const sentiment = within(screen.getByRole('list', { name: 'Adapter di sentiment' }));
    expect(sentiment.getAllByRole('checkbox').map((adapter) => adapter.getAttribute('id'))).toEqual(
      ['flow-source-sentiment-alternative%2Eme', 'flow-source-sentiment-CoinMarketCap'],
    );
    expect(sentiment.getByRole('checkbox', { name: 'alternative.me' })).not.toBeChecked();
    expect(sentiment.getByRole('checkbox', { name: 'alternative.me' })).toHaveAccessibleDescription(
      'Crypto Fear & Greed Index di alternative.me. nessuna configurazione necessaria',
    );
    expect(screen.queryByLabelText('Peso di sentiment · alternative.me')).not.toBeInTheDocument();
  });

  // R4.1.2, ADR credenziali-degli-adapter-delle-fonti.
  it('shows an adapter the tenant did not configure with the reason, not activatable', async () => {
    fakeSourceCredentials.offerAdapter('sentiment', 'LunarCrush');
    await openNewFlow();

    await userEvent.click(await screen.findByRole('checkbox', { name: 'sentiment' }));

    const paid = screen.getByRole('checkbox', { name: 'LunarCrush' });
    expect(paid).toBeDisabled();
    expect(paid).toHaveAccessibleDescription(
      "Indice di LunarCrush. Chiave API configura l'adapter LunarCrush in Impostazioni › Chiavi",
    );
  });

  it('lets the tenant choose an adapter once configured', async () => {
    fakeSourceCredentials.offerAdapter('sentiment', 'LunarCrush');
    fakeSourceCredentials.configure('anna', 'LunarCrush', { api_key: 'K' }, '2026-11-14T09:00:00Z');
    await openNewFlow();

    await userEvent.click(await screen.findByRole('checkbox', { name: 'sentiment' }));

    expect(screen.getByRole('checkbox', { name: 'LunarCrush' })).toBeEnabled();
    expect(screen.getByRole('checkbox', { name: 'LunarCrush' })).toHaveAccessibleDescription(
      'Indice di LunarCrush. Chiave API',
    );
  });

  it('sends two adapters of the same source, each with its own weight', async () => {
    const { router } = await openNewFlow();

    await fillValidFlow();
    await userEvent.click(screen.getByRole('checkbox', { name: 'CoinMarketCap' }));
    await userEvent.type(field('Peso di sentiment · alternative.me'), '3');
    await userEvent.type(field('Peso di sentiment · CoinMarketCap'), '7');
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    await waitFor(() => expect(router.state.location.pathname).toBe('/'));
    expect(configurationOf(fakePlatform.flowNamed('alfa')).sources[1]).toEqual({
      name: 'sentiment',
      adapters: [
        { name: 'alternative.me', weight: 3, parameters: {} },
        { name: 'CoinMarketCap', weight: 7, parameters: {} },
      ],
    });
  });

  // ADR orizzonti-lunghi-del-forecast: a parameter with choices is a selection of their labels.
  it('offers a parameter with choices as a selection of their labels, sending the value chosen', async () => {
    fakeSourceCredentials.declareParameter('forecast', HORIZON);
    const { router } = await openNewFlow();

    await fillValidFlow();
    await userEvent.click(screen.getByRole('checkbox', { name: 'forecast' }));
    const horizon = field('orizzonte di forecast · Prophet');
    expect(
      within(horizon)
        .getAllByRole('option')
        .map((option) => option.textContent),
    ).toEqual(['predefinito (nessuno)', 'nessuno', '1 giorno', '1 settimana']);
    await userEvent.selectOptions(horizon, '1 giorno');
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    await waitFor(() => expect(router.state.location.pathname).toBe('/'));
    const { sources } = configurationOf(fakePlatform.flowNamed('alfa'));
    expect(sources.find((source) => source.name === 'forecast')).toEqual({
      name: 'forecast',
      adapters: [
        {
          name: 'Prophet',
          weight: 5,
          parameters: { profondita_storico_giorni: 7, orizzonti_minuti: [15, 60], orizzonte: 1440 },
        },
      ],
    });
  });

  // ADR parametri-delle-fonti-come-liste-libere: a list is a field of numbers with commas, from its declaration alone.
  it('offers a list parameter at its default list with what it admits, and saves the list typed in order', async () => {
    const { router } = await openNewFlow();

    await fillValidFlow();
    const days = field('tendenza giorni di indicatori · Hyperliquid');
    expect(days).toHaveValue('');
    expect(days).toHaveAccessibleDescription('ogni valore tra 1 e 3650, al massimo 8 valori');
    expect(field('medie periodi di indicatori · Hyperliquid')).toHaveValue('20, 50');
    await userEvent.type(days, '90, 7, 30');
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    await waitFor(() => expect(router.state.location.pathname).toBe('/'));
    const { sources } = configurationOf(fakePlatform.flowNamed('alfa'));
    expect(sources.find((source) => source.name === 'indicatori')?.adapters[0]?.parameters).toEqual(
      {
        lunghezza_serie: 20,
        medie_periodi: [20, 50],
        rsi_periodi: [7, 14],
        tendenza_giorni: [7, 30, 90],
        estremi_ore: [],
        variazione_ore: [],
        serie_chiusure: 0,
      },
    );
  });

  it('shows on the sources the refusal of a list the API does not admit, with the rule', async () => {
    await openNewFlow();

    await fillValidFlow();
    await userEvent.type(field('tendenza giorni di indicatori · Hyperliquid'), '7, 4000');
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    expect(await screen.findByRole('group', { name: 'Fonti' })).toHaveAccessibleDescription(
      'tendenza giorni: ogni valore tra 1 e 3650',
    );
  });

  it('stops a list written in another shape before sending it', async () => {
    await openNewFlow();

    await fillValidFlow();
    const days = field('tendenza giorni di indicatori · Hyperliquid');
    await userEvent.type(days, '7; 30');
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    await waitFor(() =>
      expect(days).toHaveAccessibleDescription(/Inserisci numeri interi separati da virgole$/),
    );
    expect(days).toHaveAttribute('aria-invalid', 'true');
  });

  it('shows on the sources the refusal of an active source without adapters', async () => {
    await openNewFlow();

    await fillValidFlow();
    await userEvent.click(screen.getByRole('checkbox', { name: 'alternative.me' }));
    await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

    expect(await screen.findByRole('group', { name: 'Fonti' })).toHaveAccessibleDescription(
      'scegli almeno un adapter della fonte sentiment',
    );
  });

  // R7.1.1: how the flow decides comes first, and the rest of the form follows the choice.
  describe('the kind of the flow', () => {
    const TEN_ASSETS = ['BTC', 'ETH', 'SOL', 'DOGE', 'XRP', 'ADA', 'AVAX', 'LINK', 'DOT', 'LTC'];

    const openNewFlowOnly = () => renderApp({ account: 'anna', url: NEW_FLOW });

    const chooseRelativeStrength = async () => {
      await openNewFlowOnly();
      await userEvent.click(await screen.findByRole('radio', { name: 'Forza relativa' }));
    };

    const summary = () => screen.getByLabelText('Riepilogo della strategia');

    it('shows only the section of the kinds, in their groups, none chosen', async () => {
      await openNewFlowOnly();

      const section = await screen.findByRole('group', { name: 'Come decide' });
      expect(within(section).getAllByRole('group')).toEqual(
        ["Con l'IA", 'Strategie classiche', 'Regole tue'].map((name) =>
          within(section).getByRole('group', { name }),
        ),
      );
      expect(
        within(section)
          .getAllByRole('radio')
          .filter((radio) => (radio as HTMLInputElement).checked),
      ).toEqual([]);
      expect(screen.getByRole('radio', { name: 'A regole' })).toBeDisabled();
      expect(screen.queryByLabelText('Nome')).not.toBeInTheDocument();
      expect(screen.getByRole('list', { name: 'Etichette' })).toHaveTextContent(
        'fonte: indicatori',
      );
    });

    it('chooses a card pressing anywhere on it', async () => {
      await openNewFlowOnly();

      await userEvent.click(await screen.findByText('Forza relativa'));

      expect(screen.getByRole('radio', { name: 'Forza relativa' })).toBeChecked();
    });

    it('shows the panel of the strategy without the fields of the agent', async () => {
      await chooseRelativeStrength();

      expect(await screen.findByLabelText('Configurazione predefinita')).toBeInTheDocument();
      expect(screen.getByRole('group', { name: 'Classifica' })).toBeInTheDocument();
      expect(screen.getByRole('group', { name: 'Posizioni' })).toBeInTheDocument();
      expect(screen.getByLabelText('Forti')).toHaveValue('5');
      expect(screen.getByLabelText('Forti')).toHaveAccessibleDescription(
        'predefinito 5 · da 0 a 20',
      );
      for (const label of [
        'Modello',
        'Istruzioni',
        'Confidenza minima (0-100)',
        'Memoria attiva',
      ]) {
        expect(screen.queryByLabelText(label)).not.toBeInTheDocument();
      }
      expect(await screen.findByRole('list', { name: 'Fonti della strategia' })).toHaveTextContent(
        'indicatori · Hyperliquid (peso 5) — attivata dalla strategia',
      );
    });

    it('updates the sentence of the strategy at every change', async () => {
      await chooseRelativeStrength();
      await waitFor(() => expect(summary()).toHaveTextContent('va long sui 5 più forti'));

      await userEvent.clear(screen.getByLabelText('Forti'));
      await userEvent.type(screen.getByLabelText('Forti'), '4');

      await waitFor(() => expect(summary()).toHaveTextContent('va long sui 4 più forti'));
    });

    it('starts the parameters from the preset chosen', async () => {
      await chooseRelativeStrength();
      await userEvent.clear(screen.getByLabelText('Forti'));
      await userEvent.type(screen.getByLabelText('Forti'), '3');

      await userEvent.selectOptions(
        screen.getByLabelText('Configurazione predefinita'),
        '14 giorni, 34 asset, 5 contro 5',
      );

      expect(screen.getByLabelText('Forti')).toHaveValue('5');
    });

    it('shows the refusal of a parameter under its field and creates nothing', async () => {
      await chooseRelativeStrength();
      await userEvent.type(screen.getByLabelText('Nome'), 'beta');
      await userEvent.clear(screen.getByLabelText('Forti'));
      await userEvent.type(screen.getByLabelText('Forti'), '25');
      await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

      await waitFor(() =>
        expect(screen.getByLabelText('Forti')).toHaveAccessibleDescription(/da 0 a 20$/),
      );
      expect(fakePlatform.flowsOf('anna')).toEqual([]);
    });

    it('warns of the risk limits that would cut the openings, and creates the flow all the same', async () => {
      server.use(http.get('*/assets', () => HttpResponse.json(TEN_ASSETS)));
      await chooseRelativeStrength();
      await userEvent.type(screen.getByLabelText('Nome'), 'beta');
      await userEvent.selectOptions(field('Conto'), 'principale');
      for (const asset of TEN_ASSETS) {
        await chooseAsset(asset.toLowerCase(), asset);
      }
      await userEvent.type(field('Leva massima'), '3');
      await userEvent.type(field('Esposizione massima del margine (%)'), '10');
      await userEvent.type(field('Esposizione complessiva massima del margine (%)'), '50');
      await userEvent.type(field('Capitale allocato'), '300');

      expect(await screen.findByRole('list', { name: 'Avvisi della strategia' })).toHaveTextContent(
        '10 posizioni da 6% di margine fanno 60%, il massimo complessivo è 50%: le ultime aperture verrebbero ridotte',
      );
      await userEvent.click(screen.getByRole('button', { name: 'Crea il flusso' }));

      await waitFor(() => expect(fakePlatform.flowsOf('anna')).toHaveLength(1));
      expect(configurationOf(fakePlatform.flowNamed('beta'))).toMatchObject({
        strategy_kind: 'classica',
        model: null,
        classic_strategy: { strategy: 'forza_relativa', preset: null },
      });
    });
  });
});
