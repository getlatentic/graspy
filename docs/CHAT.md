# The tutor chat

How one chat turn runs, from the learner's tap to the words on screen, and what keeps it from being lost. It reads the code on `main`. Where a fact lives only in a deployment (a dashboard value, a secret, live behaviour) it says so. The deeper pages are linked, not repeated: [Durable turns](DURABLE_TURN.md), [What a cut connection loses](CHAT_TURN_LOSS.md), [API](API.md), [Security](SECURITY.md), [Tool results](TOOL_RESULTS.md), [Tutor guards](TUTOR_GUARDS.md), [Answer gate](ANSWER_GATE.md), [MCP Apps compliance](MCP_APPS_COMPLIANCE.md), [State machines](STATE_MACHINES.md) and [Specs](specs/README.md).

Paths are from the repository root. `server/` stands for `apps/server/src/app/` and `web/` for `apps/web/src/`.

## 1. Overview

```mermaid
flowchart LR
    U([Learner]) --> P["Web chat<br/>/app/learn/ask"]
    P -->|"REST start, then WebSocket or SSE follow"| W
    P -.->|"JSON-RPC /a2a: the fallback"| W
    P -->|"MCP /mcp: card views and their taps"| W
    subgraph W["Cloudflare Python Worker: one FastAPI app"]
        R["REST /api/chats<br/>A2A executor<br/>MCP server"]
        DO["ChatTurn Durable Object<br/>its alarm runs the turn"]
        T["DSPy ReAct tutor"]
    end
    R -->|"turn.started, then wake"| DO
    DO --> T
    T --> M[["gpt-oss-120b<br/>Bedrock or Workers AI<br/>lm15 over httpx"]]
    R & DO & T --> L[("D1 chat log<br/>chat_event")]
    T --> C[("Durable Objects<br/>conversations, learner records")]
```

One turn is one message from the learner and the tutor's answer. The tutor is a DSPy ReAct agent: at each step it calls a tool or answers. The model is gpt-oss-120b on Bedrock (`LLM_HOST=bedrock`, the default) or on Workers AI (`workers-ai`), called through DSPy's own engine, lm15, over an httpx transport. There is no LiteLLM (`server/llm/client.py`, `server/llm/hosts.py`; [Architecture](ARCHITECTURE.md#workers-runtime-rules)). R2 holds voice recordings and the teacher's audio, and the text chat never touches it.

### Two ways to run a turn

| | Durable turn (REST) | A2A fallback |
|---|---|---|
| Start | `POST /api/chats/{chat}/turns` | `message/stream` JSON-RPC at `/a2a` |
| Who runs the tutor | The chat's `ChatTurn` Durable Object, in an alarm | The request that carries the stream |
| Follow | WebSocket, or server-sent events, from a cursor | The same A2A stream |
| A dropped connection | The turn is in the log; the page follows again | The SDK keeps consuming after the client leaves, but a retry is a new turn |
| The isolate dies | The watchdog alarm resumes the turn | The turn is lost |
| Needs | `DURABLE_TURNS=on`, `CHAT_LOG=on`, the `CHAT_TURNS` binding | Nothing |

**Which one the web uses.** `askTurn` (`web/lib/chat-turn/ask.ts`) takes the REST path while `server.keepsTurns` is true. A server that keeps no turns answers `404` with code `turns_unavailable` (`app.state.turns is None`, `server/api/chat_routes.py`). The page then catches `TurnsUnavailable`, sets `keepsTurns` to false for the life of the page and asks over A2A with `askAgent` (`web/lib/a2a/client.ts`). So the path follows the server's configuration, not a build flag. By the committed `apps/server/wrangler.jsonc`, staging runs durable turns and production does not (section 6). I could not check what is deployed.

**Why.** [CHAT_TURN_LOSS.md](CHAT_TURN_LOSS.md) measured that a dropped stream does not stop the turn, so the web's retry (a new message id in the same conversation) saved the exchange twice in 10 of 10 runs. It also found, from the code and the [TLA+ spec](specs/README.md) and not by measurement, that a turn cut off before the model finishes leaves nothing, because the exchange is appended when the model ends. The durable path writes the turn before work starts, resumes it from the log and keeps the exchange once per turn id.

## 2. Frontend

### Routes

| Route | What it is |
|---|---|
| `/chat`, `/app/chat` | Redirect to `/app/learn/ask` (`web/app/chat-link.ts`) |
| `/app/learn/ask` | The chat hub (`web/app/learn/ask-page`) |
| `/app/learn/ask/general`, `/ask/subject/:subjectSlug`, `/ask/:subject/:topicIndex` | One chat each, for a general, subject or topic scope (`web/features/learn/lib/chat-targets.ts`, page `web/app/learn/chat-page`) |
| `/try` | The public link to the chat: a redirect to `/app/learn/ask/general` once the device is ready to chat (`web/app/try-link.ts`). `/app/learn/ask/try`, the older address, leads to it |

**One chat for everyone.** A visitor who has not signed in, an account's learner and the pane beside a lesson all show `ChatView` under the same routes and the same shell. What differs is the session the requests go under, and so what the server lets the chat do. Nothing in the web gates the chat: the Ask tab, the ask bar at the foot of a lesson, the pane beside a lesson on a wide screen, and the topic and subject chats are the same for both. An account with no learner chosen is asked to choose one (`web/features/learn/hooks/use-learner-chosen.ts`), and the chat or lesson it asked for is remembered and opened afterwards.

**What a visitor with no account has.**

- The chat runs under a **visitor session**: it names a random visitor id and no device or learner (`web/lib/api/visitor-session.ts`, `web/lib/try-visitor.ts`). `chatTokens` and `fetchForChat` (`web/lib/api/chat-session.ts`) choose it for the chat's own requests while nobody is signed in, and the account's session once someone is. Everything else (plans, lessons, the learner's record, the MCP views) goes under the device's session, as for any device.
- The session is minted once, before the chat shows, after a Cloudflare Turnstile check (`web/features/learn/components/visitor-check.tsx`, `web/lib/challenge/`; [Security](SECURITY.md#visitor-challenge-cloudflare-turnstile)); a renewal presents the session it replaces instead of a new check. Both the visitor session and the device session are held at once, so moving between a chat and a lesson mints neither again.
- Text only: the chat components have no voice input, and the voice pages are for accounts.
- The device makes its own plan with no subjects and no country (`readyToChat`, `web/features/learn/lib/start-chat.ts`). What the visitor says about themselves stays in the browser, and a country the device guessed is never kept as theirs: the form confirms it.
- The server counts the visitor's turns and answers `429 try_limit` past its limits (section 6). No thread sync runs for a visitor, so conversations stay on the device.

**Signing in is offered, never required.**

- A "Sign in" link sits in the chat's header, `ChatContextBar`, in the same place on every chat screen: the general chat, a subject or topic chat, and the pane beside a lesson (`web/features/account/components/sign-in-nudge.tsx`).
- A nudge (`SignInNudge`) appears at three moments with a payoff: when a lesson is finished, when a topic or course is added to the path (a message carries `metadata.signInOffer: "keep"`), and when the visitor limit is reached (`"continue"`: the refusal reads "Sign in to keep going." with a button). Each shows only while nobody is signed in.
- The first conversation of a visit says, quietly, that chats stay on this device until the visitor signs in (`ChatLog`'s `note`).
- Signing in from any of these remembers where the visitor was (`web/lib/account/chat-return.ts`): a chat under `/app/learn/ask` or a lesson, for this tab and 30 minutes, validated as a path of the app. After the sign-in the device's plan and conversations join the account's learner ([Security](SECURITY.md)), and the visitor arrives where they were.

### Modules

| Module | Job |
|---|---|
| `web/lib/chat-turn/ask.ts` | `askTurn`: start a turn, follow it, return the reply. Picks REST or A2A. Handles the learner's stop |
| `web/lib/chat-turn/rest.ts` | `startTurn` (retried up to three times, at 300, 900 and 2700 ms, with the same turn id), `stopTurn`, `TurnsUnavailable` |
| `web/lib/chat-turn/follow.ts` | `followTurn`: reads a turn to its end across connections that drop. A socket first, server-sent events after two failed opens. Back-off from 250 ms to 5 s with jitter. Shows "reconnecting" after 1.2 s down. Gives up 11 minutes after it began |
| `web/lib/chat-turn/links.ts` | `socketLink` and `eventsLink`: one connection each, from a cursor. A socket pings every 15 s and counts 40 s of silence as dead; events count 30 s of silence as dead |
| `web/lib/chat-turn/frames.ts` | `parseFrame`, and `Cursor`, which applies each frame once: it skips a seq at or below the cursor and reports a gap when `prev` is not the cursor |
| `web/lib/chat-turn/queue.ts` | Turns socket callbacks into an async generator |
| `web/lib/a2a/client.ts` | The A2A fallback (`askAgent`) on `@a2a-js/sdk`. Renews an expired token on `401`. One silent retry after a retryable failure if no words had arrived. Also the `LearnerContext` type |
| `web/lib/a2a/request-data.ts` | Builds the message parts: the text, and a data part with `appCalls`, `unanswered` and `modelContext` |
| `web/lib/a2a/reply-data.ts` | Reads the reply's data part field by field: `followUps`, `actions`, `cards`. A malformed part costs the extras, not the answer. Also the tool names the activity line knows |
| `web/lib/a2a/rpc-errors.ts` | Turns JSON-RPC and A2A error codes into the HTTP status that says whether a retry could pass |
| `web/features/learn/lib/tutor-turn.ts` | `runTurn`: the turn from the page's side. Stores the question, streams the words into a message, stores the reply with its follow-ups and card, carries out the actions, words a failure |
| `web/features/learn/hooks/use-tutor-turn.ts` | One turn in flight at a time. Holds the stop controller, the activity line and the reconnecting flag |
| `web/features/learn/hooks/use-tutor-chat.ts` | Wires the message store, threads, plan changes, the turn and the thread sync |
| `web/features/learn/hooks/use-tutor-actions.ts` | Carries out the reply's `actions` on the learner's plan. A change that clears progress waits for the learner; `add_paths` (what the learner chose on a path card) is applied at once, since the choice was the confirmation, and never takes the learner anywhere |
| `web/features/learn/lib/tutor-context.ts` | What the page tells the tutor each turn (below) |
| `web/features/learn/hooks/use-app-host.ts` | The host side of a card: keeps the view's tool calls and sends them with the next message, sends a card's answering call (`answer_details`, `answer_path`) to the server at once and last with the view's next message, keeps what the view asks to keep in the tutor's context by thread, and hands the view's `ui/open-link` to `open` |
| `web/features/learn/hooks/use-open-lesson.ts`, `lib/lesson-opening.ts` | What the Open button of a lesson card does: goes to a lesson of the app's own (any other address is not followed), with the way back to this chat and the id of the lesson the chat made, in the router's location state. It is the one way the chat leaves for a lesson |
| `web/features/learn/lib/path-card.ts` | Which path cards a newer one has replaced, and the topics a path card's answering call left out |
| `web/features/learn/lib/answering-calls.ts`, `form-answer.ts` | The tools a card answers with, and the form's answer read from the call a message carries |
| `web/features/learn/lib/card-answers.ts`, `answers-to.ts` | The one place that says whether a learner's message is the answer to a card (`answersIn`): the form's or a path card's by the answering call it carries, the subjects card's or a choice card's by its words. The card gets `_meta.answered`; the message is not shown in the chat |
| `web/features/learn/ui-apps/view-bridge.ts`, `app-frame.tsx` | `AppBridge` (MCP Apps) and the iframe that shows a card |
| `web/features/learn/ui-apps/view-requests.ts`, `model-contexts.ts` | What the host takes of a view's `ui/message` and `ui/update-model-context`: text, capped, rate-limited; each card's last context, taken by the next message |
| `web/lib/mcp/` | The `/mcp` client for the views, the sandbox address, and an outbox for calls made offline |
| `web/lib/threads/` | Thread sync with `/api/learner/threads` |
| `web/lib/chat-db.ts`, `web/lib/idb.ts` | IndexedDB (`graspy-db`), stores `chat-history` and `chat-threads` |

### What a turn sends

`startTurn` posts `{turn, parts, metadata}`. `turn` is a fresh random id for each question. The chat id is the thread's `agentContextId`, or a new random id for a thread's first turn. `parts` are `{text}` and, when there is anything, `{data: {appCalls, unanswered, modelContext}}`. `appCalls` are the calls the learner's cards made since the last message: the taps, then the card answers of messages whose turns failed (the server saves an answer only with a reply), then the message's own answer last (`callsToSend` in `answering-calls.ts`; Android's `ask/AnsweringCalls.kt` sends the same). The server keeps the newest five and takes a card's last answer as its answer. `unanswered` are the learner's earlier messages whose turns failed. `modelContext` is what the thread's cards last asked to keep in the tutor's context (`ui/update-model-context`), each card's latest, 1000 characters at most; it is forgotten once the turn succeeds, and the server uses it for that message only.

Conversations kept before cards answered by `tools/call` hold the answer as the message's words. `lib/legacy-answers.ts` reads those words, only in messages that carry no `appCalls` and only when the card they follow offered them (the form's country, a class of it, a course after school, a language it listed; the path card's topics), to show the card answered and hide the bubble; nothing reads them for the tutor or writes them.

A question is sent again in `unanswered` until any reply follows it; a card's answer is sent again in `appCalls` until a reply completes. A reply kept after a stop or a failure part way is marked `stopped` and does not count, so an answer is not lost when the connection drops after the reply began (`unansweredIn`, the same on the web and Android).

`metadata.learner` is the `LearnerContext` that `scopeContext` (`tutor-context.ts`) makes from the saved plan:

| Field | Meaning |
|---|---|
| `country`, `countryCode` | The name the model reads, and the two-letter code that finds the country's classes. Sent only once the learner has a class or a subject: before that the plan's country is a guess |
| `deviceCountry` | The device's guess (`web/lib/locale-detector.ts`), sent while the learner has not said their country. It is only where the About you form starts when the edge placed the connection nowhere |
| `language`, `gradeLevel` | From the plan |
| `emptyPlan` | True when the plan has no subjects, as for a start from the public link. The tutor is then told to ask what the learner would like to learn |
| `planId` | Files the conversation under the plan in the learner's record |
| `subjects` | Name and slug of each subject of the plan |
| `subject`, `subjectSlug`, `topic`, `topics` | The conversation's scope: a subject, or a topic of it, and the subject's topic list |

The server caps and validates every field (`LearnerContext.from_metadata`, `server/agent/context.py`). A malformed context is dropped and the learner still gets an answer. The lesson the learner has read is never taken from the page: the server reads it from the learner's record (`with_kept_lesson`).

### Cards

A reply may carry a card: an MCP Apps tool result with a `ui://graspy/...` resource. The server sends at most one per turn, the last, and the page keeps it on the message. `AppFrame` shows it in an iframe on the sandbox page of the server's origin, `/ui-sandbox/<build>/`, one per build of the views, and `AppBridge` passes messages (`web/lib/mcp/sandbox.ts`, `server/mcp/sandbox_routes.py`). A tap in a view is a tool call. It goes to `/mcp`, and is kept in the outbox while offline. `use-app-host.ts` also keeps it for the next message so the tutor is told. A choice card (`ui://graspy/choice`), the About you form (`ui://graspy/details`), the subjects card (`ui://graspy/subjects`) and a path card (`ui://graspy/path`) can be answered only while they are the last message (section 4). A path card the learner asked to have changed gives way to the card that came of it: the older one shows one line, "Replaced by the updated path.", so two are never live, and one the learner answered stays, showing what they chose. A card's button can ask the host to open a lesson of the app (`ui/open-link` with a relative path, `use-open-lesson.ts`); the page goes there only then, and the lesson page has "Back to the chat", which returns to the same chat with its history on the device. [MCP Apps compliance](MCP_APPS_COMPLIANCE.md) lists where the host departs from the standard.

### Storing conversations

- **On the device.** Threads and messages are in IndexedDB. A turn in progress is a temporary message that is not stored, and the finished reply replaces it. A failure is shown but not stored, so failures do not pile up in the history.
- **Across devices.** For a signed-in learner, `syncThreads` (`web/lib/threads/thread-sync.ts`) sends what the device has not sent and reads what changed since the last seq. It runs on start, on coming online, on returning to the tab and after each turn. The server side is `server/api/thread_routes.py`. A visitor with no account has no learner and no sync.

### Session tokens

`web/lib/api/session.ts` mints and holds the device and account tokens in `sessionStorage` (key `graspy.session`); `web/lib/api/visitor-session.ts` holds the visitor's (key `graspy.visitor-session`).

| Session | How it is minted |
|---|---|
| Device | `POST /api/session` with a random `deviceId` (`localStorage`, `graspy_device_id`) and a fingerprint hint. Refused the chat |
| Account's learner | `POST /api/session` with a Firebase ID token and `learnerId` |
| TV | Renewed from the credential a phone approved ([TV sign-in](TV_SIGN_IN.md)) |
| Visitor (no account) | `POST /api/session` with `{visitor}`, the id from `tryVisitor()`: `localStorage`, else `sessionStorage`, else memory. Used for the chat's requests only |

A token is renewed when less than five minutes of it remain, so it cannot lapse during a stream. `fetchWithSession` and `fetchForChat` send a request again once with a new token on `401`, and the A2A transport does the same. A token lasts 12 hours (`server/security/session.py`). A WebSocket cannot set `Authorization`, so the token is offered as a subprotocol (section 3).

## 3. Backend: one turn, step by step

```mermaid
flowchart TB
    A["POST /api/chats/chat/turns"] --> B["require_chat: who may chat"]
    B --> C["may_start, TurnJob, size check,<br/>count a visitor's turn"]
    C --> D["DurableObjectTurnHost.start:<br/>turn.started kept once per turn id"]
    D --> E["ChatTurn.wake: alarm now"]
    E --> F["alarm: TurnRunner.advance"]
    F --> G["Tutor.stream: text, tool.started, tool"]
    G --> H["turn.finished with the reply"]
    D -->|"returns the cursor"| I["page follows from the cursor"]
    G -->|"announce after each event"| J["frames over the sockets"]
    I --> J
    I -.-> K["GET .../events: SSE"]
```

1. **Rate budget.** `RateLimitMiddleware` (`server/security/rate_limit.py`) counts `POST /api/chats/{chat}/turns` against `AGENT_LIMITER`, as it counts `/a2a`. Reading a turn's events is under `API_LIMITER`. The WebSocket upgrade is answered by the Worker before the app's middleware, so it spends none.
2. **Who may chat** (`chat_refusal` in `server/api/chat_access.py`, used as the `ChatSession` dependency and, for `/a2a`, by the session middleware in `server/factory.py`):

   | Session | Result |
   |---|---|
   | Visitor (no account) | Served; turns counted and limited |
   | Device only (no account, no visitor) | `403 account_required` |
   | Account with no learner chosen, or a learner of another account | `409 learner_required` |
   | Account's learner with an active `service` consent | Served |
   | Account's learner without one | `403 consent_required` |
   | The consent cannot be read within 3 s | `503 consent_unavailable` |

   Stopping a turn asks for a session only, so a turn can always end.
3. **Who owns the chat** (`server/turns/access.py`). `chat_owner` is the learner's key, or `visitor:<id>`. `may_start` allows a chat that has no events, or one the owner began. `may_follow` allows only one the owner began. A chat that is another's and one that does not exist both answer `404 chat_not_found`.
4. **The job.** `start_turn` (`server/api/chat_routes.py`) takes ids of 8 to 64 letters, digits, `_` or `-`, at most four parts and a message of 1 to 2000 characters (`MAX_MESSAGE_CHARS`). It builds a `TurnJob` (`server/turns/job.py`): chat, turn, learner, owner, message, parts, metadata. `check_turn_fits` refuses a job over the log's event size (256 KiB, `server/chatlog/log.py`) with `422 turn_too_large`.
5. **Count a visitor's turn** (`anonymous_turn_refusal`, `server/api/anonymous_chat.py`), once per owner, chat and turn. A signed-in account's turn is not counted.
6. **`TurnHost.start`** (`DurableObjectTurnHost`, `server/turns/host.py`). `begin_turn` appends `turn.started {turn, job}` once per turn id (`append_once`, backed by a unique index from migration 0024) and returns its seq, the **cursor**. Sent again, the same turn id joins the turn it began. The host then calls `wake` on the chat's `ChatTurn` object. The job is in the event, so a run that begins after a restart has it.
7. **`ChatTurn` alarm** (`ChatTurnAlarm`, `server/turns/alarm.py`; the class is in `apps/server/src/worker.py`). `wake` sets the alarm to now. The alarm calls `TurnRunner.advance(chat)` until it returns `None`.
8. **`TurnRunner.advance`** (`server/turns/runner.py`; the rules are in `server/turns/rules.py`). It reads the chat's oldest unfinished turn from the log (`folded`, `server/turns/fold.py`) and asks `next_step`: stop, give up or run. Before a run it sets the **watchdog** alarm 30 s ahead, so an isolate that dies mid-run is woken to resume the turn. It appends `turn.resumed {run}`, then runs the tutor under a **120 s deadline**. If the run before left words that nothing withdrew, it first appends `round.aborted cut_off`.
9. **`Tutor.stream`** (`server/agent/tutor.py`, section 4) yields `ActionsReady`, `AnswerDelta`, `AnswerRestart`, `ToolActivity`, `ToolFinished`, `SkillLoaded` and, last, the `TutorReply`. The runner keeps them as events: `actions`, `text` (batched every 150 ms, or flushed at a tool), `tool.started`, `tool`, `skill.loaded`, and `round.aborted` with reason `rewritten`. `ActionsReady` comes first, and only when the learner's message is a path answer the server has validated: it holds the plan change (`add_paths`) so the page carries it out, and writes its note, before the tutor's words show. A run again of the turn does not keep it a second time (`actions_kept` in `fold.py`). The A2A fallback sends the same actions in a working status, in a data part under `earlyActions`, never `actions`, so no client takes it for the reply's own. The page waits at most 5 s for a plan change before it shows the words, and a change that did not finish is reported as unconfirmed. A page that does not know a frame kind moves past it. The contract (`reply-contract.json`, key `early`) holds the part and the frame as the server sends them. `Tutor.stream` itself appends the exchange (`user` and `assistant` events) once per turn id.
10. **Finish.** The runner appends `turn.finished {status: ok, reply}`. `reply` is `{answer, data}`, with the follow-ups, actions and cards in `data`. The object is told after every event (`announce`), which pushes frames to its sockets.

### Events kept in the log

`server/chatlog/kinds.py` lists the kinds. The log is the D1 table `chat_event` (migration 0023). The insert itself takes the next `seq` of the chat (`server/chatlog/log.py`).

| Kind | Written by | Sent to the page as a frame |
|---|---|---|
| `turn.started` | `begin_turn` | no |
| `turn.resumed` | the runner, once per run | yes |
| `actions`, `text`, `tool.started`, `tool`, `round.aborted` | the runner | yes |
| `skill.loaded` | the runner | no |
| `user`, `assistant` | `Tutor.stream`, through the conversation store | no |
| `turn.stop` | a stop | no |
| `tool.cancelled` | the step after a stop | yes |
| `turn.finished` | the runner, once per turn | yes (`status`, `cause`, `reply`) |
| `compaction` | the summary fold (section 5) | no |
| `imported` | the import of an older conversation (section 5) | no |

`card` and `notice` are declared in `kinds.py`. I found nothing that writes them.

### Frames and following

A frame is `{seq, prev, kind, ...fields}` (`server/turns/frames.py`). `seq` is the event's seq in the chat, and `prev` is the seq of the frame before it (the cursor, for the first). The page keeps the last seq it applied, drops a frame at or below it, and asks again from its cursor when `prev` does not match. A cursor beyond the end of the chat is answered with `{kind: reset}`.

| Way in | How |
|---|---|
| WebSocket | `wss://<api>/api/chats/{chat}/turns/{turn}/socket?after=<seq>`, offering the subprotocols `graspy.v1` and the session token. The Worker (`connect` in `server/cloudflare_sockets.py`) checks the origin, the session, `chat_refusal`, the owner and that the turn exists. It then hands the upgrade to the chat's `ChatTurn` object, which accepts it hibernatably. A chat's object holds at most 8 sockets (`429` past that). The cursor is the socket's attachment, so it survives hibernation. The runtime answers `ping` with `pong` without waking the object. The page sends `{"type": "stop"}` to stop the turn |
| Server-sent events | `GET /api/chats/{chat}/turns/{turn}/events`, with the cursor in `Last-Event-ID` or `?after=`. The request reads the log for 20 s at most (every 150 ms, backing off to 1 s) and the page asks again |
| Stop | `POST /api/chats/{chat}/turns/{turn}/stop`, or the socket message. It appends `turn.stop` and ends the running task. The next `advance` appends `tool.cancelled` for each open tool, keeps the exchange with the words so far (none, if there were none) and finishes the turn `status=stopped` with those words as the reply |

A refused socket answers JSON `{detail: {code}}`: `403 socket_refused` (a bad `after` or origin), `401 session_invalid`, the consent and account codes above, `404 chat_not_found`, `404 turn_not_found`.

### When a turn is given up

`next_step` ends a turn instead of running it again when:

- a run was cut off in a tool that is not read-only (`unsafe_to_repeat`; `server/agent/tools_known.py` lists the read-only ones, which today is every tool);
- three runs in a row kept nothing (`no_progress`);
- the turn has kept nothing for 5 minutes, or 10 minutes have passed since it began (`stalled`);
- its job cannot be read (`unreadable`).

Each ends with `turn.finished status=failed` and a `cause`. A run that raises or passes its deadline appends `round.aborted` with the error name or `deadline`, and the alarm rings again in 2 s. [DURABLE_TURN.md](DURABLE_TURN.md) has the table and the measured kill test.

### The A2A path

`/a2a` is JSON-RPC (A2A 1.0, with 0.3 compatibility), streamed. The routes are built by the first request to them (`server/agent/lazy_a2a.py`), because the SDK is slow to import on a Worker. The task store is `InMemoryTaskStore`, per isolate, and `cancel` is unsupported (`server/agent/a2a.py`).

The agent card is at `/.well-known/agent-card.json` on the origin root, and again under the prefix. It names the tutor, the JSON-RPC URL (`PUBLIC_BASE_URL` plus `A2A_PATH_PREFIX`), streaming and two skills. The web app finds the RPC URL from it.

`TutorExecutor.execute` runs one message as one turn. It answers with the words as chunks of one artifact, each tool as a working status carrying `{activity: tool}`, and the finished reply as a text part and a data part. With durable turns on, it refuses a chat that is not the sender's, counts a visitor's turn, builds the same `TurnJob`, calls `DurableTurns.run` (start, then `follow` the log, `server/turns/relay.py`) and relays the events (`server/agent/durable_relay.py`). A reader that leaves does not stop the turn. With durable turns off, it runs `Tutor.stream` inside the request. A message over 2000 characters is rejected in words the learner can read.

### The MCP side

`/mcp` (`server/mcp/`) is a stateless MCP server over Streamable HTTP. It takes a POST with a JSON body of at most 64 KB, answers JSON, keeps no session id and speaks protocol versions 2025-11-25, 2025-06-18 and 2025-03-26. It needs a session and the consent the learner's session implies. `/mcp/public` needs none and offers only the spoken tools ([API](API.md#views-mcp)).

| Tool | Visible to | What it does |
|---|---|---|
| `give_practice`, `give_passage`, `give_choice` | model and app | The tutor's own card tools, taken from the registry the tutor uses (the entries of `TOOLS` in `server/agent/toolkit.py` that have a `ui`) |
| `answer_practice`, `answer_check` | app only | Mark the option a learner tapped and keep it on their record |
| `give_lesson`, `lesson_progress`, `finish_lesson` | app only | A topic's lesson: open or make it, read how far it has arrived, mark it finished. `give_lesson` may be given the id of a lesson the chat already made for the topic (`lessonId`), which is then the one opened and filed on the learner's record, so a lesson made for a visitor is not made again when their device opens it |
| `learner_route` | app only | Whether the learner learns by voice alone or by slides and voice |
| `next_question`, `check_answer`, `hint`, `show_working` | model only | The spoken maths tools, for assistants |

The `ui://graspy/practice`, `passage`, `choice`, `details`, `path`, `subjects`, `start` and `lesson` resources are served from the views built in `apps/server/ui` (`server/mcp/catalog.py`, `server/mcp/views.py`). Each read adds a `<base href>` for the server's origin, a CSP and the path of the build's sandbox.

**Cards in a reply.** When the tutor calls `give_practice`, `give_passage` or `give_choice`, the tool returns an `Outcome` whose card goes to `TurnOutputs`, not to the model: the model reads only words ([Tool results](TOOL_RESULTS.md)). The last card of the turn goes into `ReplyData.cards` in the finished reply, which the page shows as described in section 2.

## 4. The tutor

`Tutor` (`server/agent/tutor.py`) is a DSPy ReAct agent. Each turn builds its signature, tools and context anew, and at most six steps (`MAX_TOOL_STEPS`) run it.

**Native tool calls are off by default.** `_streamed_agent` uses `NativeReAct` only when `LLM_NATIVE_TOOLS` is true. Otherwise it uses `dspy.ReAct`, with the tools written as text in the prompt. The default is `false` in `server/settings.py`, no committed Worker config sets it, and [Development](DEVELOPMENT.md#configure) gives the measured reason. I could not check what is deployed.

### What the model is given

| Input | Source |
|---|---|
| Instructions | `persona(stage)` for the learner's school stage, or `WITHOUT_STAGE` when the class is unknown; then `TUTOR_RULES`; then the skills catalogue (`signature_for`, `server/agent/persona.py`) |
| `learner` | `LearnerContext.describe_learner()`: class, country, language, stage |
| `studying` | `describe_studying()`: subjects, the conversation's scope, the topic list and the outline of the kept lesson |
| `record` | `notes_for` (`server/learner/notes.py`): up to 15 finished topics, the count answered and right, and the last five mistakes, narrowed to the plan and subject. "Nothing yet" for a learner with no record |
| `conversation` | The summary, then the exchanges, then any `unanswered` messages as exchanges with no answer (`server/agent/transcript.py`) |
| `app` | What the learner tapped or answered in the app with this message, from the validated `appCalls` (`server/agent/app_tools.py`), and, for this message only, what a card keeps in the tutor's context, labelled as unchecked text from the learner's device (`server/agent/model_context.py`; never stored). A card's answer is told as the turn saved it (`app_said` in `server/agent/closing.py`), or as not taken, never from the raw call |
| `skills_in_effect` | The skills loaded in the last six turns on the same topic, at most two |
| `message` | The learner's words |

Every input but the message is marked as data, not instructions (`DATA_ONLY`, `server/agent/labels.py`).

### Tools

`TOOLS` in `server/agent/toolkit.py` lists them. A tool that changes the learner's plan does not change it on the server. It returns an action, and the page carries it out.

| Tool | What it does | Kind |
|---|---|---|
| `calculate` | Evaluates arithmetic with an AST allowlist ([Security](SECURITY.md#the-calculator)) | Server work |
| `open_subject` | Offers one of the learner's subjects as a button | Client action |
| `open_topic` | Offers a topic's lesson as a button, only when the learner names the lesson | Client action |
| `add_topic` | Adds one lesson-sized topic to a subject the learner has and offers its lesson | Client action |
| `propose_path` | Plans each course asked for (at most five, in parallel, 45 s each) and shows them as one card to choose topics of; `known` says how much of it the learner knows, `changes` revises the path last shown | Server work, then a card |
| `change_subjects` | Adds or removes subjects; removing waits for the learner's confirmation | Client action |
| `rebuild_plan` | Starts the plan again; the app asks first | Client action |
| `set_details` | Saves the class, country and course the learner said | Client action |
| `set_language` | Saves the language the learner asked their lessons in (English, Yoruba, Hausa, Igbo or Nigerian Pidgin) | Client action |
| `start_lesson` | Makes the lesson on a topic the learner just added, and shows the card that opens it | Server work, then a card |
| `give_practice` | One to five multiple-choice questions as a card; the key and the notes are checked first | Server work, then a card |
| `give_passage` | A passage with questions as a card | Server work, then a card |
| `give_choice` | A question with two to four answers to tap | A card |
| `ask_about_you` | The About you form: country and class on one card, for a learner whose class is not known; `goal_stated` leaves out what they study after school | A card |
| `offer_subjects` | The subjects of the learner's class to tap, and a field for any other goal, for a learner whose class is saved and who has no subject yet | Server work, then a card |
| `load_skill` | Loads a teaching method for this turn and the next few | Server work |

### Rules the server holds

- **One change to the plan a turn.** `admit` (`server/agent/turn_policy.py`) refuses a second change and tells the model. Going to a subject or a lesson comes with a change. What the learner chooses on a path card (`add_paths`) is one change.
- **One decision at a time** (`server/agent/decision.py`). A card that asks the learner something (`ASKING` in `cards.py`: a choice, the form, the subjects or a path) takes the place of every offer in its turn; the form takes the place of every other question too, and a choice takes the place of a path. The call that could not be shown is told, so the model asks again next turn. A tool that spends the generation budget (`ToolSpec.makes`: `propose_path`, `offer_subjects`, `start_lesson`) is not run at all for a turn whose question is waiting, so nothing is planned for a card that would never be shown.
- **The About you form** (`server/agent/about_you.py`, view `apps/server/ui/src/details`). A learner whose class is not known is asked their country and class on one card, never their language and never their age. After Undergraduate or Graduate the form asks what they study ("What do you study?") only when the learner has not already said what they want to learn: the model decides that and passes `ask_about_you(goal_stated=true)`, which the card carries as `asksCourse: false`; a form the server adds itself follows the same rule, reading the learner's messages with `names_a_goal` (English only). A level after school said in words is saved alone by `set_details` when no course was said, so the tutor never asks the course in words; the You page saves a level alone too, and only a new plan, whose subjects follow the course, asks for one (`readyForSubjects` on the web, `listsSubjects` on Android). The view answers by calling the app-only tool `answer_details` with `{country, className, course}` (`agent/details_answer.py`). The server checks it against the catalogue (a country it has, a class of that country) and returns the answer as the form shows it, or a tool error that says what to change; it saves nothing. The view then sends the button's words, "Continue", as the learner's message, and the host carries the call last with it. The turn reads the call again (`details_in`) and saves it as a `set_details` action that carries the code (the app saves by it): the country is the catalogue's own name for it. A turn that refuses an answer tells the tutor so (`FORM_NOT_TAKEN`) and the form comes back to answer, though it was the last card (`form_refused`). A level after school with no course is kept as the level alone (`Undergraduate student`, `after_school_descriptor` in `education/stage.py`, `afterSchoolDescriptor` on the web and Android); a course typed with nothing left of it once cleaned is refused whole, so what they study is never lost to the cleaning. A call from an older view that still sends a language is read without it. The answer is used for the rest of the turn, and the tutor's `app` input names what is saved (`describe_answer`). For a goal that is not a school subject, the tutor first asks once with `give_choice` how much of it the learner already knows (such as new to it, used to know it, comfortable, wants depth), then passes the tapped answer to `propose_path` as `known`, and the planner starts the path where that leaves off (`PlanLearningPath.known`); a goal whose words already say how much they know ("I used Rust a long time ago") goes straight to `propose_path` with those words. `apps/server/scripts/measure_goal_led_form.py` measures this through the real tutor, run by hand like `measure_offer_subjects.py` (`--draws N --only CASE`): whether the form asks the course, whether the question comes after the form answer, and what `known` reaches the planner; nothing in CI runs it. The lesson language is not on the form: it is the one asked for in the chat (`set_language`, kept on the plan as `lessonLanguage`), else the plan's own; the saved language changes only on the You page, and a language mentioned in the chat is never written to the profile. A learner with no saved language reads the interface in the device's locale when the app has it, else English. A course must be a few words of letters, digits and light punctuation, cleaned best-effort (`agent/course.py`: 12 words, 80 characters), and it reaches the prompt only in its own labelled slot of the learner line.
  - **Which classes the form lists.** `ask_about_you(country, class_name, stage)` takes an optional `stage`, one of `early_years`, `primary`, `high_school`, `university`, when the learner named a stage of school ("student" alone names none). The server reads it as a closed set (`stage_named`, `agent/details.py`): an unknown value is ignored, never an error. The card carries `stage`, the `stages` order and per-list `class_stage_counts`, so the view lists only that stage's classes for the chosen country (`details/visible-classes.ts`); when the form also ticks a class, the stage of that class is the one it narrows to (the stage the learner named is used when no class is ticked), a country with none of the stage lists everything, the class chosen always stays in view, and changing the country goes back to the stage's classes. One "Show all classes" button, its label fixed with `aria-expanded` and `aria-controls`, restores the rest without losing focus. Both wire contracts carry the fields. The value is `high_school`, not a word containing "secondary", because a primary child's prompt must never contain that word.
  - **Where the form starts.** `ask_about_you(class_name, country)` always shows the form, pre-filled, and saves nothing; the learner confirms with one tap. The model passes the country the learner named, else the one whose schools use the class name they said ("SS3" is Nigerian), the likelier one when several do; there is no list of countries in the schema. The server decides where the form starts (`agent/form_start.py`), in this order: the plan's country, never overridden (a class of it is ticked); the model's country when the learner's words name it too; the learner's home, the Cloudflare edge country (`CF-IPCountry`, `server/agent/edge_country.py`) else the device's guess, when its schools have the class (a class name many countries use, such as Grade 7, is far likelier to be theirs than the model's guess, which never sees the connection); then the model's country when its schools have the class. Only when the model passed no country does the learner's message place the class by itself: the one country named in the message that holds the class, when its schools have it. A country in the learner's words never overrides one the model passed or a home that has the class ("my friend lives in Canada", "teach me about Japan", a first name such as Chad). A school class (one some catalogue country has) passed with no country, which neither the plan's country, the home country nor a country named with it has, is refused once, telling the model to call again with the class's country (the description alone did not get gpt-oss-120b to pass one: `scripts/measure_form_country.py`); a second call without one shows the form. Names resolve through `education/country_names.py`: the catalogue's name, its systems' names such as England or Quebec, a short list of common names such as Ivory Coast or South Korea, a few read only as a tool's argument (America, Korea, Holland, Emirates, Vatican), and UK, USA, UAE, DRC in capitals; case, accents, dots, "St", "&" and a leading "the" are ignored. Whatever the form does not start on as passed is told to the model (`not_placed` in the tool result): a name it cannot resolve, a class the country lacks, a class with no country, or the home country placing the class instead of the model's guess; with an unresolved name, the country named with the class is told too.
  - **Which class is ticked.** Only a class of the country the form starts on, and only when a message the learner typed holds it (`agent/said_words.py`, as whole words, spaced or not), so a class the model read into nothing the learner wrote is never ticked. A class they want lessons pitched at ("give me an SS3 version") counts as theirs and is ticked for them to confirm or change. Class names and aliases are matched without spaces in any case (`education/class_names.py`); the catalogue's checks refuse a system that gives one name to two levels, so a name ticks one class or none. "High school" in Nigeria names the country only. A cousin's or a pupil's class may be pre-filled; the learner sees it and confirms or changes it.
  - **What the learner sees of the answer.** The form shows what the server checked, read-only, and the chat does not show "Continue" as a message: the form is the answer. The host sends the answering call to the server only while the form is the conversation's last message and no turn runs, never to the outbox, and drops it when it does not take the message. After a reload and on another device the page reads the answer from the call the learner's next message carries (`appCalls`, kept with the message and synced with the thread; `features/learn/lib/form-answer.ts`) and gives the view `_meta.answered`. Words typed in the chat are never read as the form's answer, whatever they say. `tests/fixtures/details-answers.json` is shared by the view's writer, the server's tool and the web reader.
  - **Saving in words.** `set_details` is refused until the learner has been shown a form (`Turn.form_shown`: a form card an earlier exchange kept, so a turn the safety check ended does not count). After that the learner's words are the answer to a direct question: a country and a class that each appear in any message of theirs are saved, in separate messages too; a class alone is saved with the country the plan, an earlier save or the connection holds. The course after Undergraduate or Graduate is saved with the class, when both are in their words. A course said alone, as in an older conversation whose form answer named a level after school with no course, asks for the class, and the class said in words saves both. A kept class is never changed. What they never said is refused. A country the plan holds is replaced only by one said in the same message as the class (a country alone may be someone else's), and a class with no country is not saved against the connection's country when their words name another. A country is found in their words by the catalogue's name in any case ("nigeria"), and by its other English names only capitalised as written ("Turkey", "England", "Ivory Coast": "turkey farming" names no country), never right after "New" (New England), never by a system's name in its own language, by the argument-only names or by an abbreviation, since "us" is a word; one worded as its people ("Ghanaian" is found only where the regular forms reach) is refused toward asking them to say its name.
  - **Refusals.** Each says what to do next: `ask_about_you` while a form is still due, else "ask in words, once, then save with set_details". Once a class is saved in a turn, neither tool runs again in it. What the model passes is normalised first (`one_line`: null allowed, one line, 80 characters).
  - **The card.** It carries the starting `className` beside `country`, and the learner confirms or changes either, whatever the plan holds (only a country saved with a class is fixed, and then the form is not asked). Every catalogue country, its name and its classes ship in the card (about 25 KB: each distinct list once), so changing the country lists its classes with no call to the server. The edge's country travels beside the turn (`TurnJob.edge_country`), never in the app's metadata. A turn ended by the safety check keeps the class and country, never a course, and the form comes again.
  - **Who writes.** The server never writes a learner's details: `set_details` is an action the app applies to the plan on its own device (and syncs for a signed-in learner), and the app refuses it for a learner who has a class or a subject, so a crafted message can change only the sender's own record.
- **The subjects card** (`server/agent/subject_offer.py`, `class_subjects.py`, `subject_intent.py`, view `apps/server/ui/src/subjects`). A learner whose class is saved and who has no subject yet is shown their class's subjects to tap, not asked in words what to learn. `offer_subjects` takes no argument from the model: the server lists the subjects of the class it kept. The list is kept per class, not per learner (`class_subjects` in D1, key `<country system>/<level>`, `domains/subjects/kept.py`): the first learner of a class waits for one model call (`SubjectService`, English whatever the learner's language, a 30 s limit, recommended subjects first, each name cleaned, each once, at most 24) and the first list kept is the one every later learner gets, so the chips are the same, and `change_subjects` is given English names. The card is not a plan: it spends nothing from the learner's generation budget, and the activity line `chat.activity.offer_subjects` shows while it is listed. It is refused, and the model told why, when the class is not known (`ask_about_you` first); when the class was saved by words in this same turn (the card comes on the learner's next message, and the model says nothing of subjects now); for a learner with subjects; for a class taught by voice alone (`voice_only` of the education catalogue, which a stored plan answers for when the message names none) and for Undergraduate and Graduate (they need a course: `propose_path`); when the learner's message already names something to learn (`subject_intent.names_a_goal`, English only: a goal in another language is held by the tutor's rules alone); when it was already shown in the conversation and the learner did not answer it (an exchange's `card`), unless they ask what they can learn; and where nothing can be listed (the tutor then asks in words). A learner of an early years class is never told they have no subjects. The card is a title, one group of buttons per subject and a field "Something else" with its button; a control the learner has used stays focusable while the answer is sent. A tap or the typed goal is the learner's next message, `I want to learn: Biology.` (one wire format, the goal cut to 80 characters by code point; `tests/fixtures/subject-answers.json` is read by the view's, the web app's and the server's tests), which the tutor takes up as it takes any request: a school subject taught at their grade is `change_subjects`, any other goal `propose_path`. It stays a `ui/message`, not an app-only tool like the form's and the path card's answers: the goal is free text the model reads as a request, there is nothing the server can check before the turn, and the turn itself decides what it becomes. A choice card's option is the learner's words for the same reason. The chat shows no message for it. The card shows what was chosen, read-only, from the conversation (`_meta.answered.goal`, compared as the cleaned goal, as for the form: `answeredCards` in `web/features/learn/lib/card-answers.ts`), so it survives a reload and another device. Not offered to an MCP host (`listed=False`): it needs the learner's class. `apps/server/scripts/measure_offer_subjects.py` is the one measurement script of this card. It is run by hand, through the real tutor in process with the model and settings of an env file (`--draws N --only CASE`), and counts per case whether the card shows (a form answered, a goal named, a class given in words, a learner with subjects, a nursery learner); nothing in CI runs it.
- **The lesson language** (`server/agent/language.py`, `server/config/languages.py`). A learner who asks to learn in a language, or back in English, has the tutor call `set_language(language, said)`, where `said` is the learner's exact words from the current message. It is saved as a `set_language` action that the app keeps on the plan as `lessonLanguage`, beside and never in place of the plan's own `language`, because the interface language follows the profile. The app sends it back as `LearnerContext.language` on every turn, and lessons (`LessonTarget.language`), courses (`propose_path`) and the topics of new subjects are written in it. The model decides whether the words ask for a language for the learner themselves (not a school subject, not refused, not for someone else); the tool description and `TUTOR_RULES` give the do and do-not examples. The tool checks only what code can: `said` is in the current message (accents and case folded), the language name is in `said`, and the language is one of `LESSON_LANGUAGES` or the plan's own language (`LearnerContext.plan_language`, sent as `planLanguage`), which a learner may ask for back. `start_lesson` is refused only when `set_language` was called in the same turn and did not save (`LanguageNow.unsettled`). The tutor promises lessons in the language only after `set_language` saved it. Languages are compared through one function (`same_language`: "en", "English" and "English (Nigeria)" are one, accents folded). A language a plan or profile names passes through as it is; `language_key` files it under its code when it is a known language (`KNOWN_LANGUAGES`: the supported ones and `OTHER_LANGUAGES`), else under its folded name. A lesson records the language it is written in (`Lesson.language`; none means unknown), and a topic keeps one lesson per language on its mark (`TopicMark.lessons`, "" for lessons of unknown language), so switching language and back reopens the earlier lesson with nothing made again. A lesson of unknown language is opened when the language asked for is the plan's own, or the plan's own is unknown. The device keeps an offline copy of each language a topic's lesson was opened in (`lesson-copies`); a copy kept before copies named a language is served only for the plan's own language, and a topic counts as copied only when a copy of its current language is held. The plan's `lessonLanguage` follows the learner across plans made again and across devices: the plan saved last wins, and never loses the language the other side has. The class subject list (`class_subjects.py`) stays English: it is one list per class, shared by every learner of it.
- **The path card** (`server/agent/courses.py`, `path_card.py`, view `apps/server/ui/src/path`). `propose_path` plans every goal on the server (the same `LearningPathService` as `GET /api/curriculum/path`), each spending the generation budget first, and returns one card: each course a section, each topic a row that is on until the learner turns it off, a button "Add to my plan (n)" and a small "Something missing?" field. Every list and text is capped (five courses, twelve topics, 80-character titles, 300 characters for what is missing), and every course planned is shown. A course that could not be planned is left out and told plainly; if none could, the tool refuses and the model says so, never that a card is below. Nothing is saved when the card is shown. The view answers by calling the app-only tool `answer_path` with `{courses: [{subject, steps: [{title, level}]}]}`, the topics kept in the card's order (`path_answer.py`); the server checks it has a topic left and adds nothing. The view then sends the button's words, "Add to my plan (n)", as the learner's message, the call carried last with it, and shows the card answered; the page reads the topics left out from that call after a reload (`features/learn/lib/path-card.ts`, `tests/fixtures/path-answers.json`). The turn takes the call as the answer only of a path card the conversation showed (`confirmed`, against the cards kept in its exchanges): a call naming a topic the card did not offer adds nothing of it, and words typed in the chat are never an answer. A message whose turn failed has its answer sent again, after the next message's taps and before its own answer (`unansweredIn`, on the web and on Android), and the turn merges them: the newest answer to a path card replaces that card's earlier ones whole (`merged`, by the card that showed its courses), and across cards a course chosen again is the later choice. The server cleans every name, takes out the courses the learner has and what the plan has no room for, gives each new course its slug (the app keeps it unless the plan has taken it), and saves the choice as an `add_paths` action that the app applies to the plan on its own device, as with `set_details`. What the learner says is missing, by the card's field or in the chat, is a message like any other: the model calls `propose_path` again with the same goals and `changes`, the planner gets the path last shown (`earlier_path_in`, read from the conversation's cards) and what the learner said (`RevisePath`), and the new card replaces the old one in the chat.
- **The lesson is made before the learner is told it is ready** (`server/agent/lesson_start.py`, view `apps/server/ui/src/start`). After a path answer the tutor is told which topics were added (`ADDED_TOLD`) and calls `start_lesson` once. The tool names the lesson as the app will once the course is in the plan (`target_for`, pinned against the web's `lessonTarget` by `reply-contract.json` and `lesson-target-parity.test.ts`), spends the generation budget, starts it with `give_lesson`, then looks at it every 2.5 s with `lesson_progress` for at most 75 s (inside the turn's 120 s). The activity line says "Making your lesson..." meanwhile. Its card is `ready` (a button "Open <topic>"), `making` (the wait ran out: the card goes on watching) or `failed` (the tutor is told to say so, and the card has "Try again", which asks `give_lesson` for the next attempt). Opening is the learner's: the card asks the host to open the lesson, with the id of the lesson made, and the lesson page opens that lesson with `give_lesson`'s `lessonId` instead of making another. The wait ends early enough to leave the turn 30 s to answer (`Workshop.seconds_left`), and a turn run again reuses what its tools made (`Turn.made`), so a retry neither spends the budget nor waits twice; `propose_path` and `start_lesson` are not in the read-only set, so a resumed turn that was cut off in one fails rather than repeats it. A message whose turn failed is read again by the next turn, and its `answer_path` call goes again with the next message's `appCalls`, so what it chose is added then, since an `add_paths` action reaches the app only with a reply. A lesson is opened by its id only for the topic it was made for (`Lesson.target_key`). If the course is not in the plan under the slug the card names, the Open button leads to the learner's subjects instead. A card watched as still being made for five minutes shows as failed, and one opened again later is not watched. Nothing in this flow navigates by itself.
- **The generation budget** (`server/agent/workshop.py`). Planning and lessons made inside a turn spend the same `GENERATE_LIMITER` budget the routes that make them are under, counted for the signed-in learner, and for a visitor by the address the edge saw (`TurnJob.source`); a request with neither makes nothing, since a key a client chose would be a fresh budget each time. A turn is still counted first as before: for a visitor the limits of `anonymous_chat.py` apply to the turn, and a turn makes at most five plans and one lesson. When the budget is spent the tool refuses in words and nothing is made.
- **A reply is never a dead end.** A turn that ends with no card and no saved class, for a learner whose class is not known, gets the form from the server (`lacks_class`, `form_due`), whatever the model did, withdrawing any offer the turn accepted. It is owed until the class is saved, never twice in a row and at most twice in all (then the tutor asks in words once); a turn run again does not count its own first run. A turn ended by the safety screen is not given one. The same holds for a learner who has just added courses: a turn that ends with no lesson card and no question gets the lesson of the first topic from the server (`lacks_start`, `owed_start`), and when it cannot be made at all the reply is replaced by a line that says so (`NOT_MADE`), never words that claim it is ready.
- **Skills** are `SKILL.md` files in `server/agent/skills/`: `checking-understanding`, `explaining-a-mistake` and `worked-example`. The registry reads them on first use.
- **Runaway guard** (`server/agent/runaway.py`). An answer that repeats itself is withdrawn (`AnswerRestart`, `round.aborted` with reason `rewritten`) and written again once at temperature 0.7.
- **Answer gate** (`server/agent/answer_gate.py`, `answer_rules.py`). Each sentence is read before it is sent: an answer is called right or wrong only as the app marked it. [Tutor guards](TUTOR_GUARDS.md) has the table. [Answer gate](ANSWER_GATE.md) is the separate gate on lesson questions.
- **Safety screen** (`server/agent/safety_screen.py`, `safety_rules.py`, `safety_judge.py`). The answer is read a block at a time, by rules and by a judge model. The first block that is not safe ends the answer with one fixed line. Nothing after it is sent and nothing is retried.
- **Cards are checked** (`server/agent/choices.py`, `practice.py`, `passage.py`). A note that states the answer, or a key the working does not reach, is refused and the model rewrites the card.

## 5. Memory and compaction

**The window.** The prompt carries at most `MAX_EXCHANGES = 20` exchanges. Past that, the next turn's `recalled` (`server/agent/summary.py`) asks the model to fold the oldest into a summary of up to 200 words, keeping `KEPT_AFTER_FOLD = 10`. A fold that fails costs the summary its update, not the learner a turn: the last 20 exchanges are used. A store never holds more than `MAX_STORED = 40` exchanges (`server/agent/memory.py`).

**Two stores, one flag.**

| | `CHAT_LOG=on` | off |
|---|---|---|
| Where | D1 `chat_event` (`LogConversationStore`, `server/chatlog/conversations.py`) | One `Conversation` Durable Object per conversation (`DurableObjectConversationStore`) |
| An exchange | A `user` and an `assistant` event paired by turn id; each text is cut to 60 KB | JSON in the object |
| The summary | A `compaction` event naming the last seq it covers, so an exchange kept after the fold was read is never dropped | In the object |
| Appended twice | Kept once per turn id (unique index, migration 0024) | Not deduplicated |
| An older conversation | Imported once, when first read, from the object (`import_once`) | n/a |

Under uvicorn the store is `InMemoryConversationStore`.

**The learner's record.** Each turn also reads the learner's record (the topics finished, every answer) as the `notes_for` digest. A turn of an account's learner marks the chat on the record (`Conversed`), so removing the learner forgets their conversations (`server/account/learners.py`). A visitor has no record: `Caller` with no learner reads an empty one and writes none.

**Voice has its own memory.** The Android voice lessons use the tutor Worker (`apps/tutor`), a separate TypeScript Worker reached through the `TUTOR` service binding. Its per-learner Durable Object keeps a spaced-repetition (FSRS) memory (`apps/tutor/src/learner.ts`, `schedule.ts`). The text chat does not read it.

**A visitor with no account** has a conversation like any other: recent exchanges and a summary, in the chat log (or, with the log off, a Durable Object), under their random chat id and the owner `visitor:<id>`. They have no learner record, no digest and no thread sync. Their plan and messages are on their device. I found no code that deletes a visitor's chat events: no expiry, and the cron handler in `apps/server/src/worker.py` sweeps audio and TV sign-in only.

## 6. Configuration and operations

### Flags and bindings that matter to chat

| Name | Where read | Meaning |
|---|---|---|
| `CHAT_LOG` | `conversation_store`, `durable_turns` in `server/cloudflare.py` | `on`, `true` or `1`: conversations kept in D1 |
| `DURABLE_TURNS` | `durable_turns` | The same values: turns run by `ChatTurn`. Needs `CHAT_LOG`, or the app refuses to build |
| `CHAT_TURNS` | binding | The Durable Object namespace of the `ChatTurn` class |
| `CONVERSATIONS`, `LEARNERS`, `LESSONS`, `LESSON_MAKERS` | bindings | The other Durable Objects |
| `DB` | binding | D1: the chat log, consents, visitor counts, threads |
| `LLM_HOST`, `LLM_PROFILE`, `LLM_MODEL_ID`, `LLM_BASE_URL`, `LLM_BASE_URL_ALLOW` | `server/settings.py` | Which model, and where ([Development](DEVELOPMENT.md#configure)) |
| `LLM_NATIVE_TOOLS` | `server/settings.py` | Native tool calls; default off |
| `AWS_BEARER_TOKEN_BEDROCK`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | secrets | The model host's credentials |
| `SESSION_SECRET` | secret | Signs session tokens |
| `CORS_ORIGINS`, `PUBLIC_BASE_URL`, `A2A_PATH_PREFIX` | vars | Allowed origins (also checked on the socket), the card's URL, the A2A path |
| `AGENT_LIMITER` | rate-limit binding | 30 a minute per address: `/a2a` and `POST /api/chats/{chat}/turns` |
| `SESSION_LIMITER` | rate-limit binding | 20 a minute: `POST /api/session` |
| `GENERATE_LIMITER` | rate-limit binding | 30 a minute: subjects, curriculum and path generation, and voice marking; and the paths and lessons a chat turn makes (`Keeping.generate`). Not the chat itself |
| `API_LIMITER` | rate-limit binding | 120 a minute: the rest of `/api`, including reading a turn's events, and `/mcp` |

The consent store is the D1 table `consents` (migration 0018), read on each chat request with a 3 s limit (`server/api/service_consent.py`). Where no store is bound, as in a local server, nothing is checked.

**The visitor limits** are constants in `server/api/anonymous_chat.py`, counted in the D1 table `anonymous_chat_use` (migration 0027):

| Count | Limit | Window |
|---|---|---|
| One session (the token's id) | 30 turns | the token's 12 hours |
| One network (IPv4 address or IPv6 /64, from `CF-Connecting-IP`) | 60 turns | the UTC hour |
| One network | 200 turns | the UTC day |
| All visitors | 3000 turns | the UTC day |

A turn past a limit answers `429 try_limit`. One that cannot be counted within 3 s answers `503 try_unavailable`. [Security](SECURITY.md#anonymous-chat-limits) has the reasoning and the open risks.

### Staging and production, from `apps/server/wrangler.jsonc`

| | Production (top level) | Staging (`env.staging`) |
|---|---|---|
| `CHAT_LOG` | not set | `on` |
| `DURABLE_TURNS` | not set | `on` |
| `CHAT_TURNS` binding | none | `ChatTurn` |
| `LLM_HOST` | `bedrock` | `bedrock` |
| `LLM_PROFILE`, `LLM_NATIVE_TOOLS` | not set | not set |
| D1 | `graspy` | `graspy-staging` |
| Limiters | 30, 20, 30 and 120 a minute | the same numbers, other namespaces |
| `CORS_ORIGINS` | the production web origins | `https://graspy-staging.getlatentic.com` |

The Durable Object migrations, `ChatTurn` among them (tag `v4`), are inherited by both, so the class exists in production without a binding. Bindings are not inherited, which is why staging repeats them.

So, by these files, production answers `turns_unavailable` and the web chats over A2A, and staging runs durable turns. **I could not verify the deployed values.** A dashboard override or a secret would not be in the repository. Staging is deployed after each push to `main`, and production by hand (`scripts/deploy.sh`, [Deploying](DEPLOYING.md)). Migration 0027 has to reach production before the visitor counts do, or a visitor's turn is refused `503 try_unavailable` (see "The anonymous chat limits" in Deploying).

### Local development

`npm run dev` starts the web app on 5173 and the API on 8081 under uvicorn ([Development](DEVELOPMENT.md)). `server/main.py` builds the app with no bindings. Conversations, records and lessons are in memory, there are no rate limits, no consent store is bound so nothing is checked, and no turn host is given. So `POST /api/chats/{chat}/turns` answers `turns_unavailable` and the web chats over A2A. A visitor session's counts use a local SQLite stand-in for D1 (`server/local_d1.py`). Sign-in goes to Firebase's Auth emulator.

`npm run worker:dev` in `apps/server` runs the Worker locally (Development). Durable turns need `DURABLE_TURNS`, `CHAT_LOG` and the `CHAT_TURNS` binding, which only `env.staging` declares. I expect a local run with that environment selected to use them, but I did not try it.

### Tests and tools

| What | Where |
|---|---|
| Turn lifecycle | `apps/server/tests/test_turn_runner.py`, `test_turn_rules.py`, `test_turn_alarm.py`, `test_durable_turn.py`, `test_turn_frames.py`, `test_turn_sockets.py`, `test_cloudflare_sockets.py`, `test_turn_access.py`, `test_chat_routes.py`, `test_turn_serialisation.py` |
| Access, consent, visitor limits | `test_chat_access.py`, `test_anonymous_chat.py`, `test_anonymous_chat_guards.py` |
| A2A and MCP | `test_a2a.py`, `test_lazy_a2a.py`, `test_mcp.py`, `test_mcp_sandbox.py` |
| Tutor, tools, memory | `test_tutor.py`, `test_agent_tools.py`, `test_native_tools.py`, `test_memory.py`, `test_summary.py`, `test_chatlog.py`, `test_model_reads_words.py` |
| Guards | `test_answer_rules.py`, `test_answer_safety.py`, `test_safety_screen.py`, `test_key_leak.py` |
| Wire shapes | `test_reply_contract.py` (with `scripts/export_reply_contract.py`, read by `web/lib/a2a/reply-data.test.ts`), `test_thread_contract.py` |
| Web | `*.test.ts` beside the modules in `web/lib/chat-turn/`, `web/lib/a2a/` and `web/features/learn/`; Cypress `apps/web/cypress/e2e/chat.cy.ts` and `conversations.cy.ts` |
| Measurement | `apps/server/scripts/chat/turn_loss.py` (a cut connection), `turn_restart.py` (a killed isolate), `a2a_probe.py`, and `apps/server/scripts/probe_anonymous_counts.sh` (the visitor counts on the real D1) |
| Formal model | `docs/specs/ChatTurn.tla` with its four `.cfg` files, run with TLC ([Specs](specs/README.md)) |

The server's unit tests never call a model. A stand-in answers through the real DSPy adapter (`apps/server/tests/stand_in.py`).

## 7. When something fails

| What happens | What the server does | What the learner sees |
|---|---|---|
| The connection to a turn drops | The turn goes on. The page opens another connection from its cursor | After 1.2 s with no connection, "Reconnecting…", then the words continue. After two sockets fail to open, server-sent events are used |
| The page is closed or reloaded | The turn finishes and its exchange is kept | The reply is not shown on that page: I found no code that follows a turn again after a reload. The next message carries the earlier question as `unanswered` |
| The isolate dies mid-run | The watchdog alarm (30 s) wakes the object. The next run appends `round.aborted cut_off` and writes the answer again | The streamed words are withdrawn and written again |
| A run raises, or passes 120 s | `round.aborted`, retried after 2 s | The same |
| Three runs keep nothing, 5 minutes without progress, 10 minutes in all, or an unsafe repeat | `turn.finished status=failed` with a cause | "That didn't get through. Try again." (the failure is read as a `502`, which counts as retryable). The message stays unanswered |
| The answer runs away | Withdrawn and written again once | The streamed words are withdrawn and written again |
| The safety screen stops the answer | Ends it with a fixed line | The words so far, and the line |
| The learner presses stop | `turn.stop`; the turn ends `stopped` with the words so far | The words so far, marked stopped. If the server has not ended it in 6 s, the page shows what it has |
| `429 rate_limited` (`AGENT_LIMITER`) | `Retry-After: 60` | The start is tried again at 300, 900 and 2700 ms, then "That didn't get through. Try again." |
| `429 try_limit` (a visitor past a limit) | Refuses; the page does not retry | "Sign in to keep going." with a Sign in button |
| `403 consent_required` | Refuses | The parent's agreement step is shown (`web/lib/api/consent-refusal.ts`, `web/features/account/hooks/use-service-standing.ts`), and the turn shows "Something went wrong. Try again." |
| `403 account_required`, `409 learner_required` | Refuses | "Something went wrong. Try again." |
| `401` | | The page mints a new session and sends the request again, once. A socket refused for its token is tried again with a fresh one, then events are used |
| `503 consent_unavailable`, `503 try_unavailable`, or another 5xx | The store could not be read or counted | The start is tried again three times, then "That didn't get through. Try again." |
| `404 turns_unavailable` | The server keeps no turns | Nothing: the page asks over A2A |
| `404 chat_not_found` | Not the sender's chat, or none | "Something went wrong. Try again." |
| A `reset` frame | The cursor is beyond the chat | "That didn't get through. Try again." |
| `422` (`empty_message`, `message_too_long`, `turn_too_large`) | Refuses | "Something went wrong. Try again." |
| A card cannot be shown | | "This card could not be shown." |
| A path cannot be planned | The tool refuses; no card | The tutor says so plainly and offers to try again |
| A lesson cannot be made, or is still being made when the wait ends | The start card is `failed` or `making` | "The lesson could not be made." with "Try again", or "Making your lesson" until it is made |

A failed turn's message is shown but not stored, and the question goes as `unanswered` with the next message, so the tutor still reads it.

## 8. Extending the chat

**A tool.**
1. Write the function in `server/agent/` with a docstring, which the model reads. Return a plain `dict` for words, or an `Outcome` for an action or a card. Refuse with `refusal(...)` so the model is told nothing was done.
2. Add a `ToolSpec` to `TOOLS` in `server/agent/toolkit.py`. If it only reads, or hands the app an action, add it to `READ_ONLY_TOOLS` (`server/agent/tools_known.py`); otherwise a resumed turn that was cut off in it fails `unsafe_to_repeat`. `test_turn_alarm.py` fails if the two lists differ.
3. For a client action, add its model to `server/agent/reply.py`, its check and type to `web/lib/a2a/reply-data.ts` and a handler in `use-tutor-actions.ts`, and export the contract again (`scripts/export_reply_contract.py`).
4. Add the tool's name to `TUTOR_TOOLS` and to `chat.activity` in every locale (`web/locales/*.json`); `reply-data.test.ts` fails otherwise.
5. Tests: `test_agent_tools.py`, `test_tutor.py`, `test_model_reads_words.py`. A tool that makes things takes the turn's `Workshop` (`server/agent/workshop.py`), spends its budget, and is marked `makes` in its `ToolSpec`.

**A card or view.** A tool with a `ui` in its `ToolSpec` is listed over MCP. Add the `ui://` constant and the card model (`server/agent/cards.py`), a `UiResource` in `server/mcp/catalog.py`, and the view in `apps/server/ui` (`views/<name>.html`, `src/<name>/`). An app-only tool that the view calls is an `AppTool` (`server/agent/app_tools.py`). Tests: `test_mcp.py`, `test_mcp_sandbox.py`, `test_app_tools.py`, and the view's own tests in `apps/server/ui`.

**A skill.** Add `server/agent/skills/<name>/SKILL.md` with `name` and `description` front matter. The registry finds it and the catalogue lists it. The tests parse every file strictly, and `apps/server/scripts/measure_skill_loading.py` measures whether the model loads it.

**An event kind.** Add it to `server/chatlog/kinds.py`. If the page should see it, add it to `SHOWN` in `server/turns/relay.py` and `_FIELDS` in `server/turns/frames.py`, and to `parseFrame` in `web/lib/chat-turn/frames.ts`. Check that `docs/specs/ChatTurn.tla` still describes the turn.

## 9. Open risks and gaps

From [Security](SECURITY.md#open-risks), for the chat:

- **No revocation.** A session token lives until it expires.
- **The day's visitor count can be used up.** 3000 turns a day for all visitors, reached by about 15 networks. The chat then answers `429` to visitors until UTC midnight. Turnstile on `POST /api/session` would close it.
- **The limits are approximate.** Each Cloudflare location counts on its own, and the session count is soft.
- **A device id is a claim**, and the visitor id is the visitor's only credential.

Found while writing this page:

- **Production has no durable turns** by its committed config. Its chat loses a turn if the isolate dies, as CHAT_TURN_LOSS.md describes.
- **A reloaded page does not re-attach to a turn it started.** The server keeps the turn; the device does not show it.
- **Visitor chats are not expired.** I found nothing that deletes a visitor's chat events.
- **Native tool calls are off**, so the tutor's tools reach the model as text ([Development](DEVELOPMENT.md#configure)).
- **A visitor's topic chat does not know the lesson being read.** The server reads the lesson from the learner's record (`with_kept_lesson`), and a visitor session has none, so the tutor in a lesson's pane answers from the topic's name and the plan, not the slides.
- **The A2A fallback is not idempotent.** Each attempt gets a new message id, so a retry is a new turn (DURABLE_TURN.md, "Not here").
- **The A2A task store is per isolate**, so a client that resubscribes may reach an isolate that does not hold the task (CHAT_TURN_LOSS.md).
- **`card` and `notice` event kinds** are declared and never written.
