import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider, useLocation } from 'react-router';

import { useComparedTrials } from './use-compared-trials';

const Probe = () => {
  const { chosen, toggle } = useComparedTrials();
  const { search } = useLocation();
  return (
    <>
      <output aria-label="query string">{search}</output>
      <output aria-label="prove lette">{chosen.join(',')}</output>
      <button type="button" onClick={() => toggle('due')}>
        Scegli
      </button>
    </>
  );
};

const openAt = (url: string) => {
  const router = createMemoryRouter([{ path: '/trials', element: <Probe /> }], {
    initialEntries: [url],
  });
  render(<RouterProvider router={router} />);
};

const search = () => screen.getByLabelText('query string').textContent;

describe('useComparedTrials', () => {
  it('reads the compared trials of the query string', () => {
    openAt('/trials?trial=uno');

    expect(screen.getByLabelText('prove lette')).toHaveTextContent('uno');
  });

  it('adds a trial not chosen and leaves out a chosen one, keeping the rest', async () => {
    openAt('/trials?period=30d&trial=uno');

    await userEvent.click(screen.getByRole('button', { name: 'Scegli' }));
    expect(search()).toBe('?period=30d&trial=uno&trial=due');
    await userEvent.click(screen.getByRole('button', { name: 'Scegli' }));

    expect(search()).toBe('?period=30d&trial=uno');
  });
});
