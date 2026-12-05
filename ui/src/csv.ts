// Small helpers for the Layers page's forms, which work from a CSV file's column names.

/** Text as a table or column name: lowercase letters, digits and underscores. */
export function plainName(text: string): string {
  const name = text
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  return (/^[a-z]/.test(name) ? name : `c_${name}`).slice(0, 50);
}

/** The column names in a CSV file's first line. */
export function headerColumns(text: string): string[] {
  const cells: string[] = [];
  let cell = "";
  let quoted = false;
  const input = text.replace(/^﻿/, "");
  for (let i = 0; i < input.length; i++) {
    const char = input[i];
    if (quoted) {
      if (char !== '"') cell += char;
      else if (input[i + 1] === '"') {
        cell += '"';
        i++;
      } else quoted = false;
    } else if (char === '"') quoted = true;
    else if (char === ",") {
      cells.push(cell);
      cell = "";
    } else if (char === "\n" || char === "\r") break;
    else cell += char;
  }
  cells.push(cell);
  return cells.map((value) => value.trim()).filter((value) => value !== "");
}
