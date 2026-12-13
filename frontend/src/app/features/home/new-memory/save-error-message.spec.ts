import { HttpErrorResponse } from '@angular/common/http';

import { saveErrorMessage } from './save-error-message';

function refused(status: number, code?: string): HttpErrorResponse {
  const body = code ? { error: { code, message: 'backend wording' } } : null;
  return new HttpErrorResponse({ status, error: body });
}

describe('saveErrorMessage', () => {
  it.each([
    [415, 'unsupported_file_type', /can't be saved.*PNG, JPEG, GIF or WebP.*PDF/],
    [413, 'file_too_large', /bigger than 10 MB/],
    [400, 'too_many_files', /up to 5 files/],
    [400, 'empty_memory', /Type a note or attach a file/],
  ])('explains the %i refusal "%s" in plain words', (status, code, expected) => {
    expect(saveErrorMessage(refused(status, code))).toMatch(expected);
  });

  it('explains a 422 as text that is too long', () => {
    const message = saveErrorMessage(
      new HttpErrorResponse({ status: 422, error: { detail: [{ type: 'string_too_long' }] } }),
    );

    expect(message).toMatch(/10,000 characters/);
  });

  it.each([[0], [500], [503]])('asks to try again after a status %i failure', (status) => {
    expect(saveErrorMessage(refused(status))).toBe("Couldn't save. Please try again.");
  });

  it('asks to try again for an unknown code and for non-HTTP errors', () => {
    const retry = "Couldn't save. Please try again.";

    expect(saveErrorMessage(refused(400, 'something_new'))).toBe(retry);
    expect(saveErrorMessage(new Error('offline'))).toBe(retry);
  });
});
