import { useRef, useState } from "react";
import type { App } from "@modelcontextprotocol/ext-apps";
import type { SubjectAnswer } from "@/lib/content";
import { readViewState, writeViewState } from "@/shared/view-state";
import { answerText, cleanGoal, cutTo, MAX_GOAL } from "./answer-text";

const isGoal = (value: unknown): value is string | null =>
  value === null || (typeof value === "string" && value !== "");

/** A subject tapped or a goal typed is the learner's answer: it goes to the chat as their next
 * message, once. A card answered stays answered, showing what was chosen; one the host refuses is
 * not. The host also says what was chosen when the conversation holds the answer, which wins over
 * what this view kept: it survives a view that kept nothing. */
export function useSubjectPick(
  app: App,
  viewUUID: string,
  answered?: SubjectAnswer | null,
) {
  const stateKey = `graspy.subjects.${viewUUID}`;
  const [kept, setKept] = useState<string | null>(() =>
    readViewState(stateKey, isGoal, null),
  );
  const [typed, setTyped] = useState("");
  // Not the state: a second tap in the same frame reads the state before it changes.
  const sending = useRef(false);
  const [pending, setPending] = useState(false);
  const [refused, setRefused] = useState(false);
  const goal = answered?.goal ?? kept;

  const keep = (next: string | null) => {
    setKept(next);
    writeViewState(stateKey, next);
  };

  const send = async (wanted: string) => {
    const chosen = cleanGoal(wanted);
    if (sending.current || goal !== null || chosen === "") return;
    sending.current = true;
    setPending(true);
    try {
      const { isError } = await app.sendMessage({
        role: "user",
        content: [{ type: "text", text: answerText(chosen) }],
      });
      setRefused(Boolean(isError));
      if (!isError) keep(chosen);
    } catch (error) {
      console.error("Sending the subject failed:", error);
      setRefused(true);
    } finally {
      sending.current = false;
      setPending(false);
    }
  };

  return {
    goal,
    answered: goal !== null,
    locked: goal !== null || pending,
    typed,
    canSend: cleanGoal(typed) !== "",
    refused,
    write: (text: string) => setTyped(cutTo(text, MAX_GOAL)),
    choose: send,
    submit: () => send(typed),
  };
}
