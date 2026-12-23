import type { Grade } from "@/lib/api";

const ORDER: Grade[] = ["fail", "weak", "promising", "strong"];

/** Weakest first, for sorting. */
export const gradeRank = (grade: Grade) => ORDER.indexOf(grade);
