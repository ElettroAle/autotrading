import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';

import { fakePlatform } from '@/testing/mocks/platform';
import { server } from '@/testing/mocks/server';
import { fakeTrials } from '@/testing/mocks/trials';
import { renderApp } from '@/testing/test-utils';

const DAY = 24 * 60 * 60 * 1000;
const daysAgo = (days: number) => new Date(Date.now() - days * DAY);

const chart = async () => screen.findByRole('figure', { name: 'Equity curve sovrapposte' });

const recordEquities = (flow: string, equities: ReadonlyArray<readonly [number, number]>) => {
  equities.forEach(([days, equity]) => fakePlatform.recordEquity(flow, daysAgo(days), equity));
};

describe('EquityComparison', () => {
  beforeEach(() => {
    fakePlatform.addUser('anna', { hasUserRole: true });
    fakePlatform.addFlow('anna', 'alfa', { allocatedCapital: 300 });
    fakePlatform.addFlow('anna', 'beta', { allocatedCapital: 200 });
  });

  it('draws the curves of the chosen flows from 0% at the first point of the period', async () => {
    recordEquities('alfa', [
      [40, 100],
      [20, 300],
      [10, 330],
    ]);
    recordEquities('beta', [
      [15, 200],
      [5, 190],
    ]);

    await renderApp({
      account: 'anna',
      url: '/comparison?period=30d&flow=flow-alfa&flow=flow-beta',
    });

    const curves = await chart();
    expect(within(curves).getAllByRole('img', { name: /^alfa / })).toHaveLength(2);
    expect(within(curves).getAllByRole('img', { name: /^alfa / })[0]).toHaveAccessibleName(
      /^alfa 0,00% del /,
    );
    expect(within(curves).getByRole('img', { name: /^alfa \+10,00% del / })).toBeInTheDocument();
    expect(within(curves).getAllByRole('img', { name: /^beta / })[0]).toHaveAccessibleName(
      /^beta 0,00% del /,
    );
    expect(within(curves).getByRole('img', { name: /^beta -5,00% del / })).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: 'Periodo' })).toHaveValue('30d');
  });

  it('names the chosen flows in the legend', async () => {
    recordEquities('alfa', [[1, 300]]);
    recordEquities('beta', [[1, 200]]);

    await renderApp({ account: 'anna', url: '/comparison?flow=flow-alfa&flow=flow-beta' });

    const legend = within(await chart()).getByRole('list', { name: 'Legenda' });
    expect(
      within(legend)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(['alfa', 'beta']);
  });

  it('compares every flow chosen, more than five too', async () => {
    for (const name of ['gamma', 'delta', 'epsilon', 'zeta']) {
      fakePlatform.addFlow('anna', name);
    }
    const names = ['alfa', 'beta', 'gamma', 'delta', 'epsilon', 'zeta'];
    names.forEach((name) => recordEquities(name, [[1, 100]]));
    const flows = names.map((name) => `flow=flow-${name}`).join('&');

    await renderApp({ account: 'anna', url: `/comparison?${flows}` });

    const legend = within(await chart()).getByRole('list', { name: 'Legenda' });
    expect(
      within(legend)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(names);
  });

  it('reads the period again when the user chooses another one', async () => {
    recordEquities('alfa', [
      [20, 300],
      [3, 330],
      [1, 363],
    ]);
    await renderApp({ account: 'anna', url: '/comparison?flow=flow-alfa' });
    await chart();

    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Periodo' }), '7 giorni');

    expect(await screen.findByRole('img', { name: /^alfa \+10,00% del / })).toBeInTheDocument();
    expect(screen.getAllByRole('img', { name: /^alfa / })).toHaveLength(2);
  });

  it('ignores a flow the user does not have', async () => {
    recordEquities('alfa', [[1, 300]]);

    await renderApp({ account: 'anna', url: '/comparison?flow=flow-alfa&flow=flow-omega' });

    const legend = within(await chart()).getByRole('list', { name: 'Legenda' });
    expect(
      within(legend)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(['alfa']);
  });

  it('draws no point where the change is not defined', async () => {
    recordEquities('alfa', [
      [2, 0],
      [1, 30],
    ]);
    recordEquities('beta', [[1, 200]]);

    await renderApp({ account: 'anna', url: '/comparison?flow=flow-alfa&flow=flow-beta' });

    const curves = await chart();
    expect(within(curves).queryAllByRole('img', { name: /^alfa / })).toHaveLength(0);
    expect(within(curves).getAllByRole('img', { name: /^beta / })).toHaveLength(1);
  });

  it('asks to choose the flows when none is chosen', async () => {
    await renderApp({ account: 'anna', url: '/comparison' });

    expect(
      await screen.findByText('Scegli i flussi da confrontare nella classifica.'),
    ).toBeInTheDocument();
  });

  it('tells when the chosen flows have no cycle in the period', async () => {
    recordEquities('alfa', [[40, 300]]);

    await renderApp({ account: 'anna', url: '/comparison?period=7d&flow=flow-alfa' });

    expect(await screen.findByText('Nessun ciclo nel periodo scelto')).toBeInTheDocument();
    expect(screen.queryByRole('figure')).not.toBeInTheDocument();
  });

  it('waits for both days of a range', async () => {
    await renderApp({ account: 'anna', url: '/comparison?period=range&flow=flow-alfa' });

    expect(
      await screen.findByText("Scegli l'inizio e la fine dell'intervallo."),
    ).toBeInTheDocument();
  });

  it('tells why a curve cannot be read', async () => {
    server.use(
      http.get('*/flows/:flowId/equity', () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Bad Request', status: 400, detail: 'periodo non valido' },
          { status: 400, headers: { 'Content-Type': 'application/problem+json' } },
        ),
      ),
    );

    await renderApp({ account: 'anna', url: '/comparison?flow=flow-alfa' });

    expect(await screen.findByRole('alert')).toHaveTextContent('periodo non valido');
  });

  it('tells why the flows cannot be read', async () => {
    server.use(
      http.get('*/flows', () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Error', status: 503, detail: 'servizio non disponibile' },
          { status: 503, headers: { 'Content-Type': 'application/problem+json' } },
        ),
      ),
    );

    await renderApp({ account: 'anna', url: '/comparison?flow=flow-alfa' });

    expect(await screen.findByRole('alert')).toHaveTextContent('servizio non disponibile');
  });

  it('draws the chosen completed trials beside the flows, marked with their period (R4.2.4)', async () => {
    recordEquities('alfa', [
      [2, 100],
      [1, 110],
    ]);
    const trial = fakeTrials.add('anna', { id: 'flow-alfa', name: 'alfa' });

    await renderApp({ account: 'anna', url: `/comparison?flow=flow-alfa&trial=${trial.id}` });

    const curves = await chart();
    expect(
      within(curves).getByRole('img', { name: /^alfa \(PROVA 1 ott – 2 ott\) \+6,00% del / }),
    ).toBeInTheDocument();
    expect(within(curves).getByRole('img', { name: /^alfa \+10,00% del / })).toBeInTheDocument();
  });

  it('draws the chosen trials alone, and says why a trial cannot be read (R4.2.4)', async () => {
    await renderApp({ account: 'anna', url: '/comparison?trial=ghost' });

    expect(await screen.findByRole('alert')).toHaveTextContent('prova non trovata');
  });

  it('offers the completed trials to overlap, marked, on the curves of the flows (R4.2.4)', async () => {
    recordEquities('alfa', [
      [2, 100],
      [1, 110],
    ]);
    const alfa = { id: 'flow-alfa', name: 'alfa' };
    const trial = fakeTrials.add('anna', alfa);
    fakeTrials.add('anna', alfa, { status: 'in coda' });
    const { router } = await renderApp({ account: 'anna', url: '/comparison?flow=flow-alfa' });
    const offered = await screen.findByRole('group', { name: 'Prove da sovrapporre' });
    const box = within(offered).getByRole('checkbox', { name: /alfa.*PROVA/ });

    await userEvent.click(box);

    await waitFor(() =>
      expect(router.state.location.search).toBe(`?flow=flow-alfa&trial=${trial.id}`),
    );
    expect(
      await screen.findByRole('img', { name: /^alfa \(PROVA 1 ott – 2 ott\) \+6,00% del / }),
    ).toBeInTheDocument();
    await userEvent.click(box);
    await waitFor(() => expect(router.state.location.search).toBe('?flow=flow-alfa'));
  });
});
