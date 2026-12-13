import { HttpErrorResponse } from '@angular/common/http';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { MessageService } from 'primeng/api';
import { throwError } from 'rxjs';

import { AuthSession } from '../../../core/auth/auth-session';
import { MemoriesApi } from '../memories-api';
import { MemoryLibrary } from '../memory-library';
import { NewMemory } from './new-memory';

describe('NewMemory after a failed save', () => {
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

  it('keeps the text and files, shows the real reason and lets Remember be pressed again', async () => {
    createMemory.mockReturnValue(
      throwError(
        () =>
          new HttpErrorResponse({
            status: 415,
            error: { error: { code: 'unsupported_file_type', message: 'x' } },
          }),
      ),
    );
    const textarea = compiled.querySelector('textarea')!;
    textarea.value = 'My long note';
    textarea.dispatchEvent(new Event('input'));
    const picker = compiled.querySelector<HTMLInputElement>('input[type="file"]')!;
    Object.defineProperty(picker, 'files', {
      value: [new File(['a,b'], 'bank.csv')],
      configurable: true,
    });
    picker.dispatchEvent(new Event('change'));
    await fixture.whenStable();

    compiled.querySelectorAll<HTMLButtonElement>('button')[1].click();
    await fixture.whenStable();

    expect(createMemory).toHaveBeenCalledOnce();
    expect(addToast).toHaveBeenCalledWith({
      severity: 'error',
      summary: expect.stringContaining("can't be saved"),
    });
    expect(compiled.querySelector('textarea')!.value).toBe('My long note');
    expect(compiled.querySelectorAll('p-chip')).toHaveLength(1);
    expect(compiled.querySelectorAll<HTMLButtonElement>('button')[1].disabled).toBe(false);
  });
});
