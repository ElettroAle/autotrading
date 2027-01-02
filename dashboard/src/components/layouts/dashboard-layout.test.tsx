import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';

import { RuntimeConfigProvider } from '@/config/runtime-config';
import { queryConfig } from '@/lib/react-query';
import { TEST_CONFIG } from '@/testing/test-utils';

import { DashboardLayout } from './dashboard-layout';

const renderLayout = (url = '/') => {
  const router = createMemoryRouter(
    [
      {
        path: '*',
        element: (
          <DashboardLayout title="I tuoi flussi">
            <p>contenuto</p>
          </DashboardLayout>
        ),
      },
    ],
    { initialEntries: [url] },
  );
  render(
    <RuntimeConfigProvider config={TEST_CONFIG}>
      <QueryClientProvider client={new QueryClient({ defaultOptions: queryConfig })}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </RuntimeConfigProvider>,
  );
};

const currentEntries = (navigation: HTMLElement) =>
  within(navigation)
    .getAllByRole('link')
    .filter((link) => link.getAttribute('aria-current') === 'page')
    .map((link) => link.textContent);

describe('DashboardLayout', () => {
  it('shows the title, the content, the environment and the command to reread the data', () => {
    renderLayout();

    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('I tuoi flussi');
    expect(screen.getByText('contenuto')).toBeInTheDocument();
    expect(screen.getByLabelText("Ambiente dell'installazione")).toHaveTextContent('dev');
    expect(screen.getByRole('button', { name: 'Aggiorna' })).toBeInTheDocument();
  });

  // ADR area-utente-in-alto-a-destra: «Esci» lives in the menu of the user, on top of the page, not in the navigation.
  it('keeps the way out out of the navigation of the page', () => {
    renderLayout();

    const navigation = screen.getByRole('navigation', { name: 'Navigazione' });
    expect(within(navigation).queryByRole('button', { name: 'Esci' })).toBeNull();
    expect(within(navigation).queryByRole('menuitem', { name: 'Esci' })).toBeNull();
  });

  it('breaks a title with a long word instead of pushing the page wider', () => {
    renderLayout();

    expect(screen.getByRole('heading', { level: 1 })).toHaveClass('wrap-anywhere');
  });

  it('leads to every area of the dashboard from its navigation', () => {
    renderLayout();

    const navigation = screen.getByRole('navigation', { name: 'Navigazione' });
    expect(within(navigation).getByRole('link', { name: 'Flussi' })).toHaveAttribute('href', '/');
    expect(within(navigation).getByRole('link', { name: 'Conti' })).toHaveAttribute(
      'href',
      '/accounts',
    );
    expect(within(navigation).getByRole('link', { name: 'Storico' })).toHaveAttribute(
      'href',
      '/history',
    );
    expect(within(navigation).getByRole('link', { name: 'Avvisi' })).toHaveAttribute(
      'href',
      '/alerts',
    );
    expect(within(navigation).getByRole('link', { name: 'Fonti' })).toHaveAttribute(
      'href',
      '/fonti',
    );
    expect(within(navigation).getByRole('link', { name: 'Generale' })).toHaveAttribute(
      'href',
      '/settings/general',
    );
    expect(within(navigation).getByRole('link', { name: 'Chiavi' })).toHaveAttribute(
      'href',
      '/provider-keys',
    );
    expect(within(navigation).getByRole('link', { name: 'Notifiche' })).toHaveAttribute(
      'href',
      '/notifications',
    );
  });

  it('puts Fonti in the main group, after Avvisi (ADR pagina-fonti-con-la-prova)', () => {
    renderLayout();

    const navigation = screen.getByRole('navigation', { name: 'Navigazione' });
    const [main] = within(navigation).getAllByRole('list');
    expect(
      within(main as HTMLElement)
        .getAllByRole('link')
        .map((link) => link.getAttribute('href')),
    ).toEqual(['/', '/trials', '/accounts', '/history', '/alerts', '/fonti']);
  });

  it('gathers the settings under a visible heading', () => {
    renderLayout();

    const settings = screen.getByRole('list', { name: 'Impostazioni' });
    expect(screen.getByText('Impostazioni')).toBeVisible();
    expect(
      within(settings)
        .getAllByRole('link')
        .map((link) => link.textContent),
    ).toEqual(['Generale', 'Chiavi', 'Notifiche']);
    expect(within(settings).queryByRole('link', { name: 'Flussi' })).toBeNull();
  });

  it.each([
    ['/', 'Flussi'],
    ['/flows/flow-alfa', 'Flussi'],
    ['/flows/flow-alfa/cycles/2026-11-14T10:00:00Z', 'Flussi'],
    ['/flows/new', 'Flussi'],
    ['/ranking', 'Flussi'],
    ['/comparison?flow=flow-alfa', 'Flussi'],
    ['/accounts', 'Conti'],
    ['/history?tab=orders', 'Storico'],
    ['/alerts?state=all', 'Avvisi'],
    ['/alerts/alert-1', 'Avvisi'],
    ['/fonti', 'Fonti'],
    ['/settings/general', 'Generale'],
    ['/provider-keys', 'Chiavi'],
    ['/notifications', 'Notifiche'],
  ])('marks the entry of the area of %s, and only that one', (url, entry) => {
    renderLayout(url);

    const navigation = screen.getByRole('navigation', { name: 'Navigazione' });
    expect(within(navigation).getByRole('link', { name: entry })).toHaveAttribute(
      'aria-current',
      'page',
    );
    expect(currentEntries(navigation)).toEqual([entry]);
  });

  it('marks no entry on a page of no area', () => {
    renderLayout('/accountsx');

    const navigation = screen.getByRole('navigation', { name: 'Navigazione' });
    expect(currentEntries(navigation)).toEqual([]);
  });

  it('keeps the navigation at the side on a wide screen and folds it into a menu on a narrow one', () => {
    renderLayout();

    expect(screen.getByRole('navigation', { name: 'Navigazione' })).toHaveClass(
      'hidden',
      'md:block',
    );
    expect(screen.getByRole('button', { name: 'Menu' })).toHaveClass('md:hidden');
  });

  // ADR intestazione-su-una-riga.
  it('shows the menu as an icon named «Menu», large enough to be touched on a phone', () => {
    renderLayout();

    const menu = screen.getByRole('button', { name: 'Menu' });
    expect(menu).toHaveAttribute('aria-label', 'Menu');
    expect(within(menu).getByRole('img', { hidden: true })).toHaveAttribute('data-icon', 'menu');
    expect(menu).not.toHaveTextContent('Menu');
    expect(menu).toHaveClass('min-h-11', 'min-w-11', 'shrink-0');
  });

  it('opens and closes the menu on a narrow screen', async () => {
    renderLayout();
    const menu = screen.getByRole('button', { name: 'Menu' });

    await userEvent.click(menu);

    expect(menu).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByRole('navigation', { name: 'Navigazione' })).not.toHaveClass('hidden');

    await userEvent.click(menu);

    expect(menu).toHaveAttribute('aria-expanded', 'false');
    expect(screen.getByRole('navigation', { name: 'Navigazione' })).toHaveClass('hidden');
  });
});
