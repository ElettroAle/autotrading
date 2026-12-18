import { screen, within } from '@testing-library/react';
import { http, HttpResponse } from 'msw';

import { fakePlatform } from '@/testing/mocks/platform';
import { aWaitingOrder } from '@/testing/mocks/positions';
import { server } from '@/testing/mocks/server';
import { renderApp } from '@/testing/test-utils';

const URL = '/flows/flow-alfa';
const TITLE = 'Ordini in attesa';

const rows = async () => {
  const table = await screen.findByRole('table', { name: TITLE });
  return within(table).getAllByRole('row').slice(1);
};

// ADR esecuzione-a-limite-nella-dashboard: the orders at limit still waiting, under the open positions (R1.5.7).
describe('WaitingOrders', () => {
  beforeEach(() => {
    fakePlatform.giveFlowTo('anna', 'alfa');
  });

  it('shows asset, side, opening or closing, price, size, executed size and expiry of each order', async () => {
    fakePlatform.holdWaitingOrders('alfa', [
      aWaitingOrder({
        asset: 'BTC',
        side: 'acquisto',
        kind: 'apertura',
        price: '90000.5',
        size: '0.002',
        filledSize: '0.001',
        expiresAt: '2026-11-12T14:00:00Z',
      }),
    ]);
    await renderApp({ account: 'anna', url: URL });

    const [order] = await rows();
    const cells = within(order as HTMLElement).getAllByRole('cell');
    expect(cells.map((cell) => cell.textContent)).toEqual([
      'AssetBTC',
      'Latoacquisto',
      'Tipoapertura',
      'Prezzo90.000,5',
      'Quantità0,002',
      'Quantità eseguita0,001',
      'Scadenza12/11/2026, 15:00:00',
    ]);
    expect(screen.getByRole('heading', { name: TITLE })).toBeInTheDocument();
  });

  it('lists every order of the flow, an opening and a closing alike', async () => {
    fakePlatform.holdWaitingOrders('alfa', [
      aWaitingOrder({ asset: 'BTC' }),
      aWaitingOrder({ asset: 'ETH', side: 'vendita', kind: 'chiusura' }),
    ]);
    await renderApp({ account: 'anna', url: URL });

    const [, closing] = await rows();
    expect(closing).toHaveTextContent('ETH');
    expect(closing).toHaveTextContent('vendita');
    expect(closing).toHaveTextContent('chiusura');
  });

  it('renders nothing for a flow without orders waiting', async () => {
    await renderApp({ account: 'anna', url: URL });

    expect(await screen.findByText('Nessuna posizione aperta.')).toBeInTheDocument();
    expect(screen.queryByText(TITLE)).not.toBeInTheDocument();
  });

  it('renders nothing when the state of the flow cannot be read: the positions tell why', async () => {
    fakePlatform.holdWaitingOrders('alfa', [aWaitingOrder()]);
    server.use(
      http.get('*/flows/:flowId/state', () =>
        HttpResponse.json({ detail: 'exchange non raggiungibile, riprovare' }, { status: 503 }),
      ),
    );
    await renderApp({ account: 'anna', url: URL });

    expect(await screen.findByText(/exchange non raggiungibile, riprovare/)).toBeInTheDocument();
    expect(screen.queryByText(TITLE)).not.toBeInTheDocument();
  });
});
