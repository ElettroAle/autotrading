type CutoffWarningProps = { readonly warning: string | null | undefined };

/** What the cutoff of the model says of a trial: tainted, or unknown (R4.2.5). Nothing for a classic strategy. */
export const CutoffWarning = ({ warning }: CutoffWarningProps) =>
  warning == null ? null : <p className="text-sm font-medium text-amber-900">{warning}</p>;
