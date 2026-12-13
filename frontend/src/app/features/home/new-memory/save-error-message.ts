import { HttpErrorResponse, HttpStatusCode } from '@angular/common/http';

const GENERIC_MESSAGE = "Couldn't save. Please try again.";

/** Plain wording for each reason the backend refuses a save, by its error code. */
const MESSAGES_BY_CODE: Record<string, string> = {
  unsupported_file_type:
    "One of the files can't be saved. Use a PNG, JPEG, GIF or WebP image, a PDF, or an Excel or CSV file.",
  file_too_large: 'One of the files is bigger than 10 MB. Choose a smaller file.',
  too_many_files: 'You can attach up to 5 files at once. Remove some and try again.',
  empty_memory: 'Type a note or attach a file first.',
};

const TEXT_TOO_LONG_MESSAGE =
  "Couldn't save. Please check your text: notes can be up to 10,000 characters, so shorten it or split it.";

/** Turn a failed save into a message that says what is wrong and what the user can do. */
export function saveErrorMessage(error: unknown): string {
  if (!(error instanceof HttpErrorResponse)) return GENERIC_MESSAGE;
  const code = (error.error as { error?: { code?: unknown } } | null)?.error?.code;
  if (typeof code === 'string' && code in MESSAGES_BY_CODE) return MESSAGES_BY_CODE[code];
  if (error.status === HttpStatusCode.UnprocessableEntity) return TEXT_TOO_LONG_MESSAGE;
  return GENERIC_MESSAGE;
}
