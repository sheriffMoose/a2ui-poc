import { useState } from 'react';
import { afterEach, expect, it } from 'vitest';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import type { Editor } from '@tiptap/react';
import { RichText } from './catalog/RichText';

afterEach(cleanup);

function setup(initial = '') {
  const values: string[] = [];
  function Field() {
    const [value, setValue] = useState(initial);
    return (
      <RichText
        label="Notes"
        value={value}
        onChange={(v) => {
          values.push(v);
          setValue(v);
        }}
      />
    );
  }
  const view = render(<Field />);
  // Tiptap hangs the editor on its DOM node; jsdom can't type into contenteditable.
  const editor = () =>
    (view.container.querySelector('.ProseMirror') as unknown as { editor: Editor }).editor;
  return { ...view, values, editor };
}

it('bold typed with the toolbar comes out as Markdown', async () => {
  const { getByRole, values, editor } = setup();
  await waitFor(() => expect(editor()).toBeTruthy());
  fireEvent.click(getByRole('button', { name: 'Bold' }));
  editor().commands.insertContent('x');
  await waitFor(() => expect(values.at(-1)).toBe('**x**'));
  expect(getByRole('button', { name: 'Bold' }).getAttribute('aria-pressed')).toBe('true');
  expect(values.join('')).not.toContain('<');
});

it('pasted links and images leave no link or image in the value', async () => {
  const { values, editor } = setup();
  await waitFor(() => expect(editor()).toBeTruthy());
  editor().view.pasteHTML(
    '<p>see <a href="http://evil.test/">this</a> <img src="http://evil.test/a.png" alt="x"> <b>now</b></p><h1>Big</h1>',
  );
  await waitFor(() => expect(values.at(-1)).toContain('**now**'));
  const md = values.at(-1)!;
  expect(md).toContain('this');
  expect(md).not.toMatch(/http|!\[|\]\(|<|#/);
});

it('takes Markdown in, including lists', async () => {
  const { container } = setup('- one\n- **two**');
  await waitFor(() => expect(container.querySelectorAll('.ProseMirror li')).toHaveLength(2));
  expect(container.querySelector('.ProseMirror strong')?.textContent).toBe('two');
});

it('a literal <tag> typed as text is escaped, so the server never sees a tag', async () => {
  const { values, editor } = setup();
  await waitFor(() => expect(editor()).toBeTruthy());
  editor().commands.insertContent({ type: 'text', text: 'see <b>x</b> and 3 < 4' });
  await waitFor(() => expect(values.at(-1)).toContain('3'));
  expect(values.at(-1)).not.toMatch(/<[a-zA-Z/!]/); // the server's HTML-tag rule
});
