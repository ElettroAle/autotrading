import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { useForm, useWatch } from 'react-hook-form';

import { fakePlatform } from '@/testing/mocks/platform';
import { server } from '@/testing/mocks/server';
import { renderInApp, untilEveryRequestIsAnswered } from '@/testing/test-utils';

import type { TrialFormValues } from '../utils/trial-form';

import { AgentChangesFields } from './agent-changes-fields';

const TITLE = 'Cambia modello, istruzioni o asset solo per la prova';

const Form = () => {
  const form = useForm<TrialFormValues>({
    defaultValues: { model: 'openai/gpt-4o', instructions: 'compra poco', assets: ['BTC'] },
  });
  const [model, instructions] = useWatch({
    control: form.control,
    name: ['model', 'instructions'],
  });
  return (
    <>
      <AgentChangesFields form={form} />
      <output>{`${model} | ${instructions}`}</output>
    </>
  );
};

const open = async () => {
  await renderInApp(<Form />, { account: 'anna' });
  await userEvent.click(await screen.findByText(TITLE));
};

describe('AgentChangesFields', () => {
  beforeEach(() => fakePlatform.addUser('anna', { hasUserRole: true }));

  it('changes the model and the instructions of the form of the trial', async () => {
    await open();

    await userEvent.selectOptions(
      await screen.findByRole('combobox', { name: /Modello/ }),
      'openrouter/deepseek-chat',
    );
    const instructions = screen.getByRole('textbox', { name: /Istruzioni/ });
    expect(instructions).toHaveValue('compra poco');
    await userEvent.clear(instructions);
    await userEvent.type(instructions, 'vendi');

    expect(screen.getByRole('status')).toHaveTextContent('openrouter/deepseek-chat | vendi');
  });

  it('offers no model while the catalog cannot be read, and keeps the instructions', async () => {
    server.use(
      http.get('*/models', () => HttpResponse.json({ detail: 'non risponde' }, { status: 503 })),
    );
    await open();
    await untilEveryRequestIsAnswered();

    expect(screen.queryByRole('combobox', { name: /Modello/ })).toBeNull();
    expect(screen.getByRole('textbox', { name: /Istruzioni/ })).toBeVisible();
  });
});
