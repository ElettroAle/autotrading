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

  it('says why a discretionary flow is not tried', async () => {
    await open('/trials/new?flow=flow-gamma');

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'la prova vale solo per le strategie classiche',
    );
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
