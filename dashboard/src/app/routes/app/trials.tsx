import { useParams } from 'react-router';

import { DashboardLayout } from '@/components/layouts/dashboard-layout';
import { paths } from '@/config/paths';
import { NewTrial } from '@/features/trials/components/new-trial';
import { TrialComparison } from '@/features/trials/components/trial-comparison';
import { TrialResult } from '@/features/trials/components/trial-result';
import { TrialsList } from '@/features/trials/components/trials-list';

export const TrialsRoute = () => (
  <DashboardLayout title="Prove">
    <TrialsList />
  </DashboardLayout>
);

export const NewTrialRoute = () => (
  <DashboardLayout title="Nuova prova" backTo={paths.trials.getHref()}>
    <NewTrial />
  </DashboardLayout>
);

export const TrialRoute = () => {
  const { trialId = '' } = useParams();
  return (
    <DashboardLayout title="Prova" backTo={paths.trials.getHref()}>
      <TrialResult trialId={trialId} />
    </DashboardLayout>
  );
};

export const TrialComparisonRoute = () => (
  <DashboardLayout title="Confronto delle prove" backTo={paths.trials.getHref()}>
    <TrialComparison />
  </DashboardLayout>
);
