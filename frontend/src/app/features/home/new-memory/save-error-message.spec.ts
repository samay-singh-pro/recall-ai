import { HttpErrorResponse } from '@angular/common/http';

import { GENERIC_SAVE_ERROR, saveErrorMessage } from './save-error-message';

function serverError(status: number, code?: string): HttpErrorResponse {
  const error = code ? { error: { code, message: 'internal wording' } } : null;
  return new HttpErrorResponse({ status, error });
}

describe('saveErrorMessage', () => {
  it.each([
    ['unsupported_file_type', 415, /isn't supported/],
    ['file_too_large', 413, /too large/],
    ['too_many_files', 422, /Too many files/],
    ['empty_memory', 422, /nothing to save/],
  ])('explains %s', (code, status, expected) => {
    expect(saveErrorMessage(serverError(status, code))).toMatch(expected);
  });

  it('says the note is too long for a 422 without a known code', () => {
    expect(saveErrorMessage(serverError(422))).toMatch(/too long.*10,000/);
  });

  it('falls back to the generic text for other failures', () => {
    expect(saveErrorMessage(serverError(500))).toBe(GENERIC_SAVE_ERROR);
    expect(saveErrorMessage(new Error('offline'))).toBe(GENERIC_SAVE_ERROR);
  });
});
