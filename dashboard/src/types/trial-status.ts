/** The statuses of a trial, as the API names them (R4.2.1). */
export const QUEUED = 'in coda';
export const RUNNING = 'in esecuzione';
export const COMPLETED = 'conclusa';

/** Whether the trial may still simulate cycles: it shows its progress and is cancelled. */
export const isOpenStatus = (status: string): boolean => status === QUEUED || status === RUNNING;
