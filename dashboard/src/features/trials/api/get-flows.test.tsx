import { screen } from '@testing-library/react';
import { http, HttpResponse } from 'msw';

import { fakePlatform } from '@/testing/mocks/platform';
import { server } from '@/testing/mocks/server';
import { renderInApp } from '@/testing/test-utils';

import { useTriableFlows } from './get-flows';

const Probe = () => {
  const flows = useTriableFlows();
  return <output aria-label="flussi">{flows.data?.map((flow) => flow.name).join(', ')}</output>;
};

describe('useTriableFlows', () => {
  it('gives the flows not archived', async () => {
    fakePlatform.addUser('anna', { hasUserRole: true });
    const flow = {
      id: 'flow-beta',
      name: 'beta',
      status: 'attivo',
      assets: ['BTC'],
      allocated_capital: '100',
      classic_strategy: null,
      asset_universe: null,
      model: null,
      instructions: '',
    };
    // The API leaves the archived ones out by default; the page does not count on it.
    server.use(
      http.get('*/flows', () =>
        HttpResponse.json([flow, { ...flow, id: 'flow-old', name: 'old', status: 'archiviato' }]),
      ),
    );
    await renderInApp(<Probe />, { account: 'anna' });

    expect(await screen.findByText('beta')).toBeVisible();
    expect(screen.getByLabelText('flussi')).not.toHaveTextContent('old');
  });
});
