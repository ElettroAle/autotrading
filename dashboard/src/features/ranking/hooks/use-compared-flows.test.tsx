import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider, useLocation } from 'react-router';

import { useComparedFlows } from './use-compared-flows';

const SEVEN = ['a', 'b', 'c', 'd', 'e', 'f', 'g'];

// The button compares two flows in one click, before the page can show the first.
const Probe = () => {
  const { chosen: flowIds, toggle, choose, toggleTrial } = useComparedFlows();
  const { search } = useLocation();
  return (
    <>
      <output aria-label="query string">{search}</output>
      <output aria-label="flussi letti">{JSON.stringify(flowIds)}</output>
      <button
        type="button"
        onClick={() => {
          toggle('alfa');
          toggle('beta');
        }}
      >
        Due flussi
      </button>
      <button type="button" onClick={() => choose(SEVEN)}>
        Tutti
      </button>
      <button type="button" onClick={() => choose([])}>
        Nessuno
      </button>
      <button type="button" onClick={() => choose(['alfa'], ['uno', 'due'])}>
        Flussi e prove
      </button>
      <button type="button" onClick={() => toggleTrial('uno')}>
        Una prova
      </button>
    </>
  );
};

const openAt = (url: string) => {
  const router = createMemoryRouter([{ path: '/ranking', element: <Probe /> }], {
    initialEntries: [url],
  });
  render(<RouterProvider router={router} />);
};

describe('useComparedFlows', () => {
  it('reads the compared flows of the query string', () => {
    openAt('/ranking?flow=alfa');

    expect(JSON.parse(screen.getByLabelText('flussi letti').textContent ?? '')).toEqual(['alfa']);
  });

  it('keeps two flows compared before the page shows the first (ADR-0166)', async () => {
    openAt('/ranking');

    await userEvent.click(screen.getByRole('button', { name: 'Due flussi' }));

    expect(
      new URLSearchParams(screen.getByLabelText('query string').textContent).getAll('flow'),
    ).toEqual(['alfa', 'beta']);
  });

  it('chooses all the flows given, keeping the other parameters', async () => {
    openAt('/ranking?period=30d&flow=alfa');

    await userEvent.click(screen.getByRole('button', { name: 'Tutti' }));

    const search = new URLSearchParams(screen.getByLabelText('query string').textContent);
    expect(search.getAll('flow')).toEqual(SEVEN);
    expect(search.get('period')).toBe('30d');
  });

  it('chooses the trials with the flows, and adds or removes one', async () => {
    openAt('/ranking');
    const trials = () =>
      new URLSearchParams(screen.getByLabelText('query string').textContent).getAll('trial');

    await userEvent.click(screen.getByRole('button', { name: 'Flussi e prove' }));
    expect(trials()).toEqual(['uno', 'due']);
    await userEvent.click(screen.getByRole('button', { name: 'Una prova' }));

    expect(trials()).toEqual(['due']);
  });

  it('empties the choice', async () => {
    openAt('/ranking?period=30d&flow=alfa&flow=beta');

    await userEvent.click(screen.getByRole('button', { name: 'Nessuno' }));

    expect(screen.getByLabelText('query string')).toHaveTextContent('?period=30d');
    expect(screen.getByLabelText('query string').textContent).not.toContain('flow');
  });
});
