import { screen, within } from '@testing-library/react';
import { http, HttpResponse } from 'msw';

import { fakePlatform } from '@/testing/mocks/platform';
import { anOpenPosition } from '@/testing/mocks/positions';
import { server } from '@/testing/mocks/server';
import { renderApp } from '@/testing/test-utils';

const URL = '/flows/flow-alfa/positions';

const cellsOfFirstRow = async () => {
  const table = await screen.findByRole('table', { name: 'Posizioni aperte' });
  const [, first] = within(table).getAllByRole('row');
  return within(first as HTMLElement).getAllByRole('cell');
};

describe('OpenPositions', () => {
  beforeEach(() => {
    fakePlatform.giveFlowTo('anna', 'alfa');
  });

  it('says which asset is shared with other flows, where the position is the quota (R1.1.10)', async () => {
    fakePlatform.holdPositions('alfa', [
      anOpenPosition({ asset: 'SOL', shared: true }),
      anOpenPosition({ asset: 'BTC' }),
    ]);
    await renderApp({ account: 'anna', url: URL });

    const table = await screen.findByRole('table', { name: 'Posizioni aperte' });
    const [, shared, alone] = within(table).getAllByRole('row');
    expect(within(shared as HTMLElement).getByText('condiviso')).toBeInTheDocument();
    expect(within(alone as HTMLElement).queryByText('condiviso')).not.toBeInTheDocument();
  });

  it('shows asset, direction, size, leverage, entry, margin and PnL in value and percent', async () => {
    fakePlatform.holdPositions('alfa', [
      anOpenPosition({
        size: '0.01',
        leverage: '3',
        entryPrice: '60000',
        margin: '200',
        pnl: '12',
      }),
    ]);
    await renderApp({ account: 'anna', url: URL });

    const cells = await cellsOfFirstRow();
    expect(cells.map((cell) => cell.textContent)).toEqual([
      'AssetBTC',
      'Direzionelong',
      'Dimensione0,01',
      'Leva3',
      'Prezzo di ingresso60.000',
      'Obiettivo—',
      'Stop—',
      'Massimo profitto raggiunto—',
      'Margine200 USDC',
      'PnL+12 USDC',
      'PnL %+6,00%',
    ]);
  });

  it.each([
    ['long', 'arrow-up'],
    ['short', 'arrow-down'],
  ])('shows the direction %s with its icon (R6.5.3)', async (side, icon) => {
    fakePlatform.holdPositions('alfa', [anOpenPosition({ side })]);
    await renderApp({ account: 'anna', url: URL });

    const [, direction] = await cellsOfFirstRow();
    expect(
      within(within(direction as HTMLElement).getByText(side)).getByRole('img', { hidden: true }),
    ).toHaveAttribute('data-icon', icon);
  });

  // ADR piano-di-uscita-nella-dashboard: the plan grows the shared table, its invalidation is a detail of the row.
  it('shows the exit plan in force: target and stop as prices, the invalidation under the position', async () => {
    fakePlatform.holdPositions('alfa', [
      anOpenPosition({
        target: '63000',
        stop: '58500.5',
        invalidation: 'chiusura a 4 ore sotto 59000',
      }),
    ]);
    await renderApp({ account: 'anna', url: URL });

    const cells = await cellsOfFirstRow();
    expect(cells[5]?.textContent).toBe('Obiettivo63.000');
    expect(cells[6]?.textContent).toBe('Stop58.500,5');
    const table = screen.getByRole('table', { name: 'Posizioni aperte' });
    const [, , detail] = within(table).getAllByRole('row');
    expect(detail).toHaveTextContent('Invalidazionechiusura a 4 ore sotto 59000');
  });

  // ADR stop-che-segue-il-prezzo-nella-dashboard: the largest profit reached as the API gives it, empty without it.
  it('shows the largest profit the position reached, in the currency of the account (R5.5.1)', async () => {
    fakePlatform.holdPositions('alfa', [anOpenPosition({ stop: '61740', maxProfit: '30.5' })]);
    await renderApp({ account: 'anna', url: URL });

    const cells = await cellsOfFirstRow();
    expect(cells[6]?.textContent).toBe('Stop61.740');
    expect(cells[7]?.textContent).toBe('Massimo profitto raggiunto30,50 USDC');
  });

  it('rounds an entry price averaged over several fills (Bug 431)', async () => {
    fakePlatform.holdPositions('alfa', [
      anOpenPosition({ entryPrice: '63996.0322580645161290322580' }),
    ]);
    await renderApp({ account: 'anna', url: URL });

    const cells = await cellsOfFirstRow();
    expect(cells[4]?.textContent).toBe('Prezzo di ingresso63.996,03');
  });

  it('shows a gain in green and a loss in red', async () => {
    fakePlatform.holdPositions('alfa', [
      anOpenPosition({ asset: 'BTC', pnl: '12' }),
      anOpenPosition({ asset: 'ETH', side: 'short', pnl: '-4.5' }),
    ]);
    await renderApp({ account: 'anna', url: URL });

    expect(await screen.findByText('+12 USDC')).toHaveClass('text-green-700');
    expect(screen.getByText('-4,50 USDC')).toHaveClass('text-red-700');
    expect(screen.getByText('-2,25%')).toHaveClass('text-red-700');
  });

  it('shows no percent for a position without margin', async () => {
    fakePlatform.holdPositions('alfa', [anOpenPosition({ margin: '0', pnl: '0' })]);
    await renderApp({ account: 'anna', url: URL });

    const cells = await cellsOfFirstRow();
    expect(cells.at(-1)).toHaveTextContent('PnL %—');
  });

  it('says the flow has no open position', async () => {
    await renderApp({ account: 'anna', url: URL });

    expect(await screen.findByText('Nessuna posizione aperta.')).toBeInTheDocument();
  });

  it('tells why the positions could not be read', async () => {
    server.use(
      http.get('*/flows/:flowId/state', () =>
        HttpResponse.json({ detail: 'exchange non raggiungibile, riprovare' }, { status: 503 }),
      ),
    );
    await renderApp({ account: 'anna', url: URL });

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'exchange non raggiungibile, riprovare',
    );
  });

  // ADR posizione-evidenziata-dall-indirizzo: the link of a notification points at the position by its asset.
  describe('the position of the address', () => {
    it('highlights the row of the asset of the address', async () => {
      fakePlatform.holdPositions('alfa', [
        anOpenPosition({ asset: 'BTC' }),
        anOpenPosition({ asset: 'ETH' }),
      ]);
      await renderApp({ account: 'anna', url: `${URL}?asset=ETH` });

      const table = await screen.findByRole('table', { name: 'Posizioni aperte' });
      const eth = within(table).getByRole('row', { current: true });
      expect(within(eth).getByText('ETH')).toBeInTheDocument();
      expect(within(eth).getByText('Dalla notifica')).toBeInTheDocument();
      expect(eth).toHaveFocus();
    });

    it('highlights no row when the asset of the address is not held any more', async () => {
      fakePlatform.holdPositions('alfa', [anOpenPosition({ asset: 'BTC' })]);
      await renderApp({ account: 'anna', url: `${URL}?asset=ETH` });

      const table = await screen.findByRole('table', { name: 'Posizioni aperte' });
      expect(within(table).queryByRole('row', { current: true })).not.toBeInTheDocument();
    });
  });
});
