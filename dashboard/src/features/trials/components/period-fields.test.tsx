import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useForm } from 'react-hook-form';

import type { TrialFormValues } from '../utils/trial-form';

import { PeriodFields } from './period-fields';

const Probe = () => {
  const form = useForm<TrialFormValues>({ defaultValues: { period: '3m', from: '', to: '' } });
  return <PeriodFields form={form} />;
};

describe('PeriodFields', () => {
  it('offers the lengths of the period, and the two days only under «Date…»', async () => {
    render(<Probe />);
    expect(screen.getByRole('radio', { name: '3 mesi' })).toBeChecked();
    expect(screen.queryByLabelText('Dal')).toBeNull();

    await userEvent.click(screen.getByRole('radio', { name: 'Date…' }));

    expect(screen.getByLabelText('Dal')).toBeVisible();
    expect(screen.getByLabelText('Al')).toBeVisible();
  });
});
