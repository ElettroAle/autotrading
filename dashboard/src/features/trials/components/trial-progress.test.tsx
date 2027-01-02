import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { fakePlatform } from '@/testing/mocks/platform';
import { fakeTrials, trialAnswerOf, type FakeTrialStatus } from '@/testing/mocks/trials';
import { renderInApp } from '@/testing/test-utils';

import { TrialProgress } from './trial-progress';

const open = async (status: FakeTrialStatus) => {
  fakePlatform.addUser('anna', { hasUserRole: true });
  const trial = fakeTrials.add(
    'anna',
    { id: 'flow-alfa', name: 'alfa' },
    { status, cyclesDone: 12 },
  );
  await renderInApp(<TrialProgress trial={trialAnswerOf(trial)} />, { account: 'anna' });
  await screen.findByRole('progressbar', { name: 'Avanzamento della prova di alfa' });
  return trial;
};

const cancel = () => userEvent.click(screen.getByRole('button', { name: 'Annulla la prova' }));

describe('TrialProgress', () => {
  it.each([
    ['in coda', 'In coda'],
    ['in esecuzione', 'In corso'],
  ] as const)('says how far a trial «%s» is', async (status, state) => {
    await open(status);

    expect(screen.getByText(`${state} · 25% · puoi chiudere la pagina`)).toBeVisible();
  });

  it('cancels the trial', async () => {
    const trial = await open('in coda');

    await cancel();

    await waitFor(() => expect(fakeTrials.find('anna', trial.id)?.status).toBe('annullata'));
  });

  it('says why a cancellation did not succeed', async () => {
    const trial = await open('in coda');
    fakeTrials.remove(trial.id);

    await cancel();

    expect(await screen.findByRole('alert')).toHaveTextContent('Annullamento non riuscito');
  });
});
