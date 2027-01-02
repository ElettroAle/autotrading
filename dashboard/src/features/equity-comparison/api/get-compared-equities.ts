import { useQueries, useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { apiSearchOf, type Period } from '@/components/ui/period-selector/use-period';
import { readData, useApiClient } from '@/lib/api-client';
import { pageDataQuery } from '@/lib/react-query';

// The API computes the change of each point from the first point of the period (ADR 0137); the chart needs numbers.
const changesSchema = z
  .object({
    points: z.array(z.object({ planned_at: z.string(), change_percent: z.string().nullable() })),
  })
  .transform((equity) =>
    equity.points.map((point) => ({
      plannedAt: point.planned_at,
      changePercent: point.change_percent === null ? null : Number(point.change_percent),
    })),
  );

export type ComparedEquity = z.infer<typeof changesSchema>;

const equityPath = (flowId: string, period: Period): string =>
  `/flows/${encodeURIComponent(flowId)}/equity?${apiSearchOf(period)}`;

/** The equity curve of each compared flow in the period, one query per flow on the same endpoint (ADR 0137). */
export const useComparedEquities = (flowIds: readonly string[], period: Period) => {
  const api = useApiClient();
  return useQueries({
    queries: flowIds.map((flowId) => {
      const path = equityPath(flowId, period);
      return {
        ...pageDataQuery('compared-equity', flowId, path),
        queryFn: async () =>
          readData(
            await api.GET('/flows/{flow_id}/equity', {
              params: { path: { flow_id: flowId } },
              querySerializer: () => apiSearchOf(period),
            }),
            changesSchema,
          ),
      };
    }),
  });
};

// The curve of a trial, with the name that tells it apart from the flow it is of (R4.2.4).
const trialChangesSchema = z
  .object({
    trial: z.object({ flow_name: z.string(), since: z.string(), until: z.string() }),
    equity: z.array(z.object({ at: z.string(), change_percent: z.string().nullable() })),
  })
  .transform(({ trial, equity }) => ({
    ...trial,
    points: equity.map((point) => ({
      plannedAt: point.at,
      changePercent: point.change_percent === null ? null : Number(point.change_percent),
    })),
  }));

/** The curve of each compared trial in the period, measured as those of the flows. */
export const useComparedTrialEquities = (trialIds: readonly string[], period: Period) => {
  const api = useApiClient();
  return useQueries({
    queries: trialIds.map((trialId) => ({
      ...pageDataQuery('compared-trial-equity', trialId, apiSearchOf(period)),
      queryFn: async () =>
        readData(
          await api.GET('/trials/{trial_id}', {
            params: { path: { trial_id: trialId } },
            querySerializer: () => apiSearchOf(period),
          }),
          trialChangesSchema,
        ),
    })),
  });
};

const offeredTrialsSchema = z.array(
  z.object({
    id: z.string(),
    flow_name: z.string(),
    status: z.string(),
    since: z.string(),
    until: z.string(),
  }),
);

/** The trials that can be overlapped with the flows: the completed ones, which have a curve (R4.2.4). */
export const useOfferedTrials = () => {
  const api = useApiClient();
  return useQuery({
    ...pageDataQuery('compared-trials'),
    queryFn: async () => readData(await api.GET('/trials'), offeredTrialsSchema),
    select: (trials) => trials.filter((trial) => trial.status === 'conclusa'),
  });
};
