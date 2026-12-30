import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';

import { fakePlatform } from '@/testing/mocks/platform';
import { server } from '@/testing/mocks/server';
import { renderInApp } from '@/testing/test-utils';

import { AccountSettings } from './account-settings';

const FIELD = 'Margine delle posizioni';

const accountOfAnna = () => fakePlatform.user('anna').accounts[0];

const openSection = async (): Promise<HTMLElement> => {
  await renderInApp(<AccountSettings accountId="account-principale" />, { account: 'anna' });
  return screen.findByRole('region', { name: 'Margine del conto principale' });
};

const choose = async (section: HTMLElement, label: string): Promise<void> => {
  await userEvent.selectOptions(within(section).getByLabelText(FIELD), label);
  await userEvent.click(within(section).getByRole('button', { name: 'Salva il margine' }));
};

// R6.3.6: the margin of the account is read and changed on its page; the API says why it refuses a change.
describe('MarginModeForm', () => {
  beforeEach(() => {
    fakePlatform.giveAccountTo('anna', 'principale', 1000);
  });

  it('starts from the isolated margin of an account that chose none, with what the choice does', async () => {
    const section = await openSection();

    expect(within(section).getByLabelText(FIELD)).toHaveValue('isolated');
    expect(
      within(section).getByRole('button', { name: `Informazioni su ${FIELD}` }),
    ).toBeInTheDocument();
  });

  it('sets the margin in common', async () => {
    const section = await openSection();

    await choose(section, 'In comune');

    expect(await within(section).findByRole('status')).toHaveTextContent(
      'Margine del conto: in comune',
    );
    expect(accountOfAnna()?.marginMode).toBe('cross');
    expect(within(section).getByLabelText(FIELD)).toHaveValue('cross');
  });

  it('shows the reason of the refusal of an account with something open', async () => {
    const account = accountOfAnna();
    if (account !== undefined) {
      account.hasOpenActivity = true;
    }
    const section = await openSection();

    await choose(section, 'In comune');

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'il margine si cambia solo senza posizioni aperte né ordini in attesa',
    );
    expect(accountOfAnna()?.marginMode).toBeUndefined();
  });

  it('shows beside the choice the reason the API gives for it', async () => {
    server.use(
      http.put('*/accounts/:accountId/margin-mode', () =>
        HttpResponse.json(
          {
            detail: 'richiesta non valida',
            errors: [
              { loc: ['body', 'margin_mode'], msg: 'Input should be isolated or cross' },
              { loc: ['body', 'other'], msg: 'Extra inputs are not permitted' },
            ],
          },
          { status: 422 },
        ),
      ),
    );
    const section = await openSection();

    await choose(section, 'In comune');

    await waitFor(() =>
      expect(within(section).getByLabelText(FIELD)).toHaveAccessibleDescription(
        'Input should be isolated or cross',
      ),
    );
  });
});
