import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { fakePlatform } from '@/testing/mocks/platform';
import { fakeTrials } from '@/testing/mocks/trials';
import { renderInApp, untilEveryRequestIsAnswered } from '@/testing/test-utils';

import { OfferedTrials } from './offered-trials';

const ALFA = { id: 'flow-alfa', name: 'alfa' };

const open = () => renderInApp(<OfferedTrials />, { account: 'anna' });

describe('OfferedTrials', () => {
  beforeEach(() => {
    fakePlatform.addUser('anna', { hasUserRole: true });
  });

  it('offers only the completed trials, marked, and remembers the chosen ones', async () => {
    fakeTrials.add('anna', ALFA);
    fakeTrials.add('anna', ALFA, { status: 'in coda' });
    await open();

    const trial = await screen.findByRole('checkbox', { name: /alfa, 1 ott – 2 ott/ });
    expect(screen.getAllByRole('checkbox')).toHaveLength(1);
    expect(screen.getByText('PROVA')).toBeVisible();
    await userEvent.click(trial);

    await waitFor(() => expect(trial).toBeChecked());
  });

  it('shows nothing without a completed trial', async () => {
    await open();
    await untilEveryRequestIsAnswered();

    expect(screen.queryByRole('group', { name: 'Prove da sovrapporre' })).toBeNull();
  });
});
