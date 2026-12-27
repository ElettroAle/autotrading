import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { fakePlatform } from '@/testing/mocks/platform';
import { renderInApp } from '@/testing/test-utils';

import { useFlowUniverse } from '../api/get-flow-universe';

import { FlowUniverse } from './flow-universe';

const Probe = ({ flowId }: { flowId: string }) => {
  const answered = !useFlowUniverse(flowId).isPending;
  return (
    <>
      <FlowUniverse flowId={flowId} />
      {answered && <p>universo letto</p>}
    </>
  );
};

describe('FlowUniverse', () => {
  beforeEach(() => {
    fakePlatform.addUser('anna', { hasUserRole: true });
    fakePlatform.addFlow('anna', 'alfa');
    fakePlatform.addFlow('anna', 'beta', {
      assets: ['BTC', 'SUI'],
      assetUniverse: { size: 34, volume_days: 30, minimum_age_days: 90 },
      universeUpdate: {
        updated_at: '2025-12-15T00:00:00Z',
        next_update: '2025-12-22T00:00:00Z',
        assets: ['BTC', 'SUI'],
        entered: ['SUI'],
        exited: ['ARB'],
      },
    });
  });

  // R7.2.4, ADR universo-automatico-degli-asset-per-volume.
  it('shows the universe of the flow with its update, the assets entered and left and the list on demand', async () => {
    await renderInApp(<FlowUniverse flowId="flow-beta" />, { account: 'anna' });

    const section = await screen.findByRole('region', { name: 'Universo automatico' });
    expect(
      within(section).getByText('2 asset, aggiornato lunedì 15/12 alle 00:00, prossimo 22/12'),
    ).toBeVisible();
    expect(within(section).getByText('SUI')).toBeVisible();
    expect(within(section).getByText('ARB')).toBeVisible();
    expect(within(section).getByText('BTC, SUI')).not.toBeVisible();
    await userEvent.click(within(section).getByText('Lista completa'));
    expect(within(section).getByText('BTC, SUI')).toBeVisible();
  });

  it('shows nothing for a flow with the list of assets', async () => {
    await renderInApp(<Probe flowId="flow-alfa" />, { account: 'anna' });

    expect(await screen.findByText('universo letto')).toBeVisible();
    expect(screen.queryByRole('region', { name: 'Universo automatico' })).not.toBeInTheDocument();
  });
});
