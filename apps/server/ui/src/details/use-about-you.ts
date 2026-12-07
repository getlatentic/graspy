import { useRef, useState } from "react";
import type { App } from "@modelcontextprotocol/ext-apps";
import type { AboutYou, FormAnswer } from "@/lib/content";
import { readViewState, writeViewState } from "@/shared/view-state";
import { finalCourse, limitCourse } from "./limit-course";
import { classesOf, narrows, visibleClasses } from "./visible-classes";

interface Answers {
  country: string;
  className: string;
  course: string;
}

interface Kept extends Answers {
  sent: boolean;
}

const isKept = (value: unknown): value is Kept => {
  const kept = value as Partial<Kept> | null;
  return (
    typeof kept?.country === "string" &&
    typeof kept.className === "string" &&
    typeof kept.course === "string" &&
    typeof kept.sent === "boolean"
  );
};

/** The message the form sends, in the words the server reads back (agent/about_you.py), whatever
 * language the learner reads the form in. The server finds the country by its code. */
export function answerText(form: AboutYou, answers: Answers): string {
  const where = `Country: ${form.names[answers.country]} (${answers.country}). Class: ${answers.className}`;
  return answers.course ? `${where}. Course: ${answers.course}.` : `${where}.`;
}

/** The country the form starts on; none when the form does not list it, and the select then starts
 * on its placeholder. */
const startingCountry = (form: AboutYou): string =>
  form.country && form.countries.includes(form.country) ? form.country : "";

/** The class the form starts on: the one it was given, when the starting country has it. */
const startingClass = (form: AboutYou): string => {
  const classes = classesOf(form, startingCountry(form));
  return form.className && classes.includes(form.className)
    ? form.className
    : "";
};

/** The form's answers. They are sent to the chat once, as the learner's next message, and kept as
 * sent only once the host has taken the message: a form closed while it was being sent opens again
 * for another try. A form answered stays answered, showing what was chosen; one the host refuses
 * is not. The host also says what was chosen when the conversation holds the answer, also after the form opened, which wins
 * over what this view kept: it survives a view that kept nothing. */
export function useAboutYou(
  app: App,
  viewUUID: string,
  form: AboutYou,
  answered?: FormAnswer | null,
) {
  const stateKey = `graspy.details.${viewUUID}`;
  const [own, setAnswers] = useState<Kept>(() =>
    readViewState(stateKey, isKept, {
      country: startingCountry(form),
      className: startingClass(form),
      course: "",
      sent: false,
    }),
  );
  const answers: Kept = answered ? { ...answered, sent: true } : own;
  const [showAll, setShowAll] = useState(false);
  // Not the state: a second press in the same frame reads the state before it changes.
  const sending = useRef(false);
  const [pending, setPending] = useState(false);
  const [refused, setRefused] = useState(false);
  const [clipped, setClipped] = useState(false);

  const keep = (next: Kept) => {
    setAnswers(next);
    writeViewState(stateKey, next);
  };

  const classes = visibleClasses(
    form,
    answers.country,
    answers.className,
    showAll,
  );
  const needsCourse =
    form.asksCourse !== false && form.afterSchool.includes(answers.className);
  const ready =
    classesOf(form, answers.country).includes(answers.className) &&
    (!needsCourse || finalCourse(answers.course) !== "");
  const locked = answers.sent || pending;

  const chooseCountry = (country: string) => {
    if (locked) return;
    const stays = classesOf(form, country).includes(answers.className);
    setShowAll(false);
    keep({ ...answers, country, className: stays ? answers.className : "" });
  };
  const chooseClass = (className: string) =>
    locked || keep({ ...answers, className });
  const writeCourse = (typed: string) => {
    if (locked) return;
    const { text, changed } = limitCourse(typed);
    setClipped(changed);
    keep({ ...answers, course: text });
  };

  const submit = async () => {
    if (sending.current || locked || !ready) return;
    sending.current = true;
    setPending(true);
    const answered = {
      country: answers.country,
      className: answers.className,
      course: needsCourse ? finalCourse(answers.course) : "",
    };
    try {
      const { isError } = await app.sendMessage({
        role: "user",
        content: [{ type: "text", text: answerText(form, answered) }],
      });
      setRefused(Boolean(isError));
      if (!isError) keep({ ...answered, sent: true });
    } catch (error) {
      console.error("Sending the details failed:", error);
      setRefused(true);
    } finally {
      sending.current = false;
      setPending(false);
    }
  };

  return {
    ...answers,
    sent: locked,
    classes,
    needsCourse,
    ready,
    answered: answers.sent,
    narrowed: narrows(form, answers.country),
    showAll,
    toggleShowAll: () => setShowAll((all) => !all),
    refused,
    clipped,
    chooseCountry,
    chooseClass,
    writeCourse,
    submit,
  };
}
