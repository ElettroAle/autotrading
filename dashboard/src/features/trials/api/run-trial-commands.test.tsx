import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { fakePlatform } from '@/testing/mocks/platform';
import { fakeTrials } from '@/testing/mocks/trials';
import { renderInApp } from '@/testing/test-utils';

import {
  useCancelTrial,
  useDeleteTrial,
  useStartTrial,
  useTrialEstimate,
} from './run-trial-commands';

const REQUEST = { since: '2026-10-01T00:00:00Z', until: '2026-10-03T00:00:00Z' };

const Probe = () => {
  const estimate = useTrialEstimate('flow-beta', REQUEST);
  const start = useStartTrial('flow-beta');
  const cancel = useCancelTrial();
  const remove = useDeleteTrial();
  return (
    <>
      <output aria-label="cicli stimati">{estimate.data?.cycles}</output>
      <button type="button" onClick={() => start.mutate(REQUEST)}>
        Avvia
      </button>
      <button type="button" onClick={() => cancel.mutate('trial-1')}>
        Annulla
      </button>
      <button type="button" onClick={() => remove.mutate('trial-1')}>
        Cancella
      </button>
    </>
  );
};

const press = (name: string) => userEvent.click(screen.getByRole('button', { name }));

describe('the commands of the trials', () => {
  it('estimate, start, cancel and delete a trial', async () => {
    fakePlatform.addUser('anna', { hasUserRole: true });
    fakePlatform.addFlow('anna', 'beta', {
      strategyKind: 'classica',
      classicStrategy: {
        strategy: 'forza_relativa',
        name: 'Forza relativa',
        parameters: {},
        preset: null,
        modified: false,
        summary: '',
        warnings: [],
      },
    });
    await renderInApp(<Probe />, { account: 'anna' });
    expect(await screen.findByText('192')).toBeVisible();

    await press('Avvia');
    await waitFor(() => expect(fakeTrials.of('anna')).toHaveLength(1));
    expect(fakeTrials.of('anna')[0]?.request).toMatchObject({ confirmed: true });
    await press('Annulla');
    await waitFor(() => expect(fakeTrials.find('anna', 'trial-1')?.status).toBe('annullata'));
    await press('Cancella');

    await waitFor(() => expect(fakeTrials.of('anna')).toHaveLength(0));
  });
});
