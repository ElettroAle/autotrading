import type { ReactNode } from 'react';
import { Controller, type UseFormReturn } from 'react-hook-form';

import { Card } from '@/components/ui/card';
import { AssetPicker } from '@/components/ui/form/asset-picker';

import type { TrialFormValues } from '../utils/trial-form';

const ASSETS_INFO = 'Gli asset della prova; senza modifiche quelli del flusso.';

type TrialChangesSectionProps = { readonly title: string; readonly children: ReactNode };

/** The closed section of what changes only for the trial: the real flow is not touched. */
export const TrialChangesSection = ({ title, children }: TrialChangesSectionProps) => (
  <Card>
    <details>
      <summary className="min-h-11 cursor-pointer font-semibold">{title}</summary>
      <div className="space-y-2 pt-2">{children}</div>
    </details>
    <p className="text-sm text-slate-600">Il flusso vero non viene toccato</p>
  </Card>
);

export const TrialAssetsField = ({ control }: Pick<UseFormReturn<TrialFormValues>, 'control'>) => (
  <Controller
    control={control}
    name="assets"
    render={({ field }) => (
      <AssetPicker
        id="trial-assets"
        info={ASSETS_INFO}
        chosen={field.value}
        onChange={field.onChange}
        error={undefined}
      />
    )}
  />
);
