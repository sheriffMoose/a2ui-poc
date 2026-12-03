import { Message } from '@a2a-js/sdk';
import { ClientFactory, withA2AExtensions } from '@a2a-js/sdk/client';

export const AGENT_URL = 'http://localhost:10002';
export const A2UI_EXTENSION = 'https://a2ui.org/a2a-extension/a2ui/v1.0';
export const BASIC_CATALOG_ID = 'https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json';
const A2UI_MIME = 'application/a2ui+json';

const client = new ClientFactory().createFromUrl(AGENT_URL);
let contextId: string | undefined;

/** Sends text and/or A2UI messages to the agent; returns the A2UI messages from its reply. */
export async function sendToAgent(payload: { text?: string; a2ui?: object[] }): Promise<object[]> {
  const parts: object[] = [];
  if (payload.text) parts.push({ text: payload.text });
  if (payload.a2ui) parts.push({ data: payload.a2ui, metadata: { mimeType: A2UI_MIME } });
  const message = Message.fromJSON({
    messageId: crypto.randomUUID(),
    contextId,
    role: 'ROLE_USER',
    parts,
    extensions: [A2UI_EXTENSION],
    metadata: { a2uiRendererCapabilities: { '1.0': { supportedCatalogIds: [BASIC_CATALOG_ID] } } },
  });
  const serviceParameters = {};
  withA2AExtensions(A2UI_EXTENSION)(serviceParameters);
  const result = await (
    await client
  ).sendMessage(
    { tenant: '', message, configuration: undefined, metadata: undefined },
    { serviceParameters },
  );
  const reply = 'parts' in result ? result : result.status?.message;
  if (!reply) return [];
  contextId = reply.contextId || contextId;
  return reply.parts.flatMap((p) =>
    p.content?.$case === 'data' && p.metadata?.mimeType === A2UI_MIME
      ? (p.content.value as object[])
      : [],
  );
}
