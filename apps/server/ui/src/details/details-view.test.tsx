// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

type Created = {
  ontoolresult?: (params: unknown) => void;
  onhostcontextchanged?: (changed: object) => void;
  getHostContext: () => object;
  sendMessage: ReturnType<typeof vi.fn>;
  callServerTool: ReturnType<typeof vi.fn>;
};
const app: Created = {
  getHostContext: () => ({ theme: "light", locale: "en" }),
  sendMessage: vi.fn(),
  callServerTool: vi.fn(),
};

/** The server as it answers a form it accepts: the answer as the form shows it
 * (agent/details_answer.py). */
const accepted = async ({
  arguments: answer,
}: {
  arguments: Record<string, unknown>;
}) => ({
  content: [{ type: "text", text: "They answered the About you form." }],
  structuredContent: answer,
});

/** What the form sent the server, as the tool's arguments. */
const sent = () => app.callServerTool.mock.calls[0][0].arguments;
vi.mock("@modelcontextprotocol/ext-apps/react", () => ({
  useApp: ({ onAppCreated }: { onAppCreated: (created: Created) => void }) => {
    onAppCreated(app);
    return { app, error: null };
  },
}));

const { DetailsView } = await import("./details-view");

const FORM = {
  country: "SK",
  countries: ["NG", "SK", "GB", "CZ", "MM"],
  names: {
    NG: "Nigeria",
    SK: "Slovakia",
    GB: "United Kingdom",
    CZ: "Czechia",
    MM: "Myanmar",
  },
  classLists: [
    ["JSS 1", "JSS 2", "Undergraduate", "Graduate"],
    ["Grade 1", "Grade 7", "Secondary Year 4", "Undergraduate", "Graduate"],
  ],
  classListOf: { NG: 0, SK: 1, GB: 1, CZ: 1, MM: 1 },
  afterSchool: ["Undergraduate", "Graduate"],
};

const card = (form: object = FORM) => ({
  content: [
    {
      type: "text",
      text: "A form asking the learner their country and class.",
    },
  ],
  structuredContent: form,
  _meta: { viewUUID: "b".repeat(32) },
});

const withMeta = (meta: object, form: object = FORM) => ({
  ...card(form),
  _meta: { viewUUID: "b".repeat(32), ...meta },
});

function open(result: unknown = card()) {
  render(<DetailsView />);
  act(() => app.ontoolresult?.(result));
}

/** An answered form is a list of questions, each with its answer. */
function expectAnswers(rows: [string, string | RegExp][]) {
  for (const [question, answer] of rows) {
    const term = screen.getByText(question);
    expect(term.tagName).toBe("DT");
    expect(term.nextElementSibling?.textContent).toMatch(answer);
  }
}

const country = () => screen.getByRole("combobox") as HTMLSelectElement;
const buttonNames = () =>
  screen
    .getAllByRole("button")
    .map((button) => button.textContent)
    .filter((name) => name !== "Continue");
const pressed = (name: string) =>
  screen.getByRole("button", { name }).getAttribute("aria-pressed");
const choose = (name: string) =>
  fireEvent.click(screen.getByRole("button", { name }));
const cont = () =>
  screen.getByRole("button", { name: "Continue" }) as HTMLButtonElement;

beforeEach(() => {
  localStorage.clear();
  app.sendMessage = vi.fn().mockResolvedValue({});
  app.callServerTool = vi.fn(accepted);
});
afterEach(cleanup);

describe("the About you form", () => {
  it("shows nothing for a result that is not a form", () => {
    open(card({ ...FORM, countries: [] }));

    expect(screen.queryByRole("form")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("starts on the country it was given, named in words, with every country to choose", () => {
    open();

    expect(country().value).toBe("SK");
    expect(country().selectedOptions[0].textContent).toBe("Slovakia");
    expect(Array.from(country().options).map((o) => o.textContent)).toEqual([
      "Czechia",
      "Myanmar",
      "Nigeria",
      "Slovakia",
      "United Kingdom",
    ]);
  });

  it("shows the classes of that country, then Undergraduate and Graduate", () => {
    open();

    expect(buttonNames()).toEqual([
      "Grade 1",
      "Grade 7",
      "Secondary Year 4",
      "Undergraduate",
      "Graduate",
    ]);
  });

  it("lists the classes again when the country changes, with no call to the server", () => {
    open();

    fireEvent.change(country(), { target: { value: "NG" } });

    expect(buttonNames()).toEqual([
      "JSS 1",
      "JSS 2",
      "Undergraduate",
      "Graduate",
    ]);
    expect(app.sendMessage).not.toHaveBeenCalled();
  });

  it("keeps a class both countries have and drops one the new country lacks", () => {
    open();
    choose("Undergraduate");
    fireEvent.change(country(), { target: { value: "NG" } });
    expect(pressed("Undergraduate")).toBe("true");

    choose("JSS 2");
    fireEvent.change(country(), { target: { value: "SK" } });

    expect(
      screen
        .queryAllByRole("button", { pressed: true })
        .map((button) => button.textContent),
    ).toEqual([]);
  });

  it("cannot continue until a class is chosen", () => {
    open();

    expect(cont().disabled).toBe(true);
    choose("Grade 7");
    expect(cont().disabled).toBe(false);
  });

  it("starts on no country when none was suggested, and cannot continue until one is chosen", () => {
    open(card({ ...FORM, country: null }));

    expect(country().value).toBe("");
    expect(screen.getByText("Choose your country")).toBeTruthy();
    expect(buttonNames()).toEqual([]);
    expect(cont().disabled).toBe(true);

    fireEvent.change(country(), { target: { value: "SK" } });
    choose("Grade 7");
    expect(cont().disabled).toBe(false);
  });

  it("starts on the country and class it was given, and sends them on Continue", async () => {
    open(card({ ...FORM, country: "NG", className: "JSS 2" }));

    expect(country().value).toBe("NG");
    expect(pressed("JSS 2")).toBe("true");
    expect(cont().disabled).toBe(false);

    await act(async () => {
      fireEvent.click(cont());
    });
    expect(sent()).toEqual({ country: "NG", className: "JSS 2", course: "" });
  });

  it("lets the learner change a class it started on", () => {
    open(card({ ...FORM, country: "NG", className: "JSS 2" }));
    choose("JSS 1");

    expect(pressed("JSS 1")).toBe("true");
    expect(pressed("JSS 2")).toBe("false");
  });

  it("carries no class of the old country after the country changes", async () => {
    open(card({ ...FORM, country: "NG", className: "JSS 2" }));
    fireEvent.change(country(), { target: { value: "SK" } });

    expect(pressed("Grade 7")).toBe("false");
    expect(cont().disabled).toBe(true);
    choose("Grade 7");
    await act(async () => {
      fireEvent.click(cont());
    });
    expect(sent()).toEqual({ country: "SK", className: "Grade 7", course: "" });
  });

  it("starts on no class when the country it was given is not one the form lists", () => {
    open(card({ ...FORM, country: "AQ", className: "JSS 2" }));

    expect(country().value).toBe("");
    expect(cont().disabled).toBe(true);
    expect(buttonNames()).toEqual([]);
  });

  it("asks for the course when it starts on Undergraduate", () => {
    open(card({ ...FORM, country: "NG", className: "Undergraduate" }));

    expect(screen.getByLabelText("What do you study?")).toBeTruthy();
    expect(cont().disabled).toBe(true);
  });

  it("starts on no class when the one it was given is not the country's", () => {
    open(card({ ...FORM, country: "NG", className: "Grade 7" }));

    expect(country().value).toBe("NG");
    expect(cont().disabled).toBe(true);
  });

  it("sends the answers as the learner's message when Continue is pressed", async () => {
    open();
    choose("Grade 7");

    await act(async () => {
      fireEvent.click(cont());
    });

    expect(app.callServerTool).toHaveBeenCalledWith({
      name: "answer_details",
      arguments: { country: "SK", className: "Grade 7", course: "" },
    });
    expect(app.sendMessage).toHaveBeenCalledWith({
      role: "user",
      content: [{ type: "text", text: "Continue" }],
    });
  });

  it("sends the country the learner changed it to, named in English", async () => {
    open();
    fireEvent.change(country(), { target: { value: "NG" } });
    choose("JSS 2");

    await act(async () => {
      fireEvent.click(cont());
    });

    expect(sent()).toEqual({ country: "NG", className: "JSS 2", course: "" });
  });

  it("asks for a course only after Undergraduate or Graduate, and sends it", async () => {
    open();
    expect(screen.queryByLabelText("What do you study?")).toBeNull();

    choose("Undergraduate");
    expect(cont().disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("What do you study?"), {
      target: { value: "  Civil engineering " },
    });
    expect(cont().disabled).toBe(false);
    await act(async () => {
      fireEvent.click(cont());
    });

    expect(sent()).toEqual({
      country: "SK",
      className: "Undergraduate",
      course: "Civil engineering",
    });

    cleanup();
    open();
    expectAnswers([["What do you study?", "Civil engineering"]]);
  });

  it("asks no course of a learner who already said what they want to learn, and sends the level alone", async () => {
    open(card({ ...FORM, asksCourse: false }));

    choose("Undergraduate");
    expect(screen.queryByLabelText("What do you study?")).toBeNull();
    expect(cont().disabled).toBe(false);
    await act(async () => {
      fireEvent.click(cont());
    });

    expect(sent()).toEqual({
      country: "SK",
      className: "Undergraduate",
      course: "",
    });
  });

  it("asks the course of a form that names nothing of it, as one kept before it could", () => {
    open(card({ ...FORM, asksCourse: true }));
    choose("Graduate");
    expect(screen.getByLabelText("What do you study?")).toBeTruthy();

    cleanup();
    open();
    choose("Graduate");
    expect(screen.getByLabelText("What do you study?")).toBeTruthy();
  });

  it("has no language field", () => {
    open();

    expect(screen.queryByLabelText("Language")).toBeNull();
    expect(screen.getAllByRole("combobox")).toHaveLength(1);
  });

  it("does not ask a country the learner already said, and sends it with their class", async () => {
    open(card({ ...FORM, country: "NG", asksCountry: false }));

    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.getByRole("button", { name: "JSS 1" })).toBeTruthy();

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "JSS 2" }));
    });
    await act(async () => {
      fireEvent.click(cont());
    });
    expect(sent()).toEqual({ country: "NG", className: "JSS 2", course: "" });
  });

  it("does not ask a class the learner already said, and sends it with their country", async () => {
    open(
      card({
        ...FORM,
        country: "SK",
        className: "Grade 7",
        asksClass: false,
      }),
    );

    expect(screen.queryByRole("button", { name: "Grade 1" })).toBeNull();
    expect(country().value).toBe("SK");
    expect(cont().disabled).toBe(false);

    await act(async () => {
      fireEvent.click(cont());
    });
    expect(sent()).toEqual({ country: "SK", className: "Grade 7", course: "" });
  });

  it("ignores a form whose asksCountry is not a flag", () => {
    open(card({ ...FORM, asksCountry: "no" }));

    expect(screen.queryByRole("form")).toBeNull();
  });

  it("ignores a form whose asksCourse is not a flag", () => {
    open(card({ ...FORM, asksCourse: "no" }));

    expect(screen.queryByRole("form")).toBeNull();
  });

  it("takes the course away again when a school class is chosen instead", () => {
    open();
    choose("Undergraduate");
    expect(screen.getByLabelText("What do you study?")).toBeTruthy();

    choose("Grade 7");

    expect(screen.queryByLabelText("What do you study?")).toBeNull();
  });

  it("can be sent from the keyboard: the form submits on Enter in the course field", async () => {
    open();
    choose("Graduate");
    const course = screen.getByLabelText("What do you study?");
    fireEvent.change(course, { target: { value: "Law" } });

    await act(async () => {
      fireEvent.submit(course.closest("form")!);
    });

    expect(app.sendMessage).toHaveBeenCalledOnce();
  });

  it("is made of controls the keyboard reaches: a select, buttons and an input", () => {
    open();
    choose("Graduate");

    const form = screen.getByRole("form");
    const controls = Array.from(form.querySelectorAll("select, button, input"));
    expect(controls.length).toBeGreaterThan(5);
    for (const control of controls) {
      expect(control.getAttribute("tabindex")).toBeNull();
    }
    expect(screen.getByLabelText("Country")).toBe(country());
  });

  it("sends one message for a double press", async () => {
    open();
    choose("Grade 7");

    await act(async () => {
      fireEvent.click(cont());
      fireEvent.click(cont());
    });

    expect(app.sendMessage).toHaveBeenCalledOnce();
  });

  it("stays answered, showing what was chosen, and cannot be changed", async () => {
    open();
    choose("Grade 7");
    await act(async () => {
      fireEvent.click(cont());
    });
    cleanup();

    open();

    expectAnswers([
      ["Country", /Slovakia/],
      ["Class", "Grade 7"],
    ]);
  });

  it("moves the focus to the answers when the form is answered, and takes none when opened answered", async () => {
    open();
    choose("Grade 7");
    cont().focus();

    await act(async () => {
      fireEvent.click(cont());
    });

    expect(document.activeElement).toBe(
      screen.getByText("Country").closest("dl"),
    );
    cleanup();
    open();
    expect(document.activeElement).toBe(document.body);
  });

  it("is told to wait while graspy is still answering, and can be pressed again", async () => {
    app.sendMessage = vi.fn().mockResolvedValue({ isError: true });
    open();
    choose("Grade 7");

    await act(async () => {
      fireEvent.click(cont());
    });

    expect(screen.getByRole("status").textContent).toContain("Not now");
    expect(cont().disabled).toBe(false);
    expect(country().disabled).toBe(false);
  });

  it.each([
    ["refuses the answer", { isError: true, content: [] }],
    ["answers with nothing to show", { content: [] }],
  ])(
    "sends no message when the server %s, and can be pressed again",
    async (_, refusal) => {
      app.callServerTool = vi.fn().mockResolvedValue(refusal);
      open();
      choose("Grade 7");

      await act(async () => {
        fireEvent.click(cont());
      });

      expect(app.sendMessage).not.toHaveBeenCalled();
      expect(screen.getByRole("status").textContent).toContain("Not now");
      expect(cont().disabled).toBe(false);
    },
  );

  it("shows the answer as the server checked it once answered", async () => {
    app.callServerTool = vi.fn().mockResolvedValue({
      content: [],
      structuredContent: { country: "SK", className: "Grade 1", course: "" },
    });
    open();
    choose("Grade 7");

    await act(async () => {
      fireEvent.click(cont());
    });

    expect(screen.queryByRole("button")).toBeNull();
    expectAnswers([["Class", "Grade 1"]]);
  });

  it("shows the catalogue's name of a country, whatever the runtime would call it", async () => {
    open();
    fireEvent.change(country(), { target: { value: "CZ" } });
    choose("Grade 7");

    await act(async () => {
      fireEvent.click(cont());
    });

    expect(sent()).toEqual({ country: "CZ", className: "Grade 7", course: "" });
  });

  it("opens again for another try when it was closed while the message was being sent", async () => {
    let finish: (value: object) => void = () => undefined;
    app.sendMessage = vi.fn().mockReturnValue(new Promise((r) => (finish = r)));
    open();
    choose("Grade 7");
    await act(async () => {
      fireEvent.click(cont());
    });
    expect(cont().disabled).toBe(true);
    cleanup();

    open();

    expect(cont().disabled).toBe(false);
    expect(country().disabled).toBe(false);
    finish({});
  });

  it("is kept as sent only once the message was taken", async () => {
    open();
    choose("Grade 7");

    await act(async () => {
      fireEvent.click(cont());
    });
    cleanup();
    open();

    expect(screen.queryByRole("button")).toBeNull();
    expectAnswers([
      ["Country", /Slovakia/],
      ["Class", "Grade 7"],
    ]);
  });

  it("starts with a placeholder and no classes for a country the form does not know", () => {
    open(card({ ...FORM, country: "AQ" }));

    expect(country().value).toBe("");
    expect(screen.getByText("Choose your country")).toBeTruthy();
    expect(buttonNames()).toEqual([]);
  });

  it("orders the countries as the host's language does, which differs by language", () => {
    const names = { AL: "Albania", ZM: "Zambia", AX: "Åland Islands" };
    const ordered = () =>
      Array.from(country().options).map((option) => option.textContent);
    open(
      card({
        ...FORM,
        country: null,
        countries: ["AL", "ZM", "AX"],
        names,
        classListOf: { AL: 0, ZM: 0, AX: 0 },
      }),
    );

    expect(ordered().filter(Boolean)).toContain("Albania");
    act(() => app.onhostcontextchanged?.({ locale: "en" }));
    expect(ordered().slice(-3)).toEqual(["Åland Islands", "Albania", "Zambia"]);
    act(() => app.onhostcontextchanged?.({ locale: "sv" }));
    expect(ordered().slice(-3)).toEqual(["Albania", "Zambia", "Åland Islands"]);
  });

  it("sends a long course whole, and cleans what cannot stay, saying so", async () => {
    open();
    choose("Graduate");
    const course = screen.getByLabelText("What do you study?");
    fireEvent.change(course, {
      target: {
        value: "Bachelor of Science in Electrical and Electronic Engineering",
      },
    });
    expect(screen.queryByRole("alert")).toBeNull();

    fireEvent.change(course, { target: { value: "Law; Economics!" } });
    expect(screen.getByRole("alert").textContent).toBe(
      "Some characters were removed.",
    );
    expect((course as HTMLInputElement).value).toBe("Law Economics");
    fireEvent.change(course, {
      target: {
        value: "Bachelor of Science in Electrical and Electronic Engineering",
      },
    });
    await act(async () => {
      fireEvent.click(cont());
    });

    expect(sent()).toEqual({
      country: "SK",
      className: "Graduate",
      course: "Bachelor of Science in Electrical and Electronic Engineering",
    });
  });

  it("limits a course to twelve words and normalises lookalike letters", () => {
    open();
    choose("Graduate");
    const course = screen.getByLabelText(
      "What do you study?",
    ) as HTMLInputElement;

    fireEvent.change(course, {
      target: {
        value: Array.from({ length: 20 }, (_, n) => `w${n}`).join(" "),
      },
    });
    expect(course.value.split(" ")).toHaveLength(12);

    fireEvent.change(course, { target: { value: "Ｌａｗ" } });
    expect(course.value).toBe("Law");
  });

  it("shows an answered form as answered when the host says what was chosen, though the view kept nothing", () => {
    open(
      withMeta({ answered: { country: "NG", className: "JSS 2", course: "" } }),
    );

    expectAnswers([
      ["Country", /Nigeria/],
      ["Class", "JSS 2"],
    ]);
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("shows the answer the learner typed in words, which the host tells it after the form opened", () => {
    open(card());
    expect(screen.queryByRole("button", { name: "Continue" })).not.toBeNull();

    act(() =>
      app.ontoolresult?.(
        withMeta({
          answered: { country: "NG", className: "JSS 2", course: "" },
        }),
      ),
    );

    expectAnswers([
      ["Country", /Nigeria/],
      ["Class", "JSS 2"],
    ]);
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("shows the course of an answered form too", () => {
    open(
      withMeta({
        answered: { country: "SK", className: "Graduate", course: "Law" },
      }),
    );

    expectAnswers([["What do you study?", "Law"]]);
  });

  it("prefers what the host says was chosen to what the view kept", () => {
    localStorage.setItem(
      `graspy.details.${"b".repeat(32)}`,
      JSON.stringify({
        country: "SK",
        className: "Grade 1",
        course: "",
        sent: false,
      }),
    );

    open(
      withMeta({
        answered: { country: "SK", className: "Grade 7", course: "" },
      }),
    );

    expectAnswers([["Class", "Grade 7"]]);
    expect(screen.queryByText("Grade 1")).toBeNull();
  });

  it("ignores an answer that is not well formed", () => {
    open(withMeta({ answered: { country: "SK" } }));

    expect(country().disabled).toBe(false);
    expect(cont()).toBeTruthy();
  });

  it("ignores an answer with no country or no class", () => {
    open(withMeta({ answered: { country: "", className: "", course: "" } }));

    expect(country().disabled).toBe(false);
    expect(cont()).toBeTruthy();
  });

  it("is told to type instead when sending throws, and can be pressed again", async () => {
    app.sendMessage = vi.fn().mockRejectedValue(new Error("gone"));
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    open();
    choose("Grade 7");

    await act(async () => {
      fireEvent.click(cont());
    });

    expect(screen.getByRole("status").textContent).toContain("Not now");
    expect(cont().disabled).toBe(false);
  });
});

const STAGED = {
  ...FORM,
  stages: ["early_years", "primary", "high_school", "university"],
  classLists: [
    [
      "Nursery 1",
      "Primary 1",
      "Primary 2",
      "JSS 1",
      "JSS 2",
      "Undergraduate",
      "Graduate",
    ],
    ["Grade 1", "Grade 2", "Grade 7", "Undergraduate", "Graduate"],
  ],
  classStageCounts: [
    [1, 2, 2, 2],
    [0, 2, 1, 2],
  ],
  country: "NG",
};
const control = () => screen.queryByRole("button", { name: /classes$/ });

describe("the form narrowed to the stage the learner named", () => {
  it("shows only that stage's classes, with one control for the rest", () => {
    open(card({ ...STAGED, stage: "high_school" }));

    expect(buttonNames()).toEqual(["JSS 1", "JSS 2", "Show all classes"]);
    expect(control()?.getAttribute("aria-expanded")).toBe("false");
  });

  it("shows every class, and takes them away again, from the same control", () => {
    open(card({ ...STAGED, stage: "high_school" }));

    fireEvent.click(control()!);
    expect(buttonNames()).toEqual([
      "Nursery 1",
      "Primary 1",
      "Primary 2",
      "JSS 1",
      "JSS 2",
      "Undergraduate",
      "Graduate",
      "Show all classes",
    ]);
    expect(control()?.getAttribute("aria-expanded")).toBe("true");

    fireEvent.click(control()!);
    expect(buttonNames()).toEqual(["JSS 1", "JSS 2", "Show all classes"]);
  });

  it("keeps the focus on the control when it is pressed", () => {
    open(card({ ...STAGED, stage: "high_school" }));
    const button = control()!;
    button.focus();

    fireEvent.click(button);

    expect(control()).toBe(button);
    expect(document.activeElement).toBe(button);
  });

  it("has a label that does not change, and says what it controls", () => {
    open(card({ ...STAGED, stage: "high_school" }));
    const button = control()!;
    const list = document.getElementById(button.getAttribute("aria-controls")!);

    expect(list?.getAttribute("role")).toBe("group");
    expect(list?.textContent).toContain("JSS 1");
    fireEvent.click(button);
    expect(control()?.textContent).toBe("Show all classes");
  });

  it.each([
    ["Enter", "{Enter}"],
    ["Space", " "],
  ])("is toggled from the keyboard with %s", async (_name, key) => {
    open(card({ ...STAGED, stage: "high_school" }));
    const user = userEvent.setup();
    await user.tab();
    while (document.activeElement !== control()) await user.tab();

    await user.keyboard(key);
    expect(buttonNames()).toHaveLength(8);
    expect(control()?.getAttribute("aria-expanded")).toBe("true");

    await user.keyboard(key);
    expect(buttonNames()).toEqual(["JSS 1", "JSS 2", "Show all classes"]);
    expect(document.activeElement).toBe(control());
  });

  it("goes back to the stage's classes when the country changes", () => {
    open(card({ ...STAGED, stage: "primary" }));
    fireEvent.click(control()!);
    expect(buttonNames()).toHaveLength(8);

    fireEvent.change(country(), { target: { value: "SK" } });

    expect(buttonNames()).toEqual(["Grade 1", "Grade 2", "Show all classes"]);
    expect(control()?.getAttribute("aria-expanded")).toBe("false");
  });

  it("lists the new country's classes of the stage when the country changes", () => {
    open(card({ ...STAGED, stage: "primary" }));
    expect(buttonNames()).toEqual([
      "Primary 1",
      "Primary 2",
      "Show all classes",
    ]);

    fireEvent.change(country(), { target: { value: "SK" } });

    expect(buttonNames()).toEqual(["Grade 1", "Grade 2", "Show all classes"]);
  });

  it("keeps the learner's choice in view after it is narrowed away", () => {
    open(card({ ...STAGED, stage: "high_school" }));
    fireEvent.click(control()!);
    choose("Primary 2");
    fireEvent.click(control()!);

    expect(buttonNames()).toContain("Primary 2");
    expect(pressed("Primary 2")).toBe("true");
  });

  it("offers nothing to show when the country has no class of the stage", () => {
    open(card({ ...STAGED, stage: "early_years", country: "SK" }));

    expect(buttonNames()).toEqual([
      "Grade 1",
      "Grade 2",
      "Grade 7",
      "Undergraduate",
      "Graduate",
    ]);
    expect(control()).toBeNull();
  });

  it("starts on the class it was given inside the stage", () => {
    open(card({ ...STAGED, stage: "high_school", className: "JSS 2" }));

    expect(pressed("JSS 2")).toBe("true");
    expect(cont().disabled).toBe(false);
  });

  it("narrows nothing for a stage it does not know, or for a form that names none", () => {
    open(card({ ...STAGED, stage: "nonsense" }));
    expect(control()).toBeNull();
    expect(buttonNames()).toHaveLength(7);
    cleanup();

    open(card({ ...STAGED, stage: null }));
    expect(control()).toBeNull();
    expect(buttonNames()).toHaveLength(7);
  });

  it("narrows nothing for a form kept before stages were sent", () => {
    open(card({ ...FORM, country: "NG" }));

    expect(control()).toBeNull();
  });

  it("sends the same words whatever the narrowing", async () => {
    open(card({ ...STAGED, stage: "high_school" }));
    choose("JSS 2");

    await act(async () => {
      fireEvent.click(cont());
    });

    expect(sent()).toEqual({ country: "NG", className: "JSS 2", course: "" });
  });

  it("has no control once the form is answered", () => {
    open(
      withMeta(
        { answered: { country: "NG", className: "JSS 2", course: "" } },
        { ...STAGED, stage: "high_school" },
      ),
    );

    expect(control()).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
    expectAnswers([["Class", "JSS 2"]]);
    expect(screen.queryByText("JSS 1")).toBeNull();
  });
});
