import type { CallToolResult } from "@modelcontextprotocol/client";
import {
  AppBridge,
  PostMessageTransport,
  type McpUiHostContext,
} from "@modelcontextprotocol/ext-apps/app-bridge";
import type { TutorCard } from "@/lib/a2a/reply-data";
import { callOrKeep } from "@/lib/mcp/outbox";
import { sandboxAddress } from "@/lib/mcp/sandbox";
import { HOST_INFO, uiView } from "@/lib/mcp/server";
import {
  CONTEXTS_PER_WINDOW,
  contextText,
  MESSAGES_PER_WINDOW,
  messageText,
  RateLimit,
} from "./view-requests";

export interface ViewHost {
  /** Defaults to the server, kept to send later while it cannot be reached. */
  callTool?: (
    name: string,
    args: Record<string, unknown>,
  ) => Promise<CallToolResult>;
  /** A call as it arrives from the view, before the server has answered it. */
  toolCalling?: (name: string, args: Record<string, unknown>) => void;
  toolCalled: (
    name: string,
    args: Record<string, unknown>,
    result: CallToolResult,
  ) => void;
  /** The view's ui/message; false while another turn runs. */
  message: (text: string) => boolean;
  /** What the view last asked to keep in the tutor's context; empty clears it. */
  keepContext?: (text: string) => void;
  /** The view's ui/open-link to a place in the app, which the host follows only if it is one it
   * knows: the learner leaves the chat by pressing the view's button, never otherwise. */
  open?: (url: string) => void;
}

export const VIEW_MAX_HEIGHT = 2000;
// A view that does not answer teardown is not waited for past this.
const TEARDOWN_MS = 500;
const PROXY_READY = "ui/notifications/sandbox-proxy-ready";

/** What a view may send the host: text messages, and context as text or structured content. */
const HOST_CAPABILITIES = {
  openLinks: {},
  serverTools: {},
  logging: {},
  message: { text: {} },
  updateModelContext: { text: {}, structuredContent: {} },
};

/** What the host tells a view about its surroundings; the view's colours follow `theme`. */
export function hostContextFor(
  locale: string,
  theme: "light" | "dark",
): McpUiHostContext {
  return {
    theme,
    platform: "web",
    locale,
    displayMode: "inline",
    availableDisplayModes: ["inline"],
    containerDimensions: { maxHeight: VIEW_MAX_HEIGHT },
  };
}

/** Tells an open view what changed about its surroundings. A view already torn down is not an error: the send is dropped, not left as a rejected promise. */
export function tellHostContext(
  bridge: AppBridge,
  changed: McpUiHostContext,
): void {
  Promise.resolve()
    .then(() => bridge.sendHostContextChange(changed))
    .catch(() => undefined);
}

/** `host` is read as each message arrives, so it can change. */
export function bridgeTo(
  frame: HTMLIFrameElement,
  host: () => ViewHost,
  context: McpUiHostContext,
): AppBridge {
  const bridge = new AppBridge(null, HOST_INFO, HOST_CAPABILITIES, {
    hostContext: context,
  });
  const messages = new RateLimit(MESSAGES_PER_WINDOW);
  const contexts = new RateLimit(CONTEXTS_PER_WINDOW);
  bridge.oncalltool = async ({ name, arguments: args = {} }) => {
    host().toolCalling?.(name, args);
    const call = host().callTool ?? callOrKeep;
    const result = await call(name, args);
    if (!result.isError) host().toolCalled(name, args, result);
    return result;
  };
  bridge.onmessage = async ({ content }) => {
    messages.take();
    return host().message(messageText(content)) ? {} : { isError: true };
  };
  bridge.onupdatemodelcontext = async (params) => {
    contexts.take();
    host().keepContext?.(contextText(params));
    return {};
  };
  bridge.onopenlink = async ({ url }) => {
    if (/^https?:\/\//.test(url))
      window.open(url, "_blank", "noopener,noreferrer");
    else host().open?.(url);
    return {};
  };
  bridge.onsizechange = ({ height }) => {
    if (height !== undefined) frame.style.height = `${Math.ceil(height)}px`;
  };
  bridge.onloggingmessage = (params) => console.info("[view]", params);
  return bridge;
}

function unlessAborted<T>(
  promise: Promise<T>,
  signal: AbortSignal,
): Promise<T> {
  signal.throwIfAborted();
  return Promise.race([
    promise,
    new Promise<never>((_, reject) =>
      signal.addEventListener("abort", () => reject(signal.reason), {
        once: true,
      }),
    ),
  ]);
}

function proxyReady(frame: HTMLIFrameElement, signal: AbortSignal) {
  return new Promise<void>((resolve) => {
    const heard = ({ source, data }: MessageEvent) => {
      if (source === frame.contentWindow && data?.method === PROXY_READY) {
        window.removeEventListener("message", heard);
        resolve();
      }
    };
    window.addEventListener("message", heard, { signal });
  });
}

/** MCP Apps' order: proxy frame, view document, then once initialised the
    tool's input and result. The view opens in its build's sandbox. */
export async function showView(
  frame: HTMLIFrameElement,
  bridge: AppBridge,
  card: TutorCard,
  signal: AbortSignal,
): Promise<void> {
  const view = await unlessAborted(uiView(card.resourceUri), signal);
  const ready = proxyReady(frame, signal);
  frame.src = sandboxAddress(view.sandbox);
  await unlessAborted(ready, signal);

  const initialized = new Promise<void>((resolve) => {
    bridge.oninitialized = () => resolve();
  });
  const proxy = frame.contentWindow!;
  await bridge.connect(new PostMessageTransport(proxy, proxy));
  await bridge.sendSandboxResourceReady(view);
  await unlessAborted(initialized, signal);
  await bridge.sendToolInput({ arguments: card.toolInput });
  await bridge.sendToolResult(card.toolResult);
}

export async function closeView(bridge: AppBridge): Promise<void> {
  await Promise.race([
    bridge.teardownResource({}).catch(() => undefined),
    new Promise((resolve) => setTimeout(resolve, TEARDOWN_MS)),
  ]);
  await bridge.close();
}
