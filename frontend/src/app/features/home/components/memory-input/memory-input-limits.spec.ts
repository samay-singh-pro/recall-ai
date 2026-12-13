import { ComponentFixture, TestBed } from '@angular/core/testing';

import { MemoryDraft } from '../../memory-draft';
import { MAX_TEXT_LENGTH, MemoryInput } from './memory-input';

describe('MemoryInput limits', () => {
  let fixture: ComponentFixture<MemoryInput>;
  let compiled: HTMLElement;
  let emitted: MemoryDraft[];

  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [MemoryInput] }).compileComponents();
    fixture = TestBed.createComponent(MemoryInput);
    emitted = [];
    fixture.componentInstance.remember.subscribe((draft) => emitted.push(draft));
    await fixture.whenStable();
    compiled = fixture.nativeElement as HTMLElement;
  });

  async function type(text: string): Promise<void> {
    const textarea = compiled.querySelector('textarea')!;
    textarea.value = text;
    textarea.dispatchEvent(new Event('input'));
    await fixture.whenStable();
  }

  async function pickFiles(files: File[]): Promise<void> {
    const picker = compiled.querySelector<HTMLInputElement>('input[type="file"]')!;
    Object.defineProperty(picker, 'files', { value: files, configurable: true });
    picker.dispatchEvent(new Event('change'));
    await fixture.whenStable();
  }

  function rememberButton(): HTMLButtonElement {
    return compiled.querySelectorAll<HTMLButtonElement>('button')[1];
  }

  it('allows a note of exactly the limit', async () => {
    await type('a'.repeat(MAX_TEXT_LENGTH));

    expect(compiled.querySelector('[role="alert"]')).toBeNull();
    expect(rememberButton().disabled).toBe(false);
  });

  it('says how far over the limit a note is and disables Remember, keeping the text', async () => {
    const text = 'a'.repeat(12_000);
    await type(text);

    const alert = compiled.querySelector('[role="alert"]')!;
    expect(alert.textContent).toContain('12,000 / 10,000');
    expect(alert.textContent).toContain('2,000 characters');
    expect(rememberButton().disabled).toBe(true);
    expect(compiled.querySelector('textarea')!.value).toBe(text);
    rememberButton().click();
    expect(emitted).toEqual([]);
  });

  it('flags a note one character over the limit', async () => {
    await type('a'.repeat(MAX_TEXT_LENGTH + 1));

    expect(compiled.querySelector('[role="alert"]')!.textContent).toContain('1 characters');
    expect(rememberButton().disabled).toBe(true);
  });

  it('enables Remember again once the note is shortened', async () => {
    await type('a'.repeat(MAX_TEXT_LENGTH + 1));
    await type('a'.repeat(MAX_TEXT_LENGTH));

    expect(compiled.querySelector('[role="alert"]')).toBeNull();
    expect(rememberButton().disabled).toBe(false);
  });

  it('attaches an iPhone photo whose type label is empty', async () => {
    await pickFiles([new File(['x'], 'IMG_0001.HEIC')]);

    expect(compiled.querySelector('p-chip')?.textContent).toContain('IMG_0001.HEIC');
    expect(compiled.textContent).not.toContain("isn't supported");
  });

  it('lets the picker offer HEIC photos', () => {
    const picker = compiled.querySelector<HTMLInputElement>('input[type="file"]')!;

    expect(picker.accept).toContain('.heic');
    expect(picker.accept).toContain('.heif');
  });
});
