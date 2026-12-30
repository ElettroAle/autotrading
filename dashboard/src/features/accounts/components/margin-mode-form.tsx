import { zodResolver } from '@hookform/resolvers/zod';
import { useState } from 'react';
import { useForm } from 'react-hook-form';

import { Card } from '@/components/ui/card';
import { CommandButton } from '@/components/ui/command-button';
import { FormAlert } from '@/components/ui/form/input-field';
import { SelectField } from '@/components/ui/form/select-field';
import { showRefusal } from '@/lib/form-errors';

import type { Account } from '../api/get-accounts';
import {
  marginModeInputSchema,
  useSetMarginMode,
  type MarginModeInput,
} from '../api/set-margin-mode';
import { ACCOUNT_SETTING_INFO } from '../utils/setting-info';

// The name the API gives to the field of the request, as its refusals report it.
const MARGIN_MODE = 'margin_mode';

const MODE_LABELS = { isolated: 'Isolato', cross: 'In comune' } as const;

const CHOICES = Object.entries(MODE_LABELS).map(([value, label]) => ({ value, label }));

/**
 * How the positions of the account are guaranteed, starting from the margin in force; the API changes it only with
 * nothing open or waiting, and its reason stays at the head of the form (R6.3.6).
 */
export const MarginModeForm = ({ account }: { readonly account: Account }) => {
  const setMarginMode = useSetMarginMode(account.id);
  const [saved, setSaved] = useState<Account['margin_mode'] | undefined>(undefined);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<MarginModeInput>({
    resolver: zodResolver(marginModeInputSchema),
    defaultValues: { margin_mode: account.margin_mode },
  });

  const onSubmit = handleSubmit((input) => {
    setSaved(undefined);
    setMarginMode.mutate(input, {
      onSuccess: () => setSaved(input.margin_mode),
      onError: (error) =>
        showRefusal(error, setError, (field) => (field === MARGIN_MODE ? MARGIN_MODE : undefined)),
    });
  });

  return (
    <Card as="section" aria-label={`Margine del conto ${account.name}`} className="space-y-2">
      <h2 className="text-lg font-semibold">Margine</h2>
      <form onSubmit={(event) => void onSubmit(event)} noValidate className="space-y-3">
        <SelectField
          label="Margine delle posizioni"
          info={ACCOUNT_SETTING_INFO.marginMode}
          placeholder="Scegli il margine"
          choices={CHOICES}
          error={errors.margin_mode}
          {...register(MARGIN_MODE)}
        />
        <FormAlert error={errors.root?.server} />
        <CommandButton tone="primary" type="submit" disabled={setMarginMode.isPending}>
          Salva il margine
        </CommandButton>
      </form>
      {saved !== undefined && (
        <p role="status" className="text-green-800">
          Margine del conto: {MODE_LABELS[saved].toLowerCase()}
        </p>
      )}
    </Card>
  );
};
