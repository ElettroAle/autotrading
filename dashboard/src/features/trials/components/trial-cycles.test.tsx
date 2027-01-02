import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { fakePlatform } from '@/testing/mocks/platform';
import { fakeTrials, trialAnswerOf } from '@/testing/mocks/trials';
import { renderInApp } from '@/testing/test-utils';

import { TrialCycles } from './trial-cycles';

const open = async (cyclesTotal: number) => {
  fakePlatform.addUser('anna', { hasUserRole: true });
  const trial = fakeTrials.add('anna', { id: 'flow-alfa', name: 'alfa' }, { cyclesTotal });
  await renderInApp(<TrialCycles trial={trialAnswerOf(trial)} />, { account: 'anna' });
  return screen.findByRole('list', { name: 'Cicli della prova' });
};

describe('TrialCycles', () => {
  it('shows each cycle with the reasons of its decisions', async () => {
    expect(await open(48)).toHaveTextContent('BTC apri long: posto 1 in classifica');
    expect(screen.getByRole('button', { name: 'Pagina successiva' })).toBeDisabled();
  });

  it('turns to the next page while there are more cycles', async () => {
    await open(51);

    await userEvent.click(screen.getByRole('button', { name: 'Pagina successiva' }));

    expect(await screen.findByText('Pagina 2')).toBeVisible();
  });
});
