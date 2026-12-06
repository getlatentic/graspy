# API

Local base: `http://localhost:8081`. Interactive docs are at `/api/docs`, except in production.

## Session

Generation, the learner's record, `/a2a` and `/mcp` need a session token. It names the device, or, when someone signs in, their account and the learner the device learns as. Send `firebaseIdToken` with `deviceId`, and `learnerId` once the device has chosen a learner: Google verifies the token. Without a learner, or with one the account no longer holds, the token manages the account's learners only, and the learner's endpoints answer `409 learner_required`. The tutor chat is for an account's learner, and for a visitor with no account, whose turns are limited and keep no record (see Which endpoints need an account). Tokens are signed with HMAC-SHA256 and expire after 12 hours. The app gets a new one when a request returns `401`.

```bash
TOKEN=$(curl -sX POST localhost:8081/api/session -H 'content-type: application/json' \
  -d '{"deviceId":"my-device-01"}' | jq -r .token)
```

## REST

| Endpoint | Method | Token | Returns |
|---|---|---|---|
| `/api/health` | GET | | Liveness and environment |
| `/api/session` | POST | | A session token for `deviceId` |
| `/api/subjects/generate-stream` | GET | ✓ | Subjects for a country, language and level (SSE) |
| `/api/curriculum/generate-stream` | GET | ✓ | Subjects and their topics (SSE). With `system` and `level`, a subject whose curriculum graspy holds for that class takes its topics, and `sources` names the edition |
| `/api/curriculum/coverage` | GET | | Each class and subject with a held curriculum or voice lessons, and how they are grounded |
| `/api/curriculum/path` | GET | ✓ | Topics in order, from the learner's level to a `goal` |
| `/api/learner` | GET | ✓ | The record of the learner the session names, for `planId`: topics with a lesson or finished, and answers |
| `/api/learner/plan` | POST | ✓ | Keeps the record in step as the plan changes |
| `/api/learner/import` | POST | ✓ | Brings what an earlier app version kept on the device to the record, once |
| `/api/learner/curriculum` | GET, PUT | ✓ | The plan the learner's devices share. PUT keeps the newer by `updatedAt` and returns the plan to hold |
| `/api/learner/curriculum/join` | POST | ✓ | A device's first choice of a learner, returning the learner's one plan. A plan for the same country, language and class merges into the learner's and brings its progress; for another class, the newer plan wins whole |
| `/api/account/learners` | GET, POST | ✓ signed in | The account's learners; POST adds one, with `guardian: true` from their parent, guardian or themselves, and optionally the parent's `consent` to use graspy (see Consent). At most 8. Each learner, in the GET and the POST's answer, carries `serviceConsent` and `voiceConsent`, each `null` until a parent agreed |
| `/api/account/learners/{id}/consent` | PUT | ✓ signed in | The parent agrees to graspy teaching a learner who was added without consent (scope `service`). Body `{noticeVersion}` under the parent's session (the parent PIN, or a sign-in with Google just made), or `{noticeVersion, firebaseIdToken}` as for `consent` below, which Android sends. Returns `{noticeVersion, grantedAt}`; asked again, it replaces the earlier consent. Refused with the codes of Consent (`503 consent_not_kept` when it could not be written: send it again), and `404 no_such_learner` for a learner the account does not hold, including one removed while the sign-in was being checked |
| `/api/account/learners/{id}` | PATCH, DELETE | ✓ parent's session | Renames a learner, or forgets them with their record, plan, lessons, tutor conversations, voice lessons and the parent's consents |
| `/api/account/parent-session` | POST | ✓ signed in | The parent's own session, for what a child on the same device must not reach (a learner's voice recordings, TVs, agreeing for a learner). Body `{firebaseIdToken}`: a Firebase ID token from signing in with Google in the last 5 minutes, as for `consent` below, with the same refusals (`401 sign_in_stale`, `403 sign_in_other_account`, `403 sign_in_not_google`, `401 sign_in_invalid`). Returns `{token, expiresIn, signedIn}`; the token names the account and no learner, lasts 15 minutes, and carries `gate: google`. The web app makes this session from the parent PIN instead (below); this route is for deleting the account and for apps without the PIN |
| `/api/account/parent-pin` | GET, PUT | ✓ signed in | The parent PIN ([Parent PIN](PARENT_PIN.md)). GET answers `{hasPin, length, lockedUntil, disabled}` (`lockedUntil` in milliseconds, or `null`; `disabled` after 15 wrong tries since the last Google proof). `GET .../activity` lists what the parent has not seen (`{events: [{id, kind, at, count}]}`); `POST .../activity/acknowledge {upTo}` clears the events up to that id, for a parent's session from a Google sign-in of the last five minutes. PUT sets or replaces it: `{pin, firebaseIdToken}` (a Google sign-in in the last 5 minutes, which is also how a PIN that was forgotten is replaced) or `{pin, currentPin}`; `pin` is 6 to 8 digits and not a repeat, a run, a keypad pattern, a date or a common PIN (`422 pin_too_easy`); the response carries `tvsSignedOut` (TVs linked with the old PIN, signed out by a reset with Google). A change with `currentPin` is `409 pin_changed` if the PIN changed meanwhile. Returns the parent's session, `gate: google` or `gate: pin`, and ends the parent sessions made before. `401 sign_in_stale` when it carries no proof, `401 sign_in_reused` for a Google token that proved before (a token proves once, and must be later than the session it is sent under or the sign-in that session was made from) |
| `/api/account/parent-pin/verify` | POST | ✓ signed in | Body `{pin}`. The parent's session (`gate: pin`, 15 minutes) for the right PIN. `403 pin_wrong` with `attemptsLeft`; `403 pin_disabled` once the PIN is turned off; the fifth wrong PIN, and every attempt while locked, `429 pin_locked` with `lockedUntil` and `Retry-After`; `409 pin_not_set`; `429 rate_limited` |
| `/api/account/learners/{id}/session` | POST | ✓ signed in | A session as that learner. With `deviceId`, the device's own record joins them once. `403 consent_required` for a learner with no active `service` consent (Service consent is enforced) |
| `/api/account` | DELETE | ✓ parent's session from a Google sign-in just now | Needs the parent's session made by `POST /api/account/parent-session`, not the PIN's: `403 account_required` for any other session, `403 google_sign_in_required` for the PIN's. Forgets every learner and everything kept for them, then deletes graspy's Firebase user for the account (its email and name); the Google account itself is Google's. `503 account_record_not_removed` when Firebase could not be asked or refused: everything kept is already deleted, and the same call again deletes the user. A user Firebase no longer holds counts as deleted |
| `/api/tv-sign-in`, `/token`, `/continue`, `/cancel`, `/session`, `/sign-out` | POST | | A TV signs in from a phone: asks for a code, polls, continues once the person there confirms, cancels, renews its session (and gets a new credential) and signs out, each by a secret only it holds. See [TV sign-in](TV_SIGN_IN.md) |
| `/api/tv-sign-in/lookup`, `/approve`, `/deny`, `/devices` | POST, GET, DELETE | ✓ parent session | The parent's phone shows what a TV asks (holding it for the account), approves it for a learner with the last four characters of the code as the TV shows them, or denies it, and lists and removes the account's TVs. A child's, a stale or a TV's session is refused (`403`) |
| `/api/education/systems` | GET | | Every school system in the catalogue |
| `/api/education/countries/{country}` | GET | | A country's systems and classes, main system first |
| `/api/education/systems/{id}` | GET | | One system, such as `NG` or `GB-SCT` |

The app sends the level as the catalogue names it, such as `JSS 1 (Junior Secondary School), Nigeria, age 12`. Catalogue responses are cached for an hour.

## Streams

Each `-stream` endpoint sends server-sent events of JSON with a `type`:

| `type` | Meaning |
|---|---|
| `status` | Progress text |
| `subjects` / `result` | The subjects, or the curriculum's subjects and topics |
| `error` | Generation failed and the stream ends. `message` is safe to show |

A `ping` event comes every 20 seconds, so a proxy keeps the stream open. The stream ends with `data: [DONE]`.

## Tutor (A2A)

| Endpoint | Method | Token |
|---|---|---|
| `/.well-known/agent-card.json` | GET | |
| `/a2a` | POST: JSON-RPC, A2A 1.0 or 0.3, streamed | ✓ |

The `contextId` names the conversation. Send the learner's situation as message metadata under `learner`. Every field is optional and capped:

```json
{ "learner": { "country": "Nigeria", "language": "Yoruba", "gradeLevel": "JSS 1",
  "subject": "Mathematics", "subjectSlug": "mathematics", "topic": "Number Systems",
  "topics": ["Number Systems", "Fractions and Decimals"] } }
```

A reply is the answer as text plus a data part:

- `followUps`: the question the learner is most likely to ask next.
- `actions`: what the app should do. One of `open_topic`, `open_subject`, `add_topic`, `change_subjects`, `rebuild_plan`, `add_paths` (what the learner chose on a path card), `set_details` or `set_language`.
- `cards`: practice, reading, choice, About you, path or start-lesson cards, each an MCP Apps tool result for the app to show.

## Which endpoints need an account

A device's own session, which names no account, reaches the learner's record and plan, lessons, voice lessons, `/mcp` and `/mcp/public`, and the learner's chat is not among them. A signed-in account's learner has the chat once a parent has agreed. A visitor with no account has it too, without that, on a **visitor session** (`POST /api/session` with `{"visitor": <random id of 16 to 64 letters, digits, `-` or `_`>}` and no `deviceId` or sign-in): the page is text only, the server keeps no learner record of the turns, and it counts them, answering `429 try_limit` past a limit. A chat belongs to who began it, a learner or a visitor id: no other session can start, read, follow or stop it, and a chat made before owners were recorded belongs to its learner only ([Anonymous chat limits](SECURITY.md#anonymous-chat-limits)):

| Endpoints | Device's own session | Account session with no learner | Account session with a learner |
|---|---|---|---|
| `POST /a2a`, `POST /api/chats/{chat}/turns`, `GET /api/chats/{chat}/turns/{turn}/events`, the turn socket | `403 account_required`; a visitor session is served, no learner record kept, and starting a turn is counted and limited (`429 try_limit`) | `409 learner_required` | served, once the learner has an active `service` consent |
| `/api/learner/threads` | `403 account_required` | `409 learner_required` | served |
| `/api/account/...`, except the routes that start a session | `403 account_required` | served | served |
| the rest of `/api/learner` | served | `409 learner_required` | served |
| `/mcp/public` | open: no session | open | open |

Stopping a turn (`POST /api/chats/{chat}/turns/{turn}/stop`) asks for a session only, so that a turn can always end. A conversation a device kept while signed out stays on the device; the first learner chosen after signing in takes it with the rest of the device's record, and it is sent with the next thread sync.

## Views (MCP)

`/mcp` is a stateless MCP server over Streamable HTTP. It lists the tools that show UI (`give_practice`, `give_passage`, `give_choice`, `give_lesson`), the app-only tools their views call, and the `ui://` resources. A lesson is not a REST endpoint: the app calls `give_lesson` and frames the view it returns.

It also lists four tools an assistant speaks from, visible to the model only and with no view: `next_question(topic, level)`, `check_answer(question_id, answer)`, `hint(question_id, step)` and `show_working(question_id)`. The questions are made in code from a topic, a level and a seed (addition, subtraction, multiplication, sharing, parts of a number), and the `question_id` names those three, so the server keeps nothing between calls. `check_answer` hears the answer as digits or words (`twelve mangoes`) and is the only thing that marks it right or wrong; its feedback never contains the answer. `apps/alexa` is an assistant that calls them.

`/mcp/public` offers only those four tools to an assistant that cannot sign a child in, such as an Alexa+ add-on. It needs no session, lists no views, and answers `Unknown tool` for every other tool: none of the four reads or writes a learner's record. It spends the API's request budget.

## Voice

Voice lessons for the learner the session names: an account's learner or a signed-out device. They run on the Worker only; under uvicorn every endpoint answers `503 voice_unavailable`. Their errors carry `detail` as a sentence, as the Android app reads them.

| Endpoint | Method | Returns |
|---|---|---|
| `/api/voice/lesson` | GET | The teacher's next step (`move`), for `learner_class`, `language` (`en`, `yo`, `pcm`) and optionally `plan`, the lesson the learner opened. The step is recorded as offered |
| `/api/voice/catalogue` | GET | Every lesson of `learner_class`, with where the learner stands on it |
| `/api/voice/lesson/events` | POST | Records that the learner heard `plan_id` and `event_id`. `409` for a step never offered |
| `/api/voice/teacher-audio/{utterance}` | GET | The teacher's voice for a lesson line, in `language`, with an `ETag`. `If-None-Match` with it answers `304`. Ogg Opus, or MP3 with `format=mp3` for a browser that cannot play Opus. English lines are served as the MP3 recorded in YarnGPT's Idera once it is published, whatever `format` asks for, and as Spitch's Lucy until then; the `X-Graspy-Voice-Provider` header names the one served |
| `/api/voice/samples` | POST | A new recording's metadata, with an `Idempotency-Key` header. `201` with `sample_id` and `upload_path`; the same key and metadata again answer `200` with the same sample, other metadata `409`. `lesson_language` (`en`, `yo` or `pcm`) is the language the teacher marks and replies in; English when it is missing |
| `/api/voice/samples/{id}/audio` | PUT | The recording: WAV or Ogg (`415` otherwise), a positive `Content-Length` (`411`), at most 10 MiB (`413`). Once it answers `200` graspy holds the recording, and the phone or browser may delete its own copy (see Recordings) |
| `/api/voice/samples/{id}/evaluation` | POST | Marks the recording and returns the turn: `decision` (`correct`, `try_again`, `not_understood`), `feedback`, `transcript`. `409` when it answers a step the learner was never offered; `502` when recognition or marking failed, `422` when the audio held no speech. A failed marking is tried again no sooner than 2 minutes after the first attempt failed, and 30 minutes after the second; until then the recording answers `202` as if still being marked, with the wait left in `retry_after_ms` and a `Retry-After` header, and no attempt is spent. One whose marking failed 3 times is not tried again: `409 marking_failed` |
| `/api/voice/samples/{id}/reply-audio` | GET | The teacher's voice for the turn's `feedback`, as Ogg Opus or with `format=mp3` |

A recording's metadata needs `speaker_id`, `language_pair` (`yo-en` or `pcm-en`), `task`, `topic` and `consent: {"granted": true}`. With `plan_id` and `event_id` it answers that lesson step, and its `prompt_id` must be one that step asks; `400` otherwise. Another learner's sample is `404`. Marking a recording spends the generation budget; the rest spend the API's.

### Consent

A parent's consent is kept for one learner, in one of two scopes. Consent is only ever asked of a parent who has just signed in with Google, and every consent names the version of the notice the parent was shown; the notice's text is below and clients must show it, unchanged, before agreeing.

| Scope | Agrees to | Recorded by | In the learner as |
|---|---|---|---|
| `service` | graspy teaching this learner at all | `consent` sent with `POST /api/account/learners`, or `PUT /api/account/learners/{id}/consent` for a learner added without it | `serviceConsent`: `{noticeVersion, grantedAt}` |
| `recordings` | keeping this learner's voice recordings, for 30, 90 or 365 days | `PUT .../voice/consent` (Recordings) | `voiceConsent`: `{noticeVersion, retentionDays}` |

`POST /api/account/learners` takes `{name, guardian: true}` as before, and, when the parent has agreed, also `consent: {noticeVersion}`, sent under the parent's session (the PIN's or Google's), or `consent: {noticeVersion, firebaseIdToken}` where `firebaseIdToken` is a fresh Firebase ID token from signing in again with Google, which must belong to the session's own account and have been issued by a sign-in within the last 5 minutes. A `consent` with no token under a session that is not the parent's is `403 account_required`. Which of the two the parent passed is kept with the consent: its `gate` is `google` (a sign-in sent with it, or a session made from one) or `pin` (docs/PARENT_PIN.md says why that is weaker evidence). Every consent given before the PIN is `google`. With `consent` valid, the learner is added and the consent recorded; without it, the learner is added and nothing is recorded. With `consent` that does not hold, no learner is added: `400 notice_unknown` for a notice that does not exist, `401 sign_in_invalid` for a token Google does not vouch for, `401 sign_in_stale` for a sign-in older than 5 minutes or a token that does not say when it was, `403 sign_in_other_account` for another account's token, `403 sign_in_not_google` for a sign-in that was not with Google, `503 consent_unavailable` where consent cannot be kept (outside the Worker), and `503 consent_not_kept` when the consent could not be written: the learner is rolled back: their entry in the account's list and any consent row the failed write left, since nothing else is kept for a new learner yet and the stores that failed may be the ones a full removal would use, so the request can simply be sent again. A learner removed from another device between the add and the consent answers `404 no_such_learner`, and no consent is left. If that rollback itself fails, the answer is the same `503 consent_not_kept`, but the learner stays in the account without consent, and a retry adds a second one: the app should list the learners again before it retries, and may agree for the one that is there with `PUT /api/account/learners/{id}/consent`. A learner without `serviceConsent` is not served: see Service consent is enforced.

Notice 1 of scope `service`:

> graspy teaches this learner with their name, class, language, questions, answers and voice. It sends them to Cloudflare, Amazon, Intron and Spitch to work. You can delete this learner and everything graspy keeps about them at any time.

Notice 1 of scope `recordings`, with the days the parent picks in place of the brackets:

> graspy will keep this learner's voice recordings for [30 / 90 / 365] days so you can listen to them and delete them. They are sent to Intron and Cloudflare to check the answers. You can delete any recording, or stop keeping them, at any time.

### Recordings

A recording is deleted as soon as its turn has ended (marked, heard to hold no speech, or failed on its last attempt), unless a parent agreed to keep the learner's recordings. Until then it stays, because a failed marking is tried again from the same audio. The transcript and the result stay either way, until the learner or the account is removed. A recording that was uploaded and never marked is deleted after a day, and so is what an upload put when it began a day ago and never finished (the phone or browser sends the audio again if it wants the sample marked). The server decides all of this from the learner's consent when the turn ends: a phone or browser sends nothing about it, and may delete its own copy once the upload was answered `200` (or the create answered `state: ready`), since graspy has the audio then. A marked turn asked for again answers with its result, audio or not; one never marked whose audio has gone answers `409 audio_not_ready`, and the answer cannot be sent again.

With a parent's consent a recording is kept until `expiresAt`, the days the parent chose counted from the end of its turn, and then deleted. Consent is one learner's, is given only by a signed-in account, and can be withdrawn at any time. A consent withdrawn while a recording is being marked wins: that recording is deleted. Recordings already kept stay until they expire, unless the parent asks for them to go. A parent changing the days changes the recordings made afterwards, not those already kept.

These need the parent's own session (made by the PIN, or by `POST /api/account/parent-session`) and a learner the account holds. A device's own session, a learner's session and a plain account session, which carry the account but are not made from a sign-in just now, answer `403 account_required`; another account's learner is `404 no_such_learner`. Bodies and queries are camelCase.

| Endpoint | Method | Returns |
|---|---|---|
| `/api/account/learners/{id}/voice` | GET | `{consent, recordings, nextBefore, nextBeforeId}`. `consent` is `{noticeVersion, retentionDays, grantedAt}` or `null`. `recordings` are the kept ones, newest first, up to `limit` (1 to 200, 100 by default) after the cursor `before` (milliseconds) and `beforeId`: with none, the newest page; `before=0` is an empty page: each `{id, recordedAt, expiresAt, lesson, transcript, durationSeconds, bytes}`, with times in milliseconds since the epoch, `lesson` the lesson's title or `null`, `transcript` the words the teacher heard or `null`, and `durationSeconds` `null` for anything but the apps' own WAV. `nextBefore` and `nextBeforeId` are the `before` and `beforeId` for the next page, or `null` on the last. Send both: two recordings can share a millisecond. `before` is at most 2^52 |
| `/api/account/learners/{id}/voice/consent` | PUT | Agrees to keep this learner's recordings (scope `recordings`). Body `{noticeVersion, retentionDays}`, or with `firebaseIdToken` (a fresh Firebase ID token from signing in again with Google, optional): `noticeVersion` is the notice the parent was shown (only `1` exists) and `retentionDays` is `30`, `90` or `365`. The consent keeps which gate the parent's session came from, or `google` when a token was sent. Returns `{noticeVersion, retentionDays, grantedAt}` |
| `/api/account/learners/{id}/voice/consent` | DELETE | Stops keeping recordings. With `?deleteRecordings=true` it also deletes every kept one. Returns `{deleted, more}`; while `more` is `true`, call it again. Asked twice it answers the same |
| `/api/account/learners/{id}/voice/recordings/{sampleId}/audio` | GET | The recording itself, with its own `Content-Type` (`audio/wav` from the apps), never cached. `404 recording_gone` when it is not kept, has expired or was deleted |
| `/api/account/learners/{id}/voice/recordings/{sampleId}` | DELETE | Deletes that recording, its object in the bucket included. `204` also when it is already gone |
| `/api/account/learners/{id}/voice/recordings` | DELETE | Deletes the kept recordings a call can, and returns `{deleted, more}`; while `more` is `true`, call it again |

Agreeing needs the parent's session, which is 15 minutes from typing the PIN or signing in with Google again; a `firebaseIdToken` sent with the request counts as a fresh sign-in too. It is refused with the codes of Consent above, and `422` for days other than 30, 90 or 365. Nothing is kept for a refusal.


## Threads

`/api/learner/threads` shares a signed-in account's learner's tutor conversations between their devices; a device signed out keeps its own. `POST` takes the threads a device has not sent and returns `{seq}`. `GET` returns what changed after `since` (default 0), up to `upTo`, continuing from the cursor `after`; `since` and `upTo` are at most 2^52, and above that, like a cursor the server does not know, the answer is `422`.

### Service consent is enforced

A learner is served only while the server holds an active `service` consent for them. Without one, these answer `403` with `detail.code` `consent_required`, whatever the session: `POST /api/account/learners/{id}/session`, `/api/learner` and everything under it (the record, plan, curriculum and `/api/learner/threads`), `/api/chats` (starting and following a turn, and the turn socket), `/api/voice` (lessons, samples and evaluations), `/a2a` and `/mcp`. The check is made on every request, not when the session is minted: a session minted before a parent agreed is refused until they do, and one minted while the consent was active is refused once it is not. A consent is checked by reading it, with a 3 second limit: where it cannot be read in time the answer is `503 consent_unavailable`, never service on a guess.

Left open so a parent can agree, or so a turn can end: `POST /api/chats/{chat}/turns/{turn}/stop`, `POST /api/session` (including with a `learnerId`, which a device uses to restore its session), every route under `/api/account`, `GET /api/education`, `/api/curriculum` and `/api/subjects`, and `/mcp/public`. A device's own session, and an account session that names no learner, name no learner a parent could agree for, and pass. Where no consent store is bound (a local server without the Worker's bindings) nothing is checked; a server started as `production` or `staging` without the bindings does not start.

A client turns `consent_required` into the agreement step: the learner's pages show the notice above and `PUT /api/account/learners/{id}/consent` records it, after which the same calls are served.

## Errors

| Status | Meaning |
|---|---|
| 401 | No token (`session_required`), or a malformed, forged or expired one (`session_invalid`). The body is the same on `/api`, `/a2a` and `/mcp`. A sign-in Google refused is `sign_in_invalid`, and one for a consent that is older than 5 minutes, or does not say when it was, is `sign_in_stale` |
| 403 | A device's session asked for the tutor chat or for the account's learners, or a session that is not the parent's for a learner's voice recordings (`account_required`), or a consent came with a sign-in that is another account's (`sign_in_other_account`) or was not with Google (`sign_in_not_google`), or the learner has no active service consent (`consent_required`) |
| 409 | An account session asked for a learner's record or the tutor chat (`learner_required`), or the account holds 8 learners (`too_many_learners`) |
| 422 | Invalid request. `detail` names the field, never the value. Among others: `retentionDays` other than 30, 90 or 365 for a consent, and a `before`, `since` or `upTo` above 2^52 |
| 503 | Voice lessons outside the Worker (`voice_unavailable`), consent that cannot be kept outside the Worker, or cannot be read to decide whether a learner is served (`consent_unavailable`), a consent that could not be written, which is safe to send again (`consent_not_kept`), sign-in not set up (`sign_in_off`), or Google could not check a sign-in and a later try may pass (`sign_in_unchecked`) |
| 429 | Rate limited. Wait `Retry-After` seconds |
| 5xx | Server failure. The details are logged, not returned |

Voice errors keep the shape the Android app was built against: `{"detail": text, "code": …}`, with the code on every `409` (`step_not_offered`, `audio_not_ready`, `unsupported_prompt`, `idempotency_conflict`, `marking_failed`) and on `no_speech` and `provider_failure`. The parent's routes (Recordings) put `{"error", "code"}` in `detail`, as the account routes do.
