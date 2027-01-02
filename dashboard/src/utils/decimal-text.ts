/** A number as the user types it, «0,5», as the API reads it. */
export const decimalOf = (text: string): string => text.trim().replace(',', '.');

export const isBlank = (text: string): boolean => text.trim() === '';
