import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';

import { FAKE_CLASSIC_STRATEGIES } from '@/testing/mocks/classic-strategies';
import { fakePlatform } from '@/testing/mocks/platform';
import { server } from '@/testing/mocks/server';
import { fakeTrials } from '@/testing/mocks/trials';
import { renderApp } from '@/testing/test-utils';

const classic = {
  strategyKind: 'classica',
  allocatedCapital: 8000,
  classicStrategy: {
    strategy: 'forza_relativa',
    name: 'Forza relativa',
    parameters: { forti: '5' },
    preset: null,
    modified: false,
    summary: '',
    warnings: [],
  },
} as const;

const open = async (url = '/trials/new?flow=flow-beta') => {
  const view = await renderApp({ account: 'anna', url });
  await screen.findByRole('combobox', { name: 'Flusso' });
  return view;
};

const estimate = () => screen.findByLabelText('Stima');

const startButton = () => screen.getByRole('button', { name: 'Avvia la prova' });

const startedRequest = async () => {
  await waitFor(() => expect(startButton()).toBeEnabled());
  await userEvent.click(startButton());
  await waitFor(() => expect(fakeTrials.of('anna')).toHaveLength(1));
  return fakeTrials.of('anna')[0]?.request;
};

describe('NewTrial', () => {
  beforeEach(() => {
    fakePlatform.addUser('anna', { hasUserRole: true });
    fakePlatform.addFlow('anna', 'beta', classic);
    fakePlatform.addFlow('anna', 'gamma');
    fakePlatform.addFlow('anna', 'vecchio', { status: 'archiviato' });
  });

  it('waits for the flow, and offers only the flows not archived', async () => {
    await open('/trials/new');

    const flows = screen.getByRole('combobox', { name: 'Flusso' });
    expect(within(flows).queryByRole('option', { name: 'vecchio' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Avvia la prova' })).toBeNull();
    await userEvent.selectOptions(flows, 'beta');

    expect(screen.getByRole('textbox', { name: /Soldi finti/ })).toHaveValue('8000');
  });

  it('shows how many cycles it will simulate, with no AI cost for a classic strategy', async () => {
    await open();

    expect(await estimate()).toHaveTextContent(/\d+ cicli · nessun costo IA/);
    expect(screen.getByText('Il flusso vero non viene toccato')).toBeVisible();
  });

  it('starts the trial of the chosen period with no change, and opens it', async () => {
    const { router } = await open();
    await userEvent.click(screen.getByRole('radio', { name: '1 mese' }));

    const request = await startedRequest();

    expect(Date.parse(request?.until ?? '') - Date.parse(request?.since ?? '')).toBe(
      30 * 24 * 60 * 60 * 1000,
    );
    expect(request).toMatchObject({ capital: '8000', slippage_percent: '0.1' });
    expect(request).not.toHaveProperty('parameters');
    await waitFor(() => expect(router.state.location.pathname).toMatch(/^\/trials\/trial-/));
  });

  it('takes the period from two written days', async () => {
    await open();
    await userEvent.click(screen.getByRole('radio', { name: 'Date…' }));
    expect(screen.queryByLabelText('Stima')).toBeNull();

    await userEvent.type(screen.getByLabelText('Dal'), '2026-10-01');
    await userEvent.type(screen.getByLabelText('Al'), '2026-10-02');

    expect(await startedRequest()).toMatchObject({
      since: '2026-10-01T00:00:00.000Z',
      until: '2026-10-03T00:00:00.000Z',
    });
  });

  it('tries the changes of the address, without saving them', async () => {
    await open('/trials/new?flow=flow-beta&p.forti=4');

    expect(await startedRequest()).toMatchObject({ parameters: { forti: '4' } });
    expect(fakePlatform.flowNamed('beta').classicStrategy?.parameters).toEqual({ forti: '5' });
  });

  it('fills the parameters with the preset chosen, only for the trial', async () => {
    await open();
    await userEvent.click(screen.getByText('Cambia la strategia solo per la prova'));
    const presets = await screen.findByRole('combobox', { name: 'Configurazione predefinita' });
    const preset = FAKE_CLASSIC_STRATEGIES[0]?.presets[0];

    await userEvent.selectOptions(presets, preset?.name ?? '');

    expect(await startedRequest()).toHaveProperty('preset', preset?.name);
  });

  it('starts another strategy from its own values, only for the trial', async () => {
    const [known] = FAKE_CLASSIC_STRATEGIES;
    const other = { ...known, key: 'momentum', name: 'Momentum', presets: [] };
    server.use(http.get('*/classic-strategies', () => HttpResponse.json([known, other])));
    await open();
    await userEvent.click(screen.getByText('Cambia la strategia solo per la prova'));

    await userEvent.selectOptions(
      await screen.findByRole('combobox', { name: 'Strategia' }),
      'momentum',
    );

    expect(await startedRequest()).toHaveProperty('classic_strategy', 'momentum');
  });

  it('says why a flow with a model is not tried without the key of its provider', async () => {
    await open('/trials/new?flow=flow-gamma');

    expect(await screen.findByRole('alert')).toHaveTextContent('manca la chiave del fornitore');
    expect(startButton()).toBeDisabled();
  });

  it('stays on the page with the reason of a refused start', async () => {
    server.use(
      http.post('*/flows/:flowId/trials', () =>
        HttpResponse.json({ detail: 'coda piena' }, { status: 409 }),
      ),
    );
    const { router } = await open();
    await waitFor(() => expect(startButton()).toBeEnabled());

    await userEvent.click(startButton());

    expect(await screen.findByRole('alert')).toHaveTextContent('Avvio non riuscito');
    expect(router.state.location.pathname).toBe('/trials/new');
  });

  it('leaves the changes of a flow when another is chosen', async () => {
    const { router } = await open('/trials/new?flow=flow-beta&p.forti=4');

    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Flusso' }), 'gamma');

    expect(router.state.location.search).toBe('?flow=flow-gamma');
  });
});

describe('NewTrial of a flow that decides with a model', () => {
  beforeEach(() => {
    fakePlatform.addUser('anna', { hasUserRole: true });
    fakePlatform.addFlow('anna', 'gamma', { instructions: 'compra poco' });
    fakePlatform.saveProviderKey('anna', 'openai', '2026-10-01T00:00:00Z');
  });

  const openGamma = () => open('/trials/new?flow=flow-gamma');

  const confirm = async () => {
    await waitFor(() => expect(startButton()).toBeEnabled());
    await userEvent.click(startButton());
    await userEvent.click(screen.getByRole('button', { name: 'Conferma e avvia' }));
    await waitFor(() => expect(fakeTrials.of('anna')).toHaveLength(1));
    return fakeTrials.of('anna')[0]?.request;
  };

  it('estimates the calls and their cost, and warns that the cutoff is unknown', async () => {
    await openGamma();

    const shown = await estimate();
    expect(shown).toHaveTextContent(/(\d+) cicli · \1 chiamate al modello · costo IA stimato/);
    expect(shown).toHaveTextContent('Stima: prezzi del catalogo per una richiesta tipica');
    expect(shown).toHaveTextContent(
      'cutoff del modello sconosciuto, risultato da prendere con cautela',
    );
  });

  it('starts only after its cost is confirmed', async () => {
    const { router } = await openGamma();
    await waitFor(() => expect(startButton()).toBeEnabled());

    await userEvent.click(startButton());
    const dialog = screen.getByRole('alertdialog', { name: 'Avviare la prova?' });
    expect(dialog).toHaveTextContent('costo IA stimato');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Annulla' }));
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(fakeTrials.of('anna')).toHaveLength(0);

    const request = await confirm();

    expect(request).not.toHaveProperty('model');
    expect(request).not.toHaveProperty('instructions');
    await waitFor(() => expect(router.state.location.pathname).toMatch(/^\/trials\/trial-/));
  });

  it('tries another model and other instructions, only for the trial', async () => {
    fakePlatform.saveProviderKey('anna', 'openrouter', '2026-10-01T00:00:00Z');
    await openGamma();
    await userEvent.click(screen.getByText('Cambia modello, istruzioni o asset solo per la prova'));
    await userEvent.selectOptions(
      await screen.findByRole('combobox', { name: /Modello/ }),
      'openrouter/deepseek-chat',
    );
    const instructions = screen.getByRole('textbox', { name: /Istruzioni/ });
    expect(instructions).toHaveValue('compra poco');
    await userEvent.clear(instructions);
    await userEvent.type(instructions, 'vendi');

    expect(await confirm()).toMatchObject({
      model: 'openrouter/deepseek-chat',
      instructions: 'vendi',
    });
    expect(fakePlatform.flowNamed('gamma').instructions).toBe('compra poco');
  });

  it('keeps the cutoff the user declares, and withdraws it', async () => {
    await openGamma();
    const day = await screen.findByLabelText(/Data di cutoff del modello/, { selector: 'input' });
    const save = screen.getByRole('button', { name: 'Salva la data' });
    expect(save).toBeDisabled();

    await userEvent.type(day, '2099-01-01');
    await userEvent.click(save);

    await waitFor(async () =>
      expect(await estimate()).toHaveTextContent(
        'potenzialmente viziata: il periodo inizia prima del cutoff del modello, 1 gennaio 2099',
      ),
    );
    const saved = await screen.findByLabelText(/Data di cutoff del modello/, { selector: 'input' });
    expect(saved).toHaveValue('2099-01-01');
    await userEvent.clear(saved);
    await userEvent.click(screen.getByRole('button', { name: 'Salva la data' }));

    await waitFor(async () =>
      expect(await estimate()).toHaveTextContent('cutoff del modello sconosciuto'),
    );
  });

  it('says why a cutoff was not saved', async () => {
    server.use(
      http.put('*/model-cutoffs', () =>
        HttpResponse.json({ detail: 'modello non offerto' }, { status: 400 }),
      ),
    );
    await openGamma();
    const day = await screen.findByLabelText(/Data di cutoff del modello/, { selector: 'input' });

    await userEvent.type(day, '2026-01-01');
    await userEvent.click(screen.getByRole('button', { name: 'Salva la data' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Data non salvata');
  });

  it('asks no date when the catalog declares the cutoff', async () => {
    fakeTrials.declareInCatalog('openai/gpt-4o', '2026-07-01');
    await openGamma();

    await estimate();

    expect(screen.queryByLabelText(/Data di cutoff del modello/)).toBeNull();
  });

  it('says the cost cannot be estimated when the provider has no price', async () => {
    server.use(
      http.post('*/flows/:flowId/trials/estimate', () =>
        HttpResponse.json({
          cycles: 48,
          model: 'openai/gpt-4o',
          model_calls: 48,
          model_cost_usd: null,
          cost_basis: null,
          model_cutoff: null,
          cutoff_origin: null,
          cutoff_warning: null,
        }),
      ),
    );
    await openGamma();

    expect(await estimate()).toHaveTextContent(
      '48 cicli · 48 chiamate al modello · costo IA non stimabile',
    );
  });
});
