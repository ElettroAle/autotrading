import { screen } from '@testing-library/react';

import { fakePlatform } from '@/testing/mocks/platform';
import { fakeTrials } from '@/testing/mocks/trials';
import { renderApp } from '@/testing/test-utils';

describe('the routes of the trials', () => {
  it.each([
    ['/trials', 'Prove'],
    ['/trials/new', 'Nuova prova'],
    ['/trials/trial-1', 'Prova'],
    ['/trials/comparison', 'Confronto delle prove'],
  ])('open at %s the page «%s»', async (url, title) => {
    fakePlatform.addUser('anna', { hasUserRole: true });
    fakeTrials.add('anna', { id: 'flow-alfa', name: 'alfa' });

    await renderApp({ account: 'anna', url });

    expect(await screen.findByRole('heading', { level: 1, name: title })).toBeVisible();
  });
});
