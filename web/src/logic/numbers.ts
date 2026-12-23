// Words for numbers, as the old page wrote them.

/** 47.8 -> "48" */
export const whole = (v: number): string => String(Math.round(v));

/** 14.75 -> "14.8" */
export const one = (v: number): string => Number(v).toFixed(1);

/** 10225 -> "10,225" */
export const thousands = (v: number): string => Number(v).toLocaleString("en-IN");
