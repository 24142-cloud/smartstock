/**
 * CSV for Excel / LibreOffice in French: `;` separators, decimal comma, CRLF line ends
 * and UTF-8 with a byte order mark so accents open correctly.
 */

/** A cell: quoted when it contains a separator, a quote or a line break. */
export function cell(value: string): string {
  return /[";\n\r]/.test(value) ? `"${value.replaceAll('"', '""')}"` : value;
}

/**
 * A text typed by a user (name, reference, comment…): one that starts like a formula
 * (`=`, `+`, `-`, `@`, tab, carriage return) gets a leading apostrophe, so Excel and
 * LibreOffice show it as text instead of running it (CSV injection).
 */
export function text(value: string): string {
  return cell(/^\s*[=+\-@\t\r]/.test(value) ? `'${value}` : value);
}

/** "1234.50" → "1234,50": the decimal comma French spreadsheets expect. */
export function decimal(value: string): string {
  return value.replace(".", ",");
}

/** The header and rows joined into the file content. */
export function toCsv(header: string[], rows: string[][]): string {
  return `\ufeff${[header, ...rows].map((row) => row.join(";")).join("\r\n")}\r\n`;
}

/** Saves `content` as a file from the browser. */
export function downloadFile(content: string, filename: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
