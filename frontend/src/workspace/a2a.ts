import { Message } from '@a2a-js/sdk';
import { ClientFactory, withA2AExtensions } from '@a2a-js/sdk/client';

// Without trailing slashes, so `${url}/...` never makes `//`.
export const ORCHESTRATOR_URL = (
  import.meta.env.VITE_ORCHESTRATOR_URL ?? 'http://localhost:8000/aml/orchestrator'
).replace(/\/+$/, '');
const A2UI_EXTENSION = 'https://a2ui.org/a2a-extension/a2ui/v1.0';
const BASIC_CATALOG_ID = 'https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json';
const AML_CATALOG_ID = 'https://a2ui-poc.local/catalogs/aml/v1/catalog.json';
const A2UI_MIME = 'application/a2ui+json';

let client: ReturnType<ClientFactory['createFromUrl']> | undefined;
let contextId: string | undefined;

export type Reply = { a2ui: object[]; text: string };
type Part = Message['parts'][number];

const read = (parts: Part[]): Reply => ({
  // A part's data is an array of A2UI messages (spec) or a single message.
  a2ui: parts.flatMap((p) =>
    p.content?.$case === 'data' && p.metadata?.mimeType === A2UI_MIME
      ? [p.content.value as object | object[]].flat()
      : [],
  ),
  text: parts.flatMap((p) => (p.content?.$case === 'text' ? [p.content.value] : [])).join(' '),
});

/** Streams text and/or A2UI messages to the orchestrator; calls onReply for each event's parts. */
export async function streamToOrchestrator(
  payload: { text?: string; a2ui?: object[] },
  onReply: (reply: Reply) => void,
): Promise<void> {
  // Trailing slash: the card path resolves relative to it, so an /aml/orchestrator prefix is kept.
  client ??= new ClientFactory().createFromUrl(`${ORCHESTRATOR_URL}/`);
  const parts: object[] = [];
  if (payload.text) parts.push({ text: payload.text });
  if (payload.a2ui) parts.push({ data: payload.a2ui, metadata: { mimeType: A2UI_MIME } });
  const message = Message.fromJSON({
    messageId: crypto.randomUUID(),
    contextId,
    role: 'ROLE_USER',
    parts,
    extensions: [A2UI_EXTENSION],
    metadata: {
      a2uiRendererCapabilities: {
        '1.0': { supportedCatalogIds: [BASIC_CATALOG_ID, AML_CATALOG_ID] },
      },
    },
  });
  const serviceParameters = {};
  withA2AExtensions(A2UI_EXTENSION)(serviceParameters);
  const stream = (await client).sendMessageStream(
    { tenant: '', message, configuration: undefined, metadata: undefined },
    { serviceParameters },
  );
  for await (const event of stream) {
    const p = event.payload;
    const msg =
      p?.$case === 'message'
        ? p.value
        : p?.$case === 'task'
          ? p.value.status?.message
          : p?.$case === 'statusUpdate'
            ? p.value.status?.message
            : undefined;
    if (msg) contextId = msg.contextId || contextId;
    const replyParts = [
      ...(p?.$case === 'artifactUpdate' ? (p.value.artifact?.parts ?? []) : []),
      ...(p?.$case === 'task' ? p.value.artifacts.flatMap((a) => a.parts) : []),
      ...(msg?.parts ?? []),
    ];
    if (replyParts.length) onReply(read(replyParts));
  }
}
