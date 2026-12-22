"use client";

export const percent = (v: number | null) => (v === null ? "" : String(Number((v * 100).toFixed(2))));

export const fraction = (s: string) => (s === "" ? null : Number(s) / 100);
