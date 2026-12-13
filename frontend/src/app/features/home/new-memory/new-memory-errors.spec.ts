import { HttpErrorResponse } from '@angular/common/http';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { MessageService } from 'primeng/api';
import { throwError } from 'rxjs';

import { AuthSession } from '../../../core/auth/auth-session';
import { MemoriesApi } from '../memories-api';
import { MemoryLibrary } from '../memory-library';
import { NewMemory } from './new-memory';

describe('NewMemory when saving fails', () => {
  let fixture: ComponentFixture<NewMemory>;
  let compiled: HTMLElement;
  let createMemory: ReturnType<typeof vi.fn>;
  let addToast: ReturnType<typeof vi.fn>;

  beforeEach(async () => {
    createMemory = vi.fn();
    addToast = vi.fn();
    await TestBed.configureTestingModule({
      imports: [NewMemory],
      providers: [
        { provide: MemoriesApi, useValue: { createMemory } },
        { provide: MemoryLibrary, useValue: { reload: vi.fn() } },
        { provide: MessageService, useValue: { add: addToast } },
      ],
    }).compileComponents();

    localStorage.clear();
    TestBed.inject(AuthSession).saveLogin(
      { access_token: 'access-1', refresh_token: 'refresh-1' },
      'Asha',
    );
    fixture = TestBed.createComponent(NewMemory);
    await fixture.whenStable();
    compiled = fixture.nativeElement as HTMLElement;
  });

  async function fillAndRemember(): Promise<void> {
    const textarea = compiled.querySelector('textarea')!;
    textarea.value = 'Gym at 7';
    textarea.dispatchEvent(new Event('input'));
    const picker = compiled.querySelector<HTMLInputElement>('input[type="file"]')!;
    const photo = new File(['x'], 'IMG_0001.HEIC');
    Object.defineProperty(picker, 'files', { value: [photo], configurable: true });
    picker.dispatchEvent(new Event('change'));
    await fixture.whenStable();
    compiled.querySelectorAll<HTMLButtonElement>('button')[1].click();
    await fixture.whenStable();
  }

  function failWith(status: number, code?: string): void {
    const error = code ? { error: { code, message: 'x' } } : null;
    createMemory.mockReturnValue(throwError(() => new HttpErrorResponse({ status, error })));
  }

  it('shows the unsupported-file reason for a 415 and keeps text and files', async () => {
    failWith(415, 'unsupported_file_type');

    await fillAndRemember();

    expect(addToast).toHaveBeenCalledWith({
      severity: 'error',
      summary: expect.stringMatching(/isn't supported/),
    });
    expect(compiled.querySelector('textarea')!.value).toBe('Gym at 7');
    expect(compiled.querySelector('p-chip')?.textContent).toContain('IMG_0001.HEIC');
  });

  it('shows the too-long reason for a 422 and keeps text and files', async () => {
    failWith(422);

    await fillAndRemember();

    expect(addToast).toHaveBeenCalledWith({
      severity: 'error',
      summary: expect.stringMatching(/too long/),
    });
    expect(compiled.querySelector('textarea')!.value).toBe('Gym at 7');
    expect(compiled.querySelector('p-chip')?.textContent).toContain('IMG_0001.HEIC');
  });
});
