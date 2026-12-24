/** The person's own choice of columns for one list. */
export interface Saved {
  order: string[];
  hidden: string[];
  width: Record<string, number>;
}
export const NARROWEST = 48;

/** The person's own columns, kept as one string. A damaged one counts as none. */
export function readColumns(text: string): Saved {
  try {
    const v = JSON.parse(text) as Partial<Saved>;
    const names = (x: unknown) => (Array.isArray(x) ? x.filter((n): n is string => typeof n === "string") : []);
    const width = Object.fromEntries(Object.entries(v.width ?? {}).filter(([, w]) => typeof w === "number" && w >= NARROWEST));
    return { order: names(v.order), hidden: names(v.hidden), width };
  } catch {
    return { order: [], hidden: [], width: {} };
  }
}

/** The first column names the row, so it stays first. Columns added by an update keep their usual place. */
export function arrange<T extends { id: string }>(columns: T[], order: string[]): T[] {
  const [first, ...rest] = columns;
  const known = order.map((id) => rest.find((c) => c.id === id)).filter((c): c is T => !!c);
  const out = [...known];
  rest.forEach((c, i) => {
    if (!known.includes(c)) out.splice(Math.min(i, out.length), 0, c);
  });
  return first ? [first, ...out] : [];
}
