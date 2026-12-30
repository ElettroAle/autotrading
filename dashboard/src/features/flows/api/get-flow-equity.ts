import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { apiSearchOf, type Period } from '@/components/ui/period-selector/use-period';
import { readData, useApiClient } from '@/lib/api-client';
import { pageDataQuery } from '@/lib/react-query';

// Amounts travel as text, so no precision is lost on the way (ADR 0018); the chart needs numbers.
const equitySchema = z
  .object({
    initial_capital: z.string().nullable(),
    points: z.array(z.object({ planned_at: z.string(), equity: z.string(), cycle: z.boolean() })),
  })
  .transform((equity) => ({
    initialCapital: equity.initial_capital === null ? null : Number(equity.initial_capital),
    points: equity.points.map((point) => ({
      plannedAt: point.planned_at,
      equity: Number(point.equity),
      cycle: point.cycle,
    })),
  }));

export type FlowEquity = z.infer<typeof equitySchema>;

// The chart of the flow draws the values between the cycles too (ADR curva-dell-equity-dettagliata-con-i-cicli-marcati).
const detailedSearchOf = (period: Period): string => `${apiSearchOf(period)}&detail=true`;

/** The path of the curve in the period, with the same periods as the statistics (ADR 0122). */
export const equityPath = (flowId: string, period: Period): string =>
  `/flows/${encodeURIComponent(flowId)}/equity?${detailedSearchOf(period)}`;

/** The equity curve of a flow of the tenant in the period: the cycles and the values between them (R2.2.8). */
export const useFlowEquity = (flowId: string, period: Period) => {
  const api = useApiClient();
  const path = equityPath(flowId, period);
  return useQuery({
    ...pageDataQuery('flow-equity', flowId, path),
    queryFn: async () =>
      readData(
        await api.GET('/flows/{flow_id}/equity', {
          params: { path: { flow_id: flowId } },
          querySerializer: () => detailedSearchOf(period),
        }),
        equitySchema,
      ),
    placeholderData: keepPreviousData,
  });
};
