import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';

import { fakePlatform } from '@/testing/mocks/platform';
import { server } from '@/testing/mocks/server';
import { fakeTrials } from '@/testing/mocks/trials';
import { renderInApp, untilEveryRequestIsAnswered } from '@/testing/test-utils';

import type { TrialEstimate } from '../api/run-trial-commands';

import { CutoffField } from './cutoff-field';

const MODEL = 'openai/gpt-4o';

const estimateOf = (changes: Partial<TrialEstimate> = {}): TrialEstimate => ({
  cycles: 48,
  model: MODEL,
  model_calls: 48,
  model_cost_usd: '0.1',
  cost_basis: null,
  model_cutoff: null,
  cutoff_origin: null,
  cutoff_warning: null,
  ...changes,
});

const renderField = (estimate: TrialEstimate) =>
  renderInApp(<CutoffField estimate={estimate} />, { account: 'anna' });

const dateField = () => screen.findByLabelText(/Data di cutoff del modello/, { selector: 'input' });

const save = () => screen.getByRole('button', { name: 'Salva la data' });

describe('CutoffField', () => {
  beforeEach(() => fakePlatform.addUser('anna', { hasUserRole: true }));

  it.each([
    ['a classic strategy', { model: null }],
    ['a cutoff declared by the catalog', { model_cutoff: '2026-07-01', cutoff_origin: 'catalogo' }],
  ])('asks no date for %s', async (_, changes) => {
    await renderField(estimateOf(changes));
    await untilEveryRequestIsAnswered();

    expect(screen.queryByLabelText(/Data di cutoff del modello/)).toBeNull();
  });

  it('saves the date written for the model', async () => {
    await renderField(estimateOf());
    const day = await dateField();
    expect(save()).toBeDisabled();

    await userEvent.type(day, '2026-03-01');
    await userEvent.click(save());

    await waitFor(() =>
      expect(fakeTrials.cutoffOf('anna', MODEL)).toEqual({
        cutoff: '2026-03-01',
        origin: 'utente',
      }),
    );
  });

  it('withdraws the date declared when the field is emptied', async () => {
    fakeTrials.declare('anna', MODEL, '2026-03-01');
    await renderField(estimateOf({ model_cutoff: '2026-03-01', cutoff_origin: 'utente' }));
    const day = await dateField();
    expect(day).toHaveValue('2026-03-01');

    await userEvent.clear(day);
    await userEvent.click(save());

    await waitFor(() => expect(fakeTrials.cutoffOf('anna', MODEL).cutoff).toBeNull());
  });

  it('says why a date was not saved', async () => {
    server.use(
      http.put('*/model-cutoffs', () =>
        HttpResponse.json({ detail: 'modello non offerto' }, { status: 400 }),
      ),
    );
    await renderField(estimateOf());

    await userEvent.type(await dateField(), '2026-03-01');
    await userEvent.click(save());

    expect(await screen.findByRole('alert')).toHaveTextContent('Data non salvata');
  });
});
