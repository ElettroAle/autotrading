import { useState } from 'react';

import { HOUR_MS } from '@/utils/durations';

/**
 * The start of the hour running when the page opened: what is counted back from it is wholly past, and the minutes that
 * pass change no query of the page (ADR intervallo-delle-liste-fissato-alla-scelta-del-periodo).
 */
export const useFixedHour = (): number => {
  const [hour] = useState(() => Math.floor(Date.now() / HOUR_MS) * HOUR_MS);
  return hour;
};
