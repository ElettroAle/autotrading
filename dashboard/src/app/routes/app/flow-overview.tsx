import { useParams } from 'react-router';

import { CurrentOpenPositions } from '@/features/flow-positions/components/current-open-positions';
import { WaitingOrders } from '@/features/flow-positions/components/waiting-orders';
import { FlowStatistics } from '@/features/flow-statistics/components/flow-statistics';
import { ForecastAccuracy } from '@/features/flow-statistics/components/forecast-accuracy';
import { EquityCurve } from '@/features/flows/components/equity-curve';
import { FlowOpening } from '@/features/flows/components/flow-opening';
import { FlowUniverse } from '@/features/flows/components/flow-universe';
import { StrategyOverview } from '@/features/flows/components/strategy-overview';
import { LastDecision } from '@/features/last-decision/components/last-decision';

/**
 * The tab Panoramica: results, then the equity curve of the period right after them (R6.5.7, ADR
 * grafico-prima-degli-asset-nella-panoramica); for a classic flow its strategy, the automatic universe of the assets and
 * the last decision of the agent whatever the period, with the ranking of its last cycle (R7.1.1, R7.2.4, R6.5.4,
 * R7.2.5); then statistics and error of the forecasts of the period, the positions held now and the orders at limit
 * still waiting (R6.4.3, R3.6.1, R1.5.7).
 */
export const FlowOverviewRoute = () => {
  const { flowId = '' } = useParams();
  return (
    <>
      <FlowOpening flowId={flowId} />
      <EquityCurve flowId={flowId} />
      <StrategyOverview flowId={flowId} />
      <FlowUniverse flowId={flowId} />
      <LastDecision flowId={flowId} />
      <FlowStatistics flowId={flowId} />
      <ForecastAccuracy flowId={flowId} />
      <CurrentOpenPositions flowId={flowId} />
      <WaitingOrders flowId={flowId} />
    </>
  );
};
