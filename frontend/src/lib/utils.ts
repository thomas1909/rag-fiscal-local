// shadcn-style utility: combine class names with last-wins semantics.
// Mirrors `clsx` + `tailwind-merge` from the standard shadcn recipe.

import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}
