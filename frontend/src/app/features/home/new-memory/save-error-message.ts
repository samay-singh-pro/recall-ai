import { HttpErrorResponse } from '@angular/common/http';

export const GENERIC_SAVE_ERROR = "Couldn't save. Please try again.";

const HTTP_UNPROCESSABLE = 422;

const MESSAGES_BY_CODE: Record<string, string> = {
  unsupported_file_type:
    "A file isn't supported. Use pictures, PDFs or spreadsheets (Excel or CSV).",
  file_too_large: 'A file is too large. Remove it or use one under 10 MB.',
  too_many_files: 'Too many files. You can attach up to 5 at once.',
  empty_memory: 'There is nothing to save. Add some text or a file.',
};
const TEXT_TOO_LONG = 'Your note is too long. Shorten it to 10,000 characters or fewer.';

/** Turn a failed save into a plain sentence saying what is wrong and what to do. */
export function saveErrorMessage(error: unknown): string {
  if (!(error instanceof HttpErrorResponse)) return GENERIC_SAVE_ERROR;
  const code = (error.error as { error?: { code?: unknown } } | null)?.error?.code;
  if (typeof code === 'string' && code in MESSAGES_BY_CODE) return MESSAGES_BY_CODE[code];
  if (error.status === HTTP_UNPROCESSABLE) return TEXT_TOO_LONG;
  return GENERIC_SAVE_ERROR;
}
