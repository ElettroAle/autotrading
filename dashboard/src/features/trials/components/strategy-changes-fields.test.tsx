import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useForm, useWatch } from 'react-hook-form';

import type { ClassicStrategy } from '@/hooks/use-classic-strategies';
import { fakePlatform } from '@/testing/mocks/platform';
import { renderInApp } from '@/testing/test-utils';

import type { TrialFormValues } from '../utils/trial-form';

import { StrategyChangesFields } from './strategy-changes-fields';

const parameter = (key: string, value: string) => ({
  key,
  label: key,
  group: '',
  info: 'che cosa fa',
  kind: 'integer',
  default: value,
  allowed: 'da 0 a 20',
  choices: [],
  optional: false,
});

const STRATEGY: ClassicStrategy = {
  key: 'forza',
  name: 'Forza',
  description: '',
  labels: [],
  parameters: [parameter('forti', '5'), parameter('deboli', '3')],
  presets: [{ name: 'prudente', parameters: { forti: '2' } }],
};

const Probe = () => {
  const form = useForm<TrialFormValues>({
    defaultValues: { strategy: 'forza', preset: '', parameters: { forti: '9' }, assets: [] },
  });
  const parameters = useWatch({ control: form.control, name: 'parameters' });
  return (
    <>
      <output aria-label="parametri">{JSON.stringify(parameters)}</output>
      <StrategyChangesFields form={form} strategy={STRATEGY} strategies={[STRATEGY]} />
    </>
  );
};

describe('StrategyChangesFields', () => {
  it('starts the parameters from the preset chosen, and from the defaults without one', async () => {
    fakePlatform.addUser('anna', { hasUserRole: true });
    await renderInApp(<Probe />, { account: 'anna' });
    await userEvent.click(await screen.findByText('Cambia la strategia solo per la prova'));
    const presets = screen.getByRole('combobox', { name: 'Configurazione predefinita' });
    const parameters = () => screen.getByLabelText('parametri');

    await userEvent.selectOptions(presets, 'prudente');
    await waitFor(() => expect(parameters()).toHaveTextContent('{"forti":"2","deboli":""}'));
    await userEvent.selectOptions(presets, '');

    await waitFor(() => expect(parameters()).toHaveTextContent('{"forti":"5","deboli":"3"}'));
    expect(screen.getByText('Il flusso vero non viene toccato')).toBeVisible();
  });
});
