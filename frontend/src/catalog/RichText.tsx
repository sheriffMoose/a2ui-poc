import { useEffect, useId } from 'react';
import { Label } from '@heroui/react';
import { EditorContent, useEditor, useEditorState } from '@tiptap/react';
import Document from '@tiptap/extension-document';
import Paragraph from '@tiptap/extension-paragraph';
import Text from '@tiptap/extension-text';
import Bold from '@tiptap/extension-bold';
import Italic from '@tiptap/extension-italic';
import { BulletList, ListItem, OrderedList } from '@tiptap/extension-list';
import { UndoRedo } from '@tiptap/extensions';
import { Markdown } from '@tiptap/markdown';
import { SymbolIcon } from './icons';

/**
 * A Markdown rich-text field (`richText: true` on a TextField). The schema has only paragraphs,
 * bold, italic and lists, so links, images, headings, code and raw HTML (typed or pasted) cannot
 * enter it; the value in and out is a Markdown string, never HTML.
 */
export function RichText({
  label,
  value,
  onChange,
  invalid,
}: {
  label?: string;
  value: string;
  onChange: (markdown: string) => void;
  invalid?: boolean;
}) {
  const labelId = useId();
  const editor = useEditor({
    extensions: [Document, Paragraph, Text, Bold, Italic, BulletList, OrderedList, ListItem,
      UndoRedo, Markdown], // prettier-ignore
    content: value,
    contentType: 'markdown',
    editorProps: {
      attributes: {
        role: 'textbox',
        'aria-multiline': 'true',
        'aria-labelledby': labelId,
        class: 'a2-richtext__area',
      },
    },
    onUpdate: ({ editor }) => onChange(editor.isEmpty ? '' : editor.getMarkdown()),
  });
  // Outside changes (Cancel's restore, a server reset) replace the content.
  useEffect(() => {
    if (editor && !editor.isFocused && value !== (editor.isEmpty ? '' : editor.getMarkdown()))
      editor.commands.setContent(value, { contentType: 'markdown', emitUpdate: false });
  }, [editor, value]);
  const active = useEditorState({
    editor,
    selector: ({ editor: e }) => ({
      bold: e?.isActive('bold') ?? false,
      italic: e?.isActive('italic') ?? false,
      bullet: e?.isActive('bulletList') ?? false,
      ordered: e?.isActive('orderedList') ?? false,
      undo: e?.can().undo() ?? false,
      redo: e?.can().redo() ?? false,
    }),
  });
  const chain = () => editor!.chain().focus();
  const tools = [
    ['Bold', 'format_bold', active?.bold, () => chain().toggleBold().run()],
    ['Italic', 'format_italic', active?.italic, () => chain().toggleItalic().run()],
    ['Bulleted list', 'format_list_bulleted', active?.bullet, () => chain().toggleBulletList().run()],
    ['Numbered list', 'format_list_numbered', active?.ordered, () => chain().toggleOrderedList().run()],
    ['Undo', 'undo', undefined, () => chain().undo().run(), !active?.undo],
    ['Redo', 'redo', undefined, () => chain().redo().run(), !active?.redo],
  ] as const; // prettier-ignore
  return (
    <div className="flex w-full flex-col gap-1">
      {label ? <Label id={labelId}>{label}</Label> : null}
      <div className="a2-richtext" data-invalid={invalid || undefined}>
        <div
          role="toolbar"
          aria-label={`${label ?? 'Text'} formatting`}
          className="flex justify-end gap-0.5"
        >
          {tools.map(([name, icon, pressed, run, disabled]) => (
            // HeroUI's button classes on a native button: mousedown must not take focus from
            // the editor (the typed text would go nowhere); Tab still reaches every tool.
            <button
              key={name}
              type="button"
              className={`button button--sm button--icon-only size-7 min-w-0 ${pressed ? 'button--tertiary' : 'button--ghost'}`}
              aria-label={name}
              aria-pressed={pressed === undefined ? undefined : pressed}
              disabled={!editor || disabled === true}
              onMouseDown={(e) => e.preventDefault()}
              onClick={run}
            >
              <SymbolIcon name={icon} className="text-base" />
            </button>
          ))}
        </div>
        <EditorContent editor={editor} />
      </div>
    </div>
  );
}
