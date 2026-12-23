/** Saves one thing, says so, and answers whether it worked. */
export type Save = (path: string, body: unknown, done: string) => Promise<boolean>;
