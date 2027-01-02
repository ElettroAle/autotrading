import { useWatch, type UseFormReturn } from 'react-hook-form';

import { Card } from '@/components/ui/card';
import { FORM_CONTROL, FormField } from '@/components/ui/form/form-field';

import type { TrialFormValues } from '../utils/trial-form';
import { PERIOD_CHOICES } from '../utils/trial-request';

const INFO = {
  from: 'Il primo giorno del periodo, in UTC.',
  to: 'L’ultimo giorno del periodo, compreso, in UTC.',
};

/** The period a button chooses, or the two days written under «Date…». */
export const PeriodFields = ({ form }: { readonly form: UseFormReturn<TrialFormValues> }) => {
  const { register, control } = form;
  const period = useWatch({ control, name: 'period' });
  return (
    <Card as="fieldset">
      <legend className="float-left w-full pb-2 text-sm font-medium">Periodo</legend>
      <div className="clear-both flex flex-wrap gap-2">
        {PERIOD_CHOICES.map((choice) => (
          <label
            key={choice.key}
            className="inline-flex min-h-11 cursor-pointer items-center rounded-full border border-slate-300 px-4 has-checked:bg-slate-900 has-checked:text-white has-focus-visible:outline-2"
          >
            <input type="radio" value={choice.key} className="sr-only" {...register('period')} />
            {choice.label}
          </label>
        ))}
      </div>
      {period === 'dates' && (
        <div className="mt-2 flex flex-wrap gap-3">
          <FormField id="trial-from" label="Dal" info={INFO.from} error={undefined}>
            {(field) => (
              <input {...field} type="date" className={FORM_CONTROL} {...register('from')} />
            )}
          </FormField>
          <FormField id="trial-to" label="Al" info={INFO.to} error={undefined}>
            {(field) => (
              <input {...field} type="date" className={FORM_CONTROL} {...register('to')} />
            )}
          </FormField>
        </div>
      )}
    </Card>
  );
};
