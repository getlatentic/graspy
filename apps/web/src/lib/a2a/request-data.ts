const APP_CALLS_KEY = "appCalls";
const UNANSWERED_KEY = "unanswered";
const MODEL_CONTEXT_KEY = "modelContext";

export interface AppCallRequest {
  jsonrpc: "2.0";
  id: number;
  method: "tools/call";
  params: { name: string; arguments: Record<string, unknown> };
}

export function isAppCall(value: unknown): value is AppCallRequest {
  const call = value as Partial<AppCallRequest> | null;
  const params = call?.params;
  return (
    call?.jsonrpc === "2.0" &&
    typeof call.id === "number" &&
    call.method === "tools/call" &&
    typeof params?.name === "string" &&
    typeof params.arguments === "object" &&
    params.arguments !== null &&
    !Array.isArray(params.arguments)
  );
}

let lastId = 0;

export function appCall(
  name: string,
  args: Record<string, unknown>,
): AppCallRequest {
  lastId += 1;
  return {
    jsonrpc: "2.0",
    id: lastId,
    method: "tools/call",
    params: { name, arguments: args },
  };
}

type Part =
  | { content: { $case: "text"; value: string } }
  | { content: { $case: "data"; value: Record<string, unknown> } };

interface Beside {
  calls?: AppCallRequest[];
  unanswered?: string[];
  modelContext?: string;
}

/** The message as plain JSON parts, `{text}` and `{data}`, which the REST routes read. */
export function plainParts(
  text: string,
  { calls = [], unanswered = [], modelContext = "" }: Beside = {},
): ({ text: string } | { data: Record<string, unknown> })[] {
  const data = {
    ...(calls.length ? { [APP_CALLS_KEY]: calls } : {}),
    ...(unanswered.length ? { [UNANSWERED_KEY]: unanswered } : {}),
    ...(modelContext ? { [MODEL_CONTEXT_KEY]: modelContext } : {}),
  };
  return [{ text }, ...(Object.keys(data).length ? [{ data }] : [])];
}

export function messageParts(text: string, beside: Beside = {}): Part[] {
  return plainParts(text, beside).map((part) =>
    "text" in part
      ? { content: { $case: "text", value: part.text } }
      : { content: { $case: "data", value: part.data } },
  );
}
