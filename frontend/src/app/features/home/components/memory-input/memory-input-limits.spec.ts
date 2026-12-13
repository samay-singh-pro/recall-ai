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

  it('refuses a HEIC photo up front with its own message and does not attach it', async () => {
    await pickFiles([new File(['x'], 'IMG_1.HEIC', { type: 'image/heic' })]);

    expect(compiled.textContent).toContain(
      '"IMG_1.HEIC" is in HEIC format, which can\'t be saved. Choose a JPEG or PNG instead.',
    );
    expect(compiled.querySelectorAll('p-chip')).toHaveLength(0);
  });

  it('refuses a HEIC photo even when the browser gives it no label', async () => {
    await pickFiles([new File(['x'], 'IMG_2.heif')]);

    expect(compiled.textContent).toContain('HEIC format');
    expect(compiled.querySelectorAll('p-chip')).toHaveLength(0);
  });

  it('refuses an SVG image, which the backend does not accept', async () => {
    await pickFiles([new File(['x'], 'logo.svg', { type: 'image/svg+xml' })]);

    expect(compiled.textContent).toContain('"logo.svg" isn\'t supported');
    expect(compiled.querySelectorAll('p-chip')).toHaveLength(0);
  });

  it('attaches a CSV whose browser label is empty', async () => {
    await pickFiles([new File(['a,b'], 'bank.csv', { type: '' })]);

    expect(compiled.querySelectorAll('p-chip')).toHaveLength(1);
    expect(compiled.textContent).not.toContain("isn't supported");
  });

  it('attaches a PDF and a JPEG that the browser labelled generically', async () => {
    await pickFiles([
      new File(['x'], 'bill.pdf', { type: 'application/octet-stream' }),
      new File(['x'], 'photo.JPG', { type: '' }),
    ]);

    expect(compiled.querySelectorAll('p-chip')).toHaveLength(2);
  });

  it('allows exactly 10,000 characters with no warning', async () => {
    await type('a'.repeat(MAX_TEXT_LENGTH));

    expect(rememberButton().disabled).toBe(false);
    expect(compiled.textContent).not.toContain('too long');
  });

  it('shows the count and disables Remember at 10,001 characters, keeping the text', async () => {
    await type('a'.repeat(MAX_TEXT_LENGTH + 1));

    expect(compiled.textContent).toContain('10,001 / 10,000');
    expect(compiled.textContent).toContain('shorten it or split it');
    expect(rememberButton().disabled).toBe(true);
    expect(compiled.querySelector('textarea')!.value).toHaveLength(MAX_TEXT_LENGTH + 1);
  });

  it('does not save over-long text when Enter is pressed', async () => {
    await type('a'.repeat(MAX_TEXT_LENGTH + 1));

    const textarea = compiled.querySelector('textarea')!;
    textarea.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));

    expect(emitted).toHaveLength(0);
  });

  it('enables Remember again once the text is shortened', async () => {
    await type('a'.repeat(MAX_TEXT_LENGTH + 1));
    await type('a'.repeat(MAX_TEXT_LENGTH));

    expect(rememberButton().disabled).toBe(false);
    expect(compiled.textContent).not.toContain('too long');
  });
});
